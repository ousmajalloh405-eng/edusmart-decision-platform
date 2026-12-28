"""Prépare Elasticsearch et Kibana, puis contrôle le résultat.

  python installer.py elasticsearch   modèle d'index et pipeline (avant toute donnée)
  python installer.py kibana          vues de données et tableaux de bord
  python installer.py verifier        attend la fin de l'indexation, compare aux lignes extraites,
                                      puis crée les fiches étudiants
"""
import json
import os
import sys
import time

import requests

from config import BRONZE, attendre

ES = os.environ.get("ELASTIC_URL", "http://elasticsearch:9200")
KB = os.environ.get("KIBANA_URL", "http://kibana:5601")
CONF = os.environ.get("DOSSIER_ELASTIC", "/elasticsearch")


def appel(methode, url, **options):
    rep = requests.request(methode, url, timeout=120, **options)
    if not rep.ok:
        raise SystemExit(f"{methode} {url} : {rep.status_code}\n{rep.text[:1500]}")
    return rep.json()


def lire(nom):
    with open(f"{CONF}/{nom}", encoding="utf-8") as f:
        return json.load(f)


def elasticsearch():
    attendre("Elasticsearch", lambda: requests.get(ES, timeout=5).raise_for_status())
    appel("PUT", f"{ES}/_index_template/edusmart", json=lire("modele_edusmart.json"))
    appel("PUT", f"{ES}/_ingest/pipeline/edusmart-360", json=lire("pipeline_360.json"))
    print("Modèle d'index et pipeline installés")


def kibana():
    attendre("Kibana", lambda: requests.get(f"{KB}/api/status", timeout=5).raise_for_status(), essais=120)
    with open(os.environ.get("TABLEAUX", "/kibana/tableaux_de_bord.ndjson"), "rb") as f:
        rep = appel("POST", f"{KB}/api/saved_objects/_import?overwrite=true", headers={"kbn-xsrf": "edusmart"},
                    files={"file": ("tableaux.ndjson", f, "application/ndjson")})
    if not rep.get("success"):
        raise SystemExit(json.dumps(rep, indent=2)[:3000])
    print(f"{rep['successCount']} objets Kibana importés")


def compter(entites):
    """Nombre de documents par source et entité, quarantaine comprise."""
    appel("POST", f"{ES}/edusmart-*/_refresh")
    rep = appel("POST", f"{ES}/edusmart-*/_search?size=0", json={"aggs": {"s": {
        "terms": {"field": "source", "size": 20}, "aggs": {"e": {"terms": {"field": "entite", "size": 50}}}}}})
    trouves = {f"{s['key']}/{e['key']}": e["doc_count"]
               for s in rep.get("aggregations", {}).get("s", {}).get("buckets", []) for e in s["e"]["buckets"]}
    return {k: trouves.get(k, 0) for k in entites}


def creer_fiches_360():
    url = f"{ES}/_transform/edusmart-etudiants-360"
    requests.post(f"{url}/_stop?force=true&wait_for_completion=true", timeout=60)
    requests.delete(f"{url}?force=true", timeout=60)
    requests.delete(f"{ES}/etudiants-360", timeout=60)
    appel("PUT", url, json=lire("transform_360.json"))
    appel("POST", f"{url}/_start")
    for _ in range(120):
        etat = appel("GET", f"{url}/_stats")["transforms"][0]
        if etat["state"] == "failed":
            raise SystemExit(f"Fiches étudiants : {etat.get('reason')}")
        if etat["state"] == "stopped" and etat["checkpointing"]["last"]["checkpoint"] >= 1:
            break
        time.sleep(3)
    else:
        raise SystemExit("Fiches étudiants : traitement trop long")
    appel("POST", f"{ES}/etudiants-360/_refresh")
    print(f"Fiches étudiants créées : {appel('GET', f'{ES}/etudiants-360/_count')['count']}")


def verifier():
    with open(f"{BRONZE}/comptage.json", encoding="utf-8") as f:
        attendu = json.load(f)
    total, precedent, immobile = sum(attendu.values()), -1, 0
    while True:
        indexe = compter(attendu)
        fait = sum(indexe.values())
        print(f"Indexation : {fait} / {total}")
        if indexe == attendu:
            break
        immobile = immobile + 1 if fait == precedent else 0
        if immobile >= 30:  # cinq minutes sans aucun nouveau document
            ecarts = {k: (v, indexe[k]) for k, v in attendu.items() if v != indexe[k]}
            raise SystemExit(f"Indexation incomplète, écarts (attendu, indexé) : {ecarts}")
        precedent = fait
        time.sleep(10)
    qualite = appel("POST", f"{ES}/edusmart-*/_search?size=0", json={"track_total_hits": True, "query": {
        "bool": {"must_not": {"term": {"source": "tempsreel"}}}},
        "aggs": {"q": {"terms": {"field": "qualite"}}}})["aggregations"]["q"]["buckets"]
    print("Aucune ligne perdue. Répartition :", ", ".join(f"{b['key']} {b['doc_count']}" for b in qualite))
    creer_fiches_360()


if __name__ == "__main__":
    {"elasticsearch": elasticsearch, "kibana": kibana, "verifier": verifier}[sys.argv[1]]()
