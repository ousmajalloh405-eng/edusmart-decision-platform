"""Connexions aux sources, réglées par variables d'environnement (voir .env.example)."""
import os
import time

import psycopg2
import pymongo
import pymysql
import redis

E = os.environ.get
BRUT = E("DOSSIER_BRUT", "/data/brut")
BRONZE = E("DOSSIER_BRONZE", "/data/bronze")


def attendre(nom, ouvrir, essais=60):
    """Un conteneur démarré n'est pas forcément prêt : on réessaie jusqu'à la réponse."""
    for i in range(essais):
        try:
            return ouvrir()
        except Exception as erreur:  # noqa: BLE001 - chaque pilote a ses propres erreurs
            if i == essais - 1:
                raise RuntimeError(f"{nom} injoignable : {erreur}") from erreur
            time.sleep(2)


def postgres():
    return attendre("PostgreSQL", lambda: psycopg2.connect(
        host=E("PG_HOST", "postgres"), port=E("PG_PORT", "5432"), dbname="edusmart_academic",
        user=E("PG_USER", "edusmart"), password=E("PG_PASSWORD", "")))


def mysql(**options):
    return attendre("MySQL", lambda: pymysql.connect(
        host=E("MYSQL_HOST", "mysql"), port=int(E("MYSQL_PORT", "3306")), database="edusmart_learning",
        user=E("MYSQL_USER", "edusmart"), password=E("MYSQL_PASSWORD", ""), charset="utf8mb4", **options))


def mongo():
    def ouvrir():
        client = pymongo.MongoClient(E("MONGO_URI", "mongodb://mongodb:27017"), serverSelectionTimeoutMS=2000)
        client.admin.command("ping")
        return client["edusmart_logs"]
    return attendre("MongoDB", ouvrir)


def redis_client():
    def ouvrir():
        client = redis.Redis(host=E("REDIS_HOST", "redis"), port=int(E("REDIS_PORT", "6379")), decode_responses=True)
        client.ping()
        return client
    return attendre("Redis", ouvrir)
