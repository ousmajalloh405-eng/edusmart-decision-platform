"""Étape 2 : interroge les 5 sources et écrit la zone Bronze (un fichier NDJSON par entité).

Les valeurs sont recopiées telles quelles dans « data ». Les contrôles qui demandent de comparer
plusieurs lignes (doublons, clés orphelines, étudiants absents d'une autre source) sont faits ici,
car Logstash traite les documents un par un. Leur résultat est transmis dans « ctrl ».
"""
import csv
import json
import os
import sys
from collections import Counter
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

import psycopg2.extras
import pymysql.cursors

from config import BRONZE, mongo, mysql, postgres, redis_client
from regenerer import ouvrir, trouver

compte = Counter()


def en_json(v):
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, UUID):
        return str(v)
    raise TypeError(type(v))


def ecrire(source, entite, cle, lignes):
    """Écrit puis renomme : Logstash ne voit jamais un fichier à moitié écrit."""
    final = f"{BRONZE}/{source}_{entite}.ndjson"
    with open(final + ".tmp", "w", encoding="utf-8") as f:
        for ligne in lignes:
            ligne = dict(ligne)
            ctrl = [c for c in ligne.pop("ctrl", None) or [] if c]
            doc = {"source": source, "entite": entite, "id": str(ligne[cle]), "ctrl": ctrl, "data": ligne}
            f.write(json.dumps(doc, ensure_ascii=False, default=en_json) + "\n")
            compte[f"{source}/{entite}"] += 1
    os.replace(final + ".tmp", final)
    print(f"{source}/{entite:<18} {compte[f'{source}/{entite}']:>8}")


SQL_PG = {
    "filieres": ("id_filiere", "SELECT *, ARRAY[]::text[] AS ctrl FROM filieres"),
    "classes": ("id_classe", """
        SELECT c.*, f.nom_filiere,
               ARRAY[CASE WHEN f.id_filiere IS NULL THEN 'filiere_inexistante' END] AS ctrl
        FROM classes c LEFT JOIN filieres f USING (id_filiere)"""),
    "etudiants": ("id_etudiant", """
        SELECT *, ARRAY[CASE WHEN count(*) OVER (PARTITION BY matricule) > 1 THEN 'matricule_duplique' END,
                        CASE WHEN count(*) OVER (PARTITION BY lower(email)) > 1 THEN 'email_duplique' END] AS ctrl
        FROM etudiants"""),
    "inscriptions": ("id_inscription", """
        SELECT i.*, c.code_classe, c.annee_academique, f.nom_filiere, f.niveau, e.region,
               ARRAY[CASE WHEN e.id_etudiant IS NULL THEN 'etudiant_inexistant' END,
                     CASE WHEN row_number() OVER (PARTITION BY i.id_etudiant, i.id_classe
                                                  ORDER BY i.date_inscription, i.id_inscription) > 1
                          THEN 'inscription_doublon' END] AS ctrl
        FROM inscriptions i LEFT JOIN etudiants e USING (id_etudiant)
        LEFT JOIN classes c USING (id_classe) LEFT JOIN filieres f USING (id_filiere)"""),
    "paiements": ("id_paiement", """
        SELECT p.*, f.nom_filiere, c.code_classe, i.id_etudiant,
               ARRAY[CASE WHEN i.id_inscription IS NULL THEN 'inscription_inexistante' END,
                     CASE WHEN i.id_inscription IS NOT NULL AND e.id_etudiant IS NULL
                          THEN 'paiement_sans_etudiant' END,
                     CASE WHEN count(*) OVER (PARTITION BY p.reference) > 1 THEN 'reference_dupliquee' END] AS ctrl
        FROM paiements p LEFT JOIN inscriptions i USING (id_inscription)
        LEFT JOIN etudiants e USING (id_etudiant)
        LEFT JOIN classes c USING (id_classe) LEFT JOIN filieres f USING (id_filiere)"""),
}

SQL_MY = {
    "modules": ("id_module", "SELECT *, NULL AS ctrl FROM modules"),
    "cours": ("id_cours", """
        SELECT c.*, m.categorie,
               IF(COUNT(*) OVER (PARTITION BY c.titre) > 1, 'titre_duplique', NULL) AS ctrl
        FROM cours c LEFT JOIN modules m USING (id_module)"""),
    "quiz": ("id_quiz", "SELECT q.*, NULL AS ctrl FROM quiz q"),
    "notes": ("id_note", """
        SELECT n.*, q.score_max, m.categorie, m.niveau, NULL AS ctrl
        FROM notes n LEFT JOIN quiz q USING (id_quiz) LEFT JOIN cours c USING (id_cours)
        LEFT JOIN modules m USING (id_module)"""),
    "progression": ("id_progression", """
        SELECT p.*, m.categorie,
               CONCAT_WS(',', IF(m.id_module IS NULL, 'module_inexistant', NULL),
                         IF(p.dernier_cours IS NOT NULL AND c.id_cours IS NULL,
                            'dernier_cours_inexistant', NULL)) AS ctrl
        FROM progression p LEFT JOIN modules m USING (id_module)
        LEFT JOIN cours c ON c.id_cours = p.dernier_cours"""),
    "temps_connexion": ("id_connexion", "SELECT *, NULL AS ctrl FROM temps_connexion"),
}


def numero_lms(code):
    """LMS-00154 (MySQL) et LMS-000154 (MongoDB, Redis) désignent le même étudiant : 154."""
    chiffres = str(code or "").removeprefix("LMS-")
    return int(chiffres) if chiffres.isdigit() else None


def extraire_postgres():
    with postgres() as cnx:
        for table, (cle, sql) in SQL_PG.items():
            with cnx.cursor(f"extraction_{table}", cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.itersize = 5000
                cur.execute(sql)
                ecrire("postgresql", table, cle, cur)


def extraire_mysql():
    """Rend l'ensemble des étudiants connus de MySQL, qui sert de référentiel LMS."""
    cnx = mysql(cursorclass=pymysql.cursors.SSDictCursor)  # lecture au fil de l'eau : 500 000 notes
    for table, (cle, sql) in SQL_MY.items():
        with cnx.cursor() as cur:
            cur.execute(sql)
            ecrire("mysql", table, cle, ({**li, "ctrl": (li["ctrl"] or "").split(",")} for li in cur))
    with cnx.cursor() as cur:
        cur.execute("SELECT DISTINCT student_code FROM progression")
        connus = {numero_lms(li["student_code"]) for li in cur}
        cur.execute("SELECT id_quiz, score_max FROM quiz")
        score_max = {li["id_quiz"]: li["score_max"] for li in cur}
    cnx.close()
    return connus, score_max


def extraire_csv():
    enseignants = Counter()
    for fichier, cle in (("enseignants", "teacher_code"), ("departements", "id_departement"),
                         ("salaires", "id_salaire"), ("absences", "id_absence")):
        with ouvrir(trouver(f"csv/{fichier}.csv")) as f:
            separateur = max(";,:", key=f.readline().count)  # chaque fichier RH a son propre séparateur
            f.seek(0)
            lignes = list(csv.DictReader(f, delimiter=separateur))
        if fichier == "enseignants":
            enseignants.update(li["teacher_code"] for li in lignes)
        ids = Counter(li[cle] for li in lignes)
        mois = Counter()
        vus = Counter()
        sortie = []
        for li in lignes:
            ctrl = []
            vus[li[cle]] += 1
            identifiant = li[cle]
            if ids[li[cle]] > 1:
                if fichier == "enseignants":
                    if vus[li[cle]] > 1:
                        ctrl.append("enseignant_doublon")
                else:
                    ctrl.append("identifiant_duplique")
                if vus[li[cle]] > 1:  # deux lignes différentes gardent chacune leur document
                    identifiant = f"{li[cle]}-{vus[li[cle]]}"
            if fichier in ("salaires", "absences") and li["teacher_code"] not in enseignants:
                ctrl.append("enseignant_inexistant")
            if fichier == "salaires":
                periode = (li["teacher_code"], li["annee"], li["mois"])
                mois[periode] += 1
                if mois[periode] > 1:
                    ctrl.append("salaire_doublon")
            sortie.append({**li, "_id": identifiant, "ctrl": ctrl})
        ecrire("csv", fichier, "_id", sortie)


def extraire_mongo(connus):
    base = mongo()

    def lire(collection, doublon):
        for i, doc in enumerate(base[collection].find()):
            numero = numero_lms(doc.get("student_code"))
            doc["_id"] = f"doublon-{i}" if doublon else str(doc["_id"])
            doc["ctrl"] = ["evenement_doublon" if doublon else None,
                           "etudiant_absent_mysql" if numero and numero not in connus else None]
            yield doc
    ecrire("mongodb", "events", "_id", lire("events", False))
    ecrire("mongodb", "events_doublons", "_id", lire("events_doublons", True))


def extraire_redis(connus, score_max):
    """Photographie l'état courant de Redis, structure par structure."""
    r = redis_client()

    def absent(code):
        numero = numero_lms(code)
        return "etudiant_absent_mysql" if numero and numero not in connus else None

    sessions = []
    for cle in r.scan_iter("session:*", count=1000):
        s, ttl = r.hgetall(cle), r.ttl(cle)
        if s:
            sessions.append({**s, "session_id": cle.split(":", 1)[1], "ttl": ttl,
                             "ctrl": ["session_sans_expiration" if ttl == -1 else None, absent(s.get("student_code"))]})
    ecrire("redis", "sessions", "session_id", sessions)

    def progressions():
        for cle in r.scan_iter("progress:*", count=1000):
            code = cle.split(":", 1)[1]
            yield {**r.hgetall(cle), "student_code": code, "ctrl": [absent(code)]}
    ecrire("redis", "progression", "student_code", progressions())

    def derniers_cours():
        for cle in r.scan_iter("last_course:*", count=1000):
            code = cle.split(":", 1)[1]
            yield {"student_code": code, "course": r.get(cle), "ctrl": [absent(code)]}
    ecrire("redis", "derniers_cours", "student_code", derniers_cours())

    def classements():
        for cle in r.scan_iter("leaderboard:*", count=1000):
            quiz = cle.split(":", 1)[1]
            for rang, (code, score) in enumerate(r.zrevrange(cle, 0, -1, withscores=True), 1):
                yield {"_id": f"{quiz}-{code}", "quiz": quiz, "student_code": code, "score": score,
                       "score_max": score_max.get(quiz), "rang": rang, "ctrl": [absent(code)]}
    ecrire("redis", "classements", "_id", classements())

    def notifications():
        for cle in r.scan_iter("notifications:*", count=1000):
            code, messages = cle.split(":", 1)[1], r.lrange(cle, 0, -1)
            repetes = len(messages) - len(set(messages))
            yield {"student_code": code, "messages": sorted(set(messages)), "nb_messages": len(messages),
                   "nb_repetes": repetes, "ctrl": ["notification_en_double" if repetes else None, absent(code)]}
    ecrire("redis", "notifications", "student_code", notifications())

    en_ligne = int(r.get("online_users") or 0)
    ecrire("redis", "compteurs", "_id", [{
        "_id": "statistics-today", **{k: int(v) for k, v in r.hgetall("statistics:today").items()},
        "online_users": en_ligne, "sessions_reelles": len(sessions),
        "ctrl": ["compteur_incoherent" if en_ligne != len(sessions) else None]}])


def main():
    os.makedirs(BRONZE, exist_ok=True)
    extraire_postgres()
    connus, score_max = extraire_mysql()
    extraire_csv()
    extraire_mongo(connus)
    extraire_redis(connus, score_max)
    with open(f"{BRONZE}/comptage.json", "w", encoding="utf-8") as f:  # attendu, vérifié après l'indexation
        json.dump(compte, f, indent=2)
    print(f"Total : {compte.total()} lignes extraites")
    return 0 if compte.total() else 1


if __name__ == "__main__":
    sys.exit(main())
