"""Simule la plateforme en direct : chaque action met Redis à jour et s'ajoute à un journal.

Filebeat lit ce journal et l'envoie à Logstash. Chaque étudiant suit un scénario cohérent
(LOGIN d'abord, LOGOUT à la fin), et environ 5 % des événements contiennent une anomalie.
"""
import json
import logging
import os
import random
import time
import uuid
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler

from config import redis_client

RYTHME = float(os.environ.get("EVENEMENTS_PAR_SECONDE", 5))
FICHIER = os.environ.get("JOURNAL", "/journaux/evenements.log")
SCENARIOS = [
    ["COURSE_OPENED", "VIDEO_STARTED", "VIDEO_FINISHED", "COURSE_COMPLETED"],
    ["COURSE_OPENED", "QUIZ_STARTED", "QUIZ_SUBMITTED"],
    ["PAYMENT_STARTED", "PAYMENT_SUCCESS"],
    ["PAYMENT_STARTED", "PAYMENT_FAILED"],
    ["SEARCH", "RESOURCE_DOWNLOADED"],
    ["MODULE_STARTED", "COURSE_OPENED", "COURSE_COMPLETED"],
    ["COURSE_OPENED", "COURSE_COMPLETED", "ASSIGNMENT_SUBMITTED", "MODULE_COMPLETED"],
    ["COURSE_OPENED", "ASSIGNMENT_SUBMITTED"],
    [],  # se connecte puis repart sans rien faire
]


def nouvelle_session():
    commun = {
        "student_code": f"LMS-{random.randint(1, 15000):06d}", "session_id": str(uuid.uuid4()),
        "device": random.choice(["Samsung Galaxy A54", "iPhone 14", "Xiaomi Redmi Note 12"]),
        "operating_system": random.choice(["Android", "android", "iOS", "IOS"]),
        "app_version": random.choice(["2.4.1", "v2.4", "2.4"]),
        "ip_address": f"197.210.{random.randint(0, 255)}.{random.randint(1, 254)}",
        "city": random.choice(["Dakar", "DAKAR", "dakarr", "Thiès", "THIES", "Saint-Louis"]), "country": "Sénégal"}
    # Un étudiant garde le même cours et le même module pendant toute sa session
    sujet = {"course_code": f"COURSE-{random.randint(1, 50)}", "module_code": f"MOD-{random.randint(1, 500):03d}"}
    return commun, sujet, ["LOGIN", *random.choice(SCENARIOS), "LOGOUT"]


def evenement(commun, sujet, genre):
    e = {"event_id": str(uuid.uuid4()), "event_type": genre, "timestamp": datetime.now(timezone.utc).isoformat(),
         **commun, "duration_seconds": random.randint(5, 900), "success": genre != "PAYMENT_FAILED", "metadata": {}}
    if genre == "QUIZ_SUBMITTED":
        e["metadata"] = {"score": random.randint(0, 20), "attempt": random.randint(1, 3)}
    if genre.startswith("PAYMENT"):
        e["metadata"] = {"payment_provider": random.choice(["Wave", "OM", "orange money"]),
                         "amount_cfa": random.choice([10000, 25000, 50000])}
    if genre.startswith(("COURSE", "VIDEO", "QUIZ", "ASSIGNMENT", "MODULE")):
        e |= sujet
    return e


def abimer(e):
    """Introduit une anomalie parmi celles du cahier des charges."""
    choix = random.choice(["code", "duree", "ip", "score"])
    if choix == "code":
        del e["student_code"]
    elif choix == "duree":
        e["duration_seconds"] = -random.randint(1, 500)
    elif choix == "ip":
        e["ip_address"] = "999.999.999.999"
    else:
        e["event_type"], e["metadata"] = "QUIZ_SUBMITTED", {"score": random.randint(21, 40)}
    return e


def mettre_a_jour_redis(r, e):
    cle, code = f"session:{e['session_id']}", e["student_code"]
    if e["event_type"] == "LOGIN":
        r.hset(cle, mapping={"student_code": code, "status": "ONLINE", "login_time": e["timestamp"],
                             "last_activity": e["timestamp"], "device": "Mobile", "ip": e["ip_address"]})
        r.expire(cle, 3600)
        r.incr("online_users")
    elif e["event_type"] == "LOGOUT":
        r.delete(cle)
        r.decr("online_users")
    else:
        r.hset(cle, "last_activity", e["timestamp"])
        if e.get("course_code"):
            r.set(f"last_course:{code}", e["course_code"])


def main():
    journal = logging.getLogger("evenements")
    journal.setLevel(logging.INFO)
    sortie = RotatingFileHandler(FICHIER, maxBytes=20_000_000, backupCount=2, encoding="utf-8")
    sortie.setFormatter(logging.Formatter("%(message)s"))
    journal.addHandler(sortie)
    r = redis_client()
    maximum = int(os.environ.get("NB_MAX", 0))  # 0 : ne s'arrête pas
    sessions, n = [], 0
    print(f"Génération de {RYTHME} événements par seconde dans {FICHIER}")
    while not maximum or n < maximum:
        if len(sessions) < 30:
            sessions.append(nouvelle_session())
        commun, sujet, reste = session = random.choice(sessions)
        e = evenement(commun, sujet, reste.pop(0))
        mettre_a_jour_redis(r, e)
        if not reste:
            sessions.remove(session)
        journal.info(json.dumps(abimer(e) if random.random() < 0.05 else e, ensure_ascii=False))
        n += 1
        time.sleep(1 / RYTHME)


if __name__ == "__main__":
    main()
