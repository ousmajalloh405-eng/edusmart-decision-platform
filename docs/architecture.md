# Architecture et choix techniques

```mermaid
flowchart LR
  subgraph Sources
    PG[(PostgreSQL<br/>académique)]
    MY[(MySQL<br/>pédagogie)]
    CSV[/CSV<br/>ressources humaines/]
    MO[(MongoDB<br/>journaux mobiles)]
    RE[(Redis<br/>temps réel)]
  end
  PG & MY & CSV & MO & RE --> EX[Extraction Python<br/>contrôles entre lignes]
  EX --> BR[/Bronze<br/>fichiers NDJSON/]
  BR --> LS[Logstash<br/>nettoyage]
  GEN[Générateur] --> RE
  GEN --> LOG[/Journal/] --> FB[Filebeat] --> LS
  LS --> OK[(Elasticsearch<br/>un index par entité)]
  LS --> KO[(Quarantaine)]
  OK --> TR[Transform<br/>fiches étudiants]
  OK & KO & TR --> KI[Kibana]
```

## Le trajet d'une donnée

1. **Chargement.** `chargement.py` remet les fichiers des groupes dans leurs bases, sans rien corriger.
2. **Extraction.** `extraction.py` interroge les 5 sources et écrit un fichier par entité dans `data/bronze`. Les valeurs sont recopiées telles quelles.
3. **Nettoyage.** Logstash lit ces fichiers et applique `nettoyer.rb` à chaque document.
4. **Routage.** Un document utilisable va dans `edusmart-<source>-<entité>`. Un document rejeté va dans `edusmart-quarantaine` avec ses valeurs d'origine.
5. **Contrôle.** `installer.py verifier` compare le nombre de documents indexés au nombre de lignes extraites. L'écart doit être nul.
6. **Fiches étudiants.** Un *transform* Elasticsearch regroupe les documents par étudiant LMS.

## Pourquoi ces choix

| Choix | Raison | Alternative écartée |
| --- | --- | --- |
| Extraire en Python vers des fichiers | Logstash n'a pas d'entrée officielle pour MongoDB, ni pour lire des HASH ou des SORTED SET Redis. Un seul chemin pour les 5 sources est plus simple à expliquer. | JDBC pour deux sources et du code pour les trois autres |
| Contrôles entre lignes faits avant Logstash | Logstash traite un document à la fois : il ne peut pas voir un doublon ou une clé orpheline. Une requête SQL le fait en une ligne. | Filtre `aggregate`, qui oblige à n'utiliser qu'un seul worker |
| Règles dans un script Ruby à part | Le script est testé sans démarrer la pile. Un long `mutate` ne peut pas l'être aussi facilement. | Tout écrire dans le fichier `.conf` |
| Un index par entité | Chaque entité a ses champs. Kibana les lit ensemble avec `edusmart-*`. | Un seul index avec des centaines de champs vides |
| Filebeat seulement pour le temps réel | Il retient sa position dans un journal qui grandit sans cesse. Les fichiers Bronze, eux, sont complets dès le départ. | Filebeat partout |
| Zéro réplique | Avec un seul nœud, une réplique ne peut être placée nulle part et l'index resterait jaune. | Une réplique par défaut |
| Identifiant de document stable | Relancer le pipeline remplace les documents. Il n'y a pas de doublon. | Identifiants automatiques |

## Relier les étudiants entre les sources

| Lien | État |
| --- | --- |
| MySQL et Redis | Possible. Les codes `LMS-00154` et `LMS-000154` désignent le même numéro. Le pipeline les écrit sur 6 chiffres. |
| MySQL et MongoDB | Dépend du fichier. Le générateur du groupe MongoDB tire des codes à partir de `LMS-100000`, alors que MySQL s'arrête à `LMS-15000`. |
| PostgreSQL et les autres | Impossible. Les matricules `ETU…` n'ont aucune clé commune avec les codes `LMS-…`. Le cahier des charges demande cette incompatibilité. |

Aucun lien n'est inventé. Associer `ETU01001` à `LMS-00001` par simple décalage mélangerait les paiements d'une personne avec les notes d'une autre.
