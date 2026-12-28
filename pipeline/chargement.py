"""Étape 1 : charge les fichiers bruts des groupes dans leurs bases, sans rien corriger.

Relancer le script remet chaque source dans le même état : les tables sont vidées avant.
"""
import csv
import json
from itertools import batched

import regenerer
from config import mongo, mysql, postgres, redis_client
from regenerer import ouvrir, trouver

PG = ["filieres", "classes", "etudiants", "inscriptions", "paiements"]
MY = ["modules", "cours", "quiz", "notes", "progression", "temps_connexion"]


def charger_postgres():
    with postgres() as cnx, cnx.cursor() as cur:
        for table in PG:
            cur.execute(f"TRUNCATE {table}")
            with ouvrir(trouver(f"postgresql/{table}.csv")) as f:
                colonnes = f.readline().strip()
                cur.copy_expert(f"COPY {table} ({colonnes}) FROM STDIN WITH (FORMAT csv, NULL '')", f)
            print(f"PostgreSQL {table:<13} {cur.rowcount:>8}")


def charger_mysql():
    cnx = mysql()
    with cnx.cursor() as cur:
        for table in MY:
            cur.execute(f"TRUNCATE TABLE {table}")
            total = 0
            with ouvrir(trouver(f"mysql/{table}.csv")) as f:
                lignes = csv.reader(f, delimiter=";")
                colonnes = next(lignes)
                requete = f"INSERT INTO {table} ({','.join(colonnes)}) VALUES ({','.join(['%s'] * len(colonnes))})"
                # '' et NULL deviennent NULL, sauf l'adresse IP vide qui est une anomalie à mesurer
                for lot in batched(lignes, 5000):
                    cur.executemany(requete, [[None if v in ("", "NULL", "\\N") and c != "adresse_ip" else v
                                               for c, v in zip(colonnes, ligne)] for ligne in lot])
                    total += len(lot)
            cnx.commit()
            print(f"MySQL      {table:<15} {total:>6}")
    cnx.close()


def charger_mongo():
    base = mongo()
    base.events.drop()
    base.events_doublons.drop()
    vus, doublons, total = set(), 0, 0
    with ouvrir(trouver("mongodb/events.jsonl")) as f:
        for lot in batched((ligne for ligne in f if ligne.strip()), 5000):
            uniques, repetes = [], []
            for ligne in lot:
                doc = json.loads(ligne)
                cle = doc.pop("_id", None) or doc["event_id"]
                if isinstance(cle, dict):  # format d'export {"$oid": "..."}
                    cle = cle["$oid"]
                if cle in vus:  # MongoDB refuse deux fois le même _id : le doublon va dans une collection à part
                    repetes.append({**doc, "id_origine": cle})
                else:
                    vus.add(cle)
                    uniques.append({"_id": cle, **doc})
            if uniques:
                base.events.insert_many(uniques, ordered=False)
            if repetes:
                base.events_doublons.insert_many(repetes)
            total, doublons = total + len(uniques), doublons + len(repetes)
    base.events.create_index("student_code")
    print(f"MongoDB    events {total:>15}   doublons mis à part {doublons}")


def charger_redis():
    """Rejoue le flux du groupe Redis avec les structures du cahier des charges."""
    r = redis_client()
    # On efface seulement les clés du projet, pas toute la base.
    for motif in ("session:*", "last_course:*", "progress:*", "leaderboard:*", "notifications:*"):
        for lot in batched(r.scan_iter(motif, count=1000), 1000):
            r.delete(*lot)
    r.delete("online_users", "statistics:today")
    with ouvrir(trouver("redis/data.json")) as f:
        evenements = json.load(f)
    p = r.pipeline(transaction=False)
    for e in evenements:
        genre, code = e["type"], e["student_code"]
        if genre in ("LOGIN", "UNKNOWN_STUDENT", "EXPIRED_SESSION"):
            cle = f"session:{e['session_id']}"
            p.hset(cle, mapping={"student_code": code, "status": "ONLINE", "login_time": e["login_time"],
                                 "last_activity": e["last_activity"], "device": e["device"], "ip": e["ip"]})
            if genre != "EXPIRED_SESSION":  # anomalie voulue : la session expirée n'a pas de durée de vie
                p.expire(cle, 3600)
            p.incr("online_users")
            p.hincrby("statistics:today", "total_connections", 1)
        elif genre == "LOGOUT":
            p.delete(f"session:{e['session_id']}")
            p.decr("online_users")
        elif genre == "COURSE_OPEN":
            p.set(f"last_course:{code}", e["course"])
            p.hincrby("statistics:today", "total_opened_courses", 1)
        elif genre in ("PROGRESS_UPDATE", "INVALID_PROGRESS"):
            p.hset(f"progress:{code}", mapping={"module": e["module"], "course": e["course"],
                                                "progress": e["progress"], "last_update": e["time"]})
        elif genre == "QUIZ_COMPLETED":
            p.zadd(f"leaderboard:{e['quiz']}", {code: e["score"]})
            p.hincrby("statistics:today", "total_completed_quizzes", 1)
        elif genre in ("NOTIFICATION", "DUPLICATE NOTIFICATION"):
            for _ in range(2 if genre.startswith("DUPLICATE") else 1):
                p.lpush(f"notifications:{code}", e["message"])
    p.execute()
    print(f"Redis      {len(evenements)} événements rejoués, {r.dbsize()} clés")


if __name__ == "__main__":
    regenerer.main()
    charger_postgres()
    charger_mysql()
    charger_mongo()
    charger_redis()
