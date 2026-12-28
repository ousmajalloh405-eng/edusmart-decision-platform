# Toutes les commandes du projet. « make » seul affiche l'aide.
.DEFAULT_GOAL := aide
DC := docker compose
ELK := $(DC) --profile elk

aide: ## Affiche cette aide
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-14s %s\n", $$1, $$2}'

.env:
	cp .env.example .env

tout: sources extraire liberer elk verifier direct ## Lance le projet complet, étape par étape
	@echo "Terminé. Kibana : http://localhost:5601/app/dashboards"

sources: .env ## 1. Démarre les bases et charge les données brutes
	$(DC) up -d --wait postgres mysql mongodb redis
	$(DC) run --rm --build chargement

extraire: .env ## 2. Extrait les 5 sources vers data/bronze
	$(DC) run --rm extraction

liberer: .env ## 3. Arrête les bases déjà extraites pour rendre la mémoire à ELK
	$(DC) stop postgres mysql mongodb

elk: .env ## 4. Démarre Elasticsearch, Logstash et Kibana, installe les tableaux de bord
	$(ELK) up -d --build elasticsearch logstash kibana
	$(ELK) run --rm --no-deps tableaux

verifier: .env ## 5. Vérifie qu'aucune ligne n'est perdue et crée les fiches étudiants
	$(DC) run --rm --no-deps verification

direct: .env ## 6. Lance le flux temps réel (générateur + Filebeat)
	$(DC) --profile elk --profile direct up -d generateur filebeat

stop: .env ## Arrête tout, garde les données
	$(DC) --profile elk --profile direct --profile etapes stop

etat: .env ## Montre les conteneurs et les index
	@$(DC) --profile elk --profile direct ps
	@curl -s 'http://localhost:9200/_cat/indices/edusmart-*,etudiants-360?v&h=index,docs.count,store.size&s=index'

test: ## Teste les règles de nettoyage sans démarrer la pile (Ruby requis)
	ruby tests/test_nettoyage.rb

.PHONY: aide tout sources extraire liberer elk verifier direct stop etat test
