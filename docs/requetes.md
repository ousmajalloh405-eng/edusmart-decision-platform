# Requêtes Elasticsearch à essayer

Dans Kibana, ouvre **Dev Tools** et colle une requête.

**Compter les lignes par source et par qualité** (agrégation)

```
GET edusmart-*/_search
{
  "size": 0,
  "aggs": { "source": { "terms": { "field": "source" },
    "aggs": { "qualite": { "terms": { "field": "qualite" } } } } }
}
```

**Chercher un mot dans les titres de cours** (texte analysé)

```
GET edusmart-mysql-cours/_search
{ "query": { "match": { "titre": "chaleur" } } }
```

**Chercher une valeur exacte** (mot-clé)

```
GET edusmart-postgresql-paiements/_search
{ "query": { "term": { "mode_paiement": "Orange Money" } } }
```

**Combiner un intervalle et un filtre**

```
GET edusmart-mysql-notes/_search
{ "query": { "bool": { "filter": [
  { "range": { "score_pct": { "gte": 80 } } },
  { "term": { "categorie": "Data" } } ] } } }
```

**Voir pourquoi un paiement a été rejeté**, avec ses valeurs d'origine

```
GET edusmart-quarantaine/_search
{ "query": { "bool": { "filter": [
  { "term": { "entite": "paiements" } },
  { "term": { "anomalies": "montant_negatif" } } ] } } }
```

**Suivre un étudiant dans toutes les sources**

```
GET edusmart-*/_search
{ "query": { "term": { "etudiant": "LMS-000426" } }, "sort": [ { "@timestamp": "desc" } ] }
```

**Différence entre `text` et `keyword`**

```
GET edusmart-mysql-cours/_analyze
{ "field": "titre", "text": "Naturellement soudain chaleur" }

GET edusmart-mysql-cours/_analyze
{ "field": "titre.brut", "text": "Naturellement soudain chaleur" }
```

La première rend plusieurs mots réduits à leur racine, la seconde une seule valeur entière.
