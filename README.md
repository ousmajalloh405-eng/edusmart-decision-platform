# EduSmart Decision Platform

[![Tests](https://github.com/ousmajalloh405-eng/edusmart-decision-platform/actions/workflows/tests.yml/badge.svg)](https://github.com/ousmajalloh405-eng/edusmart-decision-platform/actions/workflows/tests.yml)

EduSmart est une plateforme de formation en ligne fictive. Ses données sont réparties dans cinq systèmes qui ne se parlent pas et contiennent beaucoup d'erreurs. Ce projet les réunit, les nettoie et les rend lisibles dans Kibana, avec un flux en temps réel.

**Résultat du test complet :** 899 855 lignes extraites, 899 855 indexées, aucune perdue. Parmi elles, 307 094 sont inutilisables et ont été mises en quarantaine avec la raison du rejet.

![Tableau de bord de la qualité des données](docs/captures/qualite.png)

## Les sources

| Source | Technologie | Contenu | Lignes |
| --- | --- | --- | ---: |
| Gestion académique | PostgreSQL | Étudiants, filières, classes, inscriptions, paiements | 44 835 |
| Plateforme pédagogique | MySQL | Modules, cours, quiz, notes, progression, connexions | 602 500 |
| Ressources humaines | CSV | Enseignants, départements, salaires, absences | 42 363 |
| Application mobile | MongoDB | Journal d'événements | 200 000 |
| Temps réel | Redis | Sessions, progression, classements, notifications | 10 157 |

## Comment ça marche

```
5 sources ─► Extraction Python ─► fichiers Bronze ─► Logstash ─► Elasticsearch ─► Kibana
                                                        ▲   └──► quarantaine
Générateur d'événements ─► journal ─► Filebeat ─────────┘
```

Chaque ligne reçoit une étiquette de qualité :

| Qualité | Ce que ça veut dire | Exemple |
| --- | --- | --- |
| `valide` | Rien à changer | |
| `corrigee` | Seule l'écriture change | « OM » devient « Orange Money » |
| `signalee` | Ligne gardée, valeur fausse vidée | Réduction de 150 % |
| `rejetee` | Ligne mise en quarantaine, valeurs d'origine conservées | Paiement de -15 000 FCFA |

Le détail se trouve dans [docs/anomalies.md](docs/anomalies.md), et les choix techniques dans [docs/architecture.md](docs/architecture.md).

## Lancer le projet

Il faut Docker avec Compose, `make`, environ 6 Go de mémoire libre et 10 Go de disque.

```bash
git clone https://github.com/ousmajalloh405-eng/edusmart-decision-platform.git
cd edusmart-decision-platform
make tout
```

Le premier lancement télécharge les images, ce qui peut être long selon la connexion. Ouvre ensuite <http://localhost:5601/app/dashboards>.

Pour comprendre chaque étape, lance-les une par une :

| Commande | Ce qu'elle fait |
| --- | --- |
| `make sources` | Démarre les 4 bases et y charge les fichiers bruts |
| `make extraire` | Lit les 5 sources et écrit `data/bronze` |
| `make liberer` | Arrête les bases déjà lues pour rendre leur mémoire à ELK |
| `make elk` | Démarre Elasticsearch, Logstash et Kibana, installe les tableaux de bord |
| `make verifier` | Compare les lignes extraites et indexées, crée les fiches étudiants |
| `make direct` | Lance le flux temps réel |
| `make etat` | Montre les conteneurs et les index |
| `make stop` | Arrête tout sans effacer les données |

Si Elasticsearch s'arrête tout seul, la cause la plus fréquente est `vm.max_map_count` ou un manque de mémoire. `docker compose --profile elk logs elasticsearch` le dit dans ses dernières lignes.

## Les tableaux de bord

| Tableau | Question |
| --- | --- |
| 0 - Vue du directeur | Qui vient de se connecter, de payer, de finir un quiz, un devoir, un cours ou un module ? Qui repart sans rien faire ? |
| 1 - Qualité des données | Quelles données peut-on croire, et que faut-il corriger à la source ? |
| 2 - Pilotage | Combien d'inscriptions, d'encaissements, quels résultats ? |
| 3 - Temps réel | Que se passe-t-il en ce moment ? |
| 4 - Fiches étudiants | Quels dossiers un enseignant devrait-il regarder ? |
| 5 - Cours, quiz et connexions | Quels cours et quiz existent, et qui se connecte ? |
| 6 - Les 5 sources | Que contient chaque source, expliqué simplement ? |

![Vue du directeur](docs/captures/directeur.png)
![Suivi d'un seul étudiant](docs/captures/suivi.png)
![Les 5 sources](docs/captures/sources.png)
![Pilotage](docs/captures/pilotage.png)
![Temps réel](docs/captures/direct.png)
![Fiches étudiants](docs/captures/fiches.png)
![Cours, quiz et connexions](docs/captures/cours.png)

## Tests

`make test` vérifie les règles de nettoyage. À chaque envoi de code, GitHub Actions lance aussi la pile complète, compare les comptages, contrôle le temps réel et ouvre les tableaux de bord dans un navigateur.

## Difficultés rencontrées

- **Relier les étudiants.** Une première version associait les sources à partir d'un tirage au hasard, ce qui mélangeait des personnes différentes. Seuls les codes LMS de MySQL et Redis se correspondent vraiment, une fois écrits avec le même nombre de chiffres.
- **Logstash et MongoDB.** Logstash n'a pas d'entrée officielle pour MongoDB. L'extraction passe donc par Python et des fichiers NDJSON.
- **Traitement en parallèle.** Logstash nettoie plusieurs documents à la fois. Des variables partagées auraient mélangé leurs anomalies : chaque fil d'exécution a les siennes.
- **Heure de l'événement.** Sans filtre `date`, Kibana affiche l'heure de lecture du fichier au lieu de celle de l'événement.

## Limites

- Les données sont fictives et tirées au hasard. Les tableaux montrent que le pipeline fonctionne, pas une réalité scolaire : un score moyen de 50 % vient du générateur.
- `notes.csv` et `events.jsonl` sont trop lourds pour le dépôt. Ils sont **recréés par simulation** avec les règles des scripts des groupes. Pour utiliser les originaux, dépose-les dans `data/brut/mysql/` et `data/brut/mongodb/` avant `make sources`.
- La colonne `valide` des notes contredit souvent le score. La réussite affichée est calculée : 50 % ou plus.
- PostgreSQL n'a aucune clé commune avec les autres sources. Les fiches étudiants ne contiennent donc ni nom ni paiement.
- La sécurité d'Elasticsearch est désactivée. C'est acceptable sur son propre ordinateur avec des données fictives, jamais en production.

## Crédits

Projet réalisé dans le cadre de la formation Dev Data P8 de Sonatel Academy (Orange Digital Center, Dakar). Les données des cinq sources ont été produites par les groupes de la promotion ; la source Redis vient du dépôt [yba01/redis_source](https://github.com/yba01/redis_source). Intégration : Ousmane Diallo.
