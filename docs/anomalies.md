# Anomalies : ce qui a été trouvé et ce que le pipeline en fait

Trois traitements, du plus léger au plus fort :

- **Corrigée** : seule l'écriture change, le sens est certain. « OM » devient « Orange Money ».
- **Signalée** : la ligne reste utilisable. La valeur fausse est vidée et l'anomalie est notée.
- **Rejetée** : la ligne fausserait les calculs. Elle part en quarantaine avec ses valeurs d'origine.

Les nombres ci-dessous viennent des fichiers livrés par les groupes, sauf les deux entités marquées *(simulé)*.

## PostgreSQL

| Anomalie | Lignes | Traitement |
| --- | ---: | --- |
| 8 écritures du sexe | 9 357 | Corrigée en M ou F |
| Sexe absent | 1 866 | Signalée |
| Matricule `ETU1000` partagé | 1 496 | Signalée. `id_etudiant` reste la clé fiable |
| Né dans le futur ou moins de 15 ans | 1 503 | Signalée, date vidée |
| Téléphone en trois formats | 9 618 | Corrigée en `+221…` |
| Inscription sans étudiant | 2 182 | Rejetée |
| Réduction de -20 % ou 150 % | 5 834 | Signalée, réduction vidée |
| Paiement négatif, nul ou de 15 000 000 FCFA | 8 993 | Rejetée |
| Paiement sans inscription | 2 998 | Rejetée |
| Référence `REF_DOUBLON_123` | 1 543 | Signalée |

Le plafond d'un paiement est le coût de la filière la plus chère : 1 850 000 FCFA.

## MySQL

| Anomalie | Lignes | Traitement |
| --- | ---: | --- |
| Progression au-dessus de 100 % | 4 345 | Rejetée. La ramener à 100 serait inventer un résultat |
| Progression négative | 1 753 | Rejetée |
| Module inexistant | 1 525 | Signalée |
| Durée de connexion fausse alors que les deux dates existent | 63 709 | Corrigée, recalculée avec les dates |
| Déconnexion absente | 16 018 | Signalée |
| Quiz de durée nulle ou négative | 1 631 | Signalée, durée vidée |
| Quiz de plus de 180 minutes | 1 629 | Signalée, durée vidée |
| Score négatif *(simulé)* | 38 551 | Rejetée |
| Score supérieur au maximum du quiz *(simulé)* | 246 885 | Rejetée |

Plus de la moitié des notes sont rejetées. Le script du groupe tire un score entre -10 et 120 sans regarder le maximum du quiz : c'est un défaut du générateur, pas du nettoyage.

## Ressources humaines, MongoDB et Redis

| Source | Anomalie | Lignes | Traitement |
| --- | --- | ---: | --- |
| CSV | Dates `JJ-MM-AAAA`, dans une colonne nommée « annee » | 24 210 | Corrigée |
| CSV | Identifiant d'absence utilisé deux fois ou plus | 5 693 | Signalée, chaque ligne est gardée |
| CSV | Même salaire présent deux fois | 61 | La copie est rejetée |
| CSV | Département écrit de deux ou trois façons | 8 | Corrigée |
| MongoDB *(simulé)* | Événement sans étudiant | 6 000 | Signalée |
| MongoDB *(simulé)* | Doublon exact | 2 005 | Rejetée |
| MongoDB *(simulé)* | Dates en trois formats | 9 945 | Corrigée |
| Redis | Progression au-dessus de 100 % | 124 | Rejetée |
| Redis | Session sans durée de vie | 156 | Signalée |
| Redis | Notification en double | 211 | Signalée |

## Décisions à connaître pour la soutenance

- **1 veut dire M et 0 veut dire F.** Le cahier des charges cite « Homme / Femme » puis « 1 / 0 » dans le même ordre. C'est une hypothèse.
- **Un étudiant de moins de 15 ans est une erreur.** Le seuil se change dans `nettoyer.rb`.
- **La date de référence est le 31 juillet 2026**, jour de l'export des groupes. Sans elle, une inscription « future » deviendrait normale en relançant le projet plus tard.
