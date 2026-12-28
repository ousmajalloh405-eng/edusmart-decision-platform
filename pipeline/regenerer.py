"""Recrée les deux gros fichiers absents du dépôt : notes MySQL et événements MongoDB.

Ils dépassent ce que GitHub accepte sans difficulté. Les règles reprennent les scripts des groupes
MySQL et MongoDB (mêmes volumes, mêmes anomalies), avec une graine fixe pour obtenir
toujours le même résultat. Si les fichiers d'origine sont présents, ils sont gardés.
"""
import csv
import gzip
import json
import os
import random
import uuid
from datetime import datetime, timedelta

from config import BRUT

FIN = datetime(2026, 7, 30, 14, 0, 0)  # date de l'export des groupes
TYPES = ["LOGIN", "LOGOUT", "COURSE_OPENED", "COURSE_COMPLETED", "VIDEO_STARTED", "VIDEO_FINISHED",
         "QUIZ_STARTED", "QUIZ_SUBMITTED", "RESOURCE_DOWNLOADED", "SEARCH", "PROFILE_UPDATED",
         "PAYMENT_STARTED", "PAYMENT_SUCCESS", "PAYMENT_FAILED"]


def trouver(chemin):
    """Rend le chemin du fichier, simple ou compressé, ou None."""
    for candidat in (f"{BRUT}/{chemin}", f"{BRUT}/{chemin}.gz"):
        if os.path.exists(candidat):
            return candidat
    return None


def ouvrir(chemin):
    if chemin.endswith(".gz"):
        return gzip.open(chemin, "rt", encoding="utf-8-sig", newline="")
    return open(chemin, encoding="utf-8-sig", newline="")


def ecrire(chemin, remplir):
    """Écrit d'abord un fichier temporaire : une coupure ne laisse pas un fichier incomplet."""
    final = f"{BRUT}/{chemin}.gz"
    with gzip.open(final + ".tmp", "wt", encoding="utf-8", newline="", compresslevel=5) as f:
        remplir(f)
    os.replace(final + ".tmp", final)


def uid(alea):
    return str(uuid.UUID(int=alea.getrandbits(128), version=4))


def notes(nombre):
    alea = random.Random(42)
    with ouvrir(trouver("mysql/quiz.csv")) as f:
        quiz = [ligne["id_quiz"] for ligne in csv.DictReader(f, delimiter=";")]

    def remplir(f):
        w = csv.writer(f, delimiter=";", lineterminator="\n")
        w.writerow(["id_note", "id_quiz", "student_code", "date_passage", "score", "tentative", "valide"])
        for _ in range(nombre):
            quand = FIN - timedelta(seconds=alea.randint(0, 2 * 365 * 86400))
            w.writerow([uid(alea), alea.choice(quiz), f"LMS-{alea.randint(1, 15000):05d}", quand,
                        round(alea.uniform(-10, 120), 2), alea.randint(-3, 5), alea.randint(0, 1)])
    ecrire("mysql/notes.csv", remplir)


def evenements(nombre):
    alea = random.Random(42)
    # Le groupe MongoDB tire ses codes entre 100000 et 999999 : ils ne croisent pas MySQL (1 à 15000).
    codes = [f"LMS-{alea.randint(100000, 999999)}" for _ in range(500)]
    modules = ["MOD-IA-01", "MOD-DEV-02", "MOD-WEB-03", "MOD-MKT-04"]

    def details(genre):
        if genre == "QUIZ_SUBMITTED":
            return {"score": alea.randint(0, 20), "attempt": alea.randint(1, 3), "network": alea.choice(["4G", "5G", "Wi-Fi"])}
        if genre == "VIDEO_STARTED":
            return {"video_quality": alea.choice(["720p", "1080p", "4K"]), "buffer_time": round(alea.uniform(0.2, 5.5), 2)}
        if genre == "VIDEO_FINISHED":
            return {"watch_time_seconds": alea.randint(300, 3600), "completed_percentage": round(alea.uniform(80, 100), 1)}
        if genre == "SEARCH":
            return {"search_query": alea.choice(["python pandas", "mongodb indexing", "sql join", "data science"])}
        if genre.startswith("PAYMENT"):
            d = {"payment_provider": alea.choice(["Wave", "Orange Money", "Free Money", "Carte Bancaire"]),
                 "amount_cfa": alea.choice([25000, 50000, 150000])}
            if genre == "PAYMENT_FAILED":
                d["error_code"] = alea.choice(["INSUFFICIENT_FUNDS", "TIMEOUT", "CANCELLED"])
            return d
        return {"network": alea.choice(["4G", "3G", "Wi-Fi"])}

    def remplir(f):
        n = 0
        while n < nombre:
            session, code = uid(alea), None if alea.random() < 0.03 else alea.choice(codes)
            debut = FIN - timedelta(seconds=alea.randint(0, 30 * 86400))
            commun = {
                "device": alea.choice(["Samsung Galaxy A54", "iPhone 14", "Xiaomi Redmi Note 12", "Huawei P30"]),
                "operating_system": alea.choice(["Android", "ANDROID", "android", "iOS", "ios", "IOS"]),
                "app_version": alea.choice(["2.4.1", "2.4", "2.4.0", "v2.4", "2.5.1-beta"]),
                "ip_address": alea.choice(["999.999.999.999", "abc.def.ghi.jkl"]) if alea.random() < 0.02
                else ".".join(str(alea.randint(1, 254)) for _ in range(4)),
                "city": alea.choice(["Dakar", "DAKAR", "dakarr", "Thiès", "THIES", "St-Louis", "Saint-Louis"]),
                "country": "Sénégal", "session_id": session}
            for i in range(alea.randint(3, 15)):
                if n >= nombre:
                    return
                genre = alea.choice(TYPES)
                quand = debut + timedelta(minutes=i * alea.randint(1, 10))
                doc = {"_id": f"{alea.getrandbits(96):024x}", "event_id": uid(alea), "timestamp": quand.isoformat(),
                       "event_type": genre, **commun, "duration_seconds": alea.randint(10, 1200),
                       "success": alea.random() < 0.75, "metadata": details(genre)}
                if code:
                    doc["student_code"] = code
                if genre.startswith(("COURSE", "VIDEO")):
                    doc |= {"module_code": alea.choice(modules), "course_code": f"COURSE-{alea.randint(1, 50)}"}
                if genre.startswith("QUIZ"):
                    doc |= {"module_code": alea.choice(modules), "quiz_code": f"QUIZ-{alea.randint(1, 10)}"}
                if alea.random() < 0.02:
                    doc["duration_seconds"] = alea.randint(-500, -10)
                if alea.random() < 0.05:
                    doc["timestamp"] = (str(int((quand - datetime(1970, 1, 1)).total_seconds())) if alea.random() < 0.5
                                        else quand.strftime("%d/%m/%Y %H:%M:%S"))
                if alea.random() < 0.05:
                    doc["app_version"] = None
                for _ in range(2 if alea.random() < 0.01 else 1):  # 1 % de doublons exacts
                    if n < nombre:
                        f.write(json.dumps(doc, ensure_ascii=False) + "\n")
                        n += 1
    ecrire("mongodb/events.jsonl", remplir)


def main():
    for chemin, creer, nombre in (
            ("mysql/notes.csv", notes, int(os.environ.get("NB_NOTES", 500000))),
            ("mongodb/events.jsonl", evenements, int(os.environ.get("NB_EVENEMENTS", 200000)))):
        if trouver(chemin):
            print(f"{chemin} : fichier déjà présent, conservé")
        else:
            print(f"{chemin} : absent, création de {nombre} lignes simulées")
            creer(nombre)


if __name__ == "__main__":
    main()
