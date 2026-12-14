# Backlog du Sprint 1 : suivi des 37 tâches

Convention de responsabilité (affectation prévue, pas un relevé des contributions individuelles) :
Membre 1 = infrastructure et backend ; Membre 2 = IA et TALN ; Les deux = initialisation, intégration et validation.

Légende des statuts : **Implémenté et vérifié** ; **Implémenté, non exécuté** ; **Partiellement implémenté** ; **Bloqué** ; **Non commencé**.

Date de mise à jour : 2026-12-14.

## A. Initialisation du projet

| ID | Description | Responsable | Statut | Preuve d'implémentation | Fichiers | Reste à faire |
|---|---|---|---|---|---|---|
| A1 | Initialisation du dépôt Git et commit initial | Les deux | Implémenté et vérifié | `git log` : commit initial sur `main`, branches créées | `.git/` | Créer le dépôt distant et pousser (action de l'équipe) |
| A2 | Structure modulaire du projet | Les deux | Implémenté et vérifié | arborescence conforme, imports testés par 187 tests | `api/app/*`, `tests/`, `docs/`, `scripts/`, `data/` | |
| A3 | Gestion des dépendances versionnées | Les deux | Implémenté et vérifié | installation pip et build Docker réussis avec les versions épinglées | `api/pyproject.toml`, `docs/setup/dependencies.md` | |
| A4 | `.gitignore`, `.env.example`, exclusion des secrets | Les deux | Implémenté et vérifié | `git status --ignored` : caches exclus, aucun `.env` suivi | `.gitignore`, `.env.example` | |
| A5 | Documentation du workflow Git (main, develop, feature/*) | Les deux | Implémenté et vérifié | branches `develop`, `feature/backend-infra`, `feature/nlp-classification` créées localement | `docs/setup/git-workflow.md` | |
| A6 | README et documentation technique | Les deux | Implémenté et vérifié | README complet, docs architecture/API/setup | `README.md`, `docs/` | Relecture croisée par l'équipe |

## B. Infrastructure et conteneurisation

| ID | Description | Responsable | Statut | Preuve d'implémentation | Fichiers | Reste à faire |
|---|---|---|---|---|---|---|
| B1 | Docker Compose (API, Ollama, Qdrant) | Membre 1 | Implémenté et vérifié | `docker compose config` valide ; 3 conteneurs `healthy` | `docker-compose.yml` | |
| B2 | Dockerfile du backend | Membre 1 | Implémenté et vérifié | image `assistant-secours-ia/api:0.1.0` construite ; utilisateur non root, FS en lecture seule | `api/Dockerfile`, `api/.dockerignore` | |
| B3 | Réseaux privés et exposition minimale | Membre 1 | Implémenté et vérifié | seul `127.0.0.1:8000` publié ; Qdrant injoignable depuis l'hôte ; Qdrant sans accès Internet (`Network is unreachable`) | `docker-compose.yml`, `docker-compose.setup.yml`, `docker-compose.dev.yml` | Filtrage de sortie de l'API (production) |
| B4 | Volumes persistants, health checks, politiques de redémarrage | Membre 1 | Implémenté et vérifié | volumes `secours_ollama_models`, `secours_qdrant_data` ; health checks verts | `docker-compose.yml` | |
| B5 | Configuration centralisée (Pydantic Settings) | Membre 1 | Implémenté et vérifié | tests `tests/unit/test_config.py` | `api/app/core/config.py`, `.env.example` | |
| B6 | Script de vérification des services | Membre 1 | Implémenté et vérifié | `scripts/check_services.py` : toutes les vérifications `[OK]` | `scripts/check_services.py` | |

## C. Développement du backend FastAPI

| ID | Description | Responsable | Statut | Preuve d'implémentation | Fichiers | Reste à faire |
|---|---|---|---|---|---|---|
| C1 | Application FastAPI, lifespan, injection de dépendances | Membre 1 | Implémenté et vérifié | démarrage Uvicorn dans le conteneur ; tests d'intégration | `api/app/application.py`, `api/app/dependencies.py`, `api/main.py` | |
| C2 | Endpoint `GET /health` | Membre 1 | Implémenté et vérifié | 200 en local et dans Docker | `api/app/routes/health.py` | |
| C3 | Endpoint `GET /ready` (Qdrant rapporté séparément) | Membre 1 | Implémenté et vérifié | 503 avant téléchargement du modèle, 200 après | `api/app/routes/health.py` | |
| C4 | Endpoint `POST /api/classify` | Les deux | Implémenté et vérifié | requêtes réelles via Docker et modèle local | `api/app/routes/classification.py` | |
| C5 | Validation des requêtes | Membre 1 | Implémenté et vérifié | 11 cas d'entrées invalides testés (422 structuré) | `api/app/schemas/requests.py`, `api/app/guardrails/input_validation.py` | |
| C6 | Gestion centralisée des erreurs | Membre 1 | Implémenté et vérifié | tests 404/422/500/502/503, aucune trace exposée | `api/app/core/error_handlers.py`, `api/app/core/exceptions.py` | |
| C7 | Documentation OpenAPI/Swagger et journalisation structurée | Membre 1 | Implémenté et vérifié | `/docs` accessible ; logs JSON sans contenu utilisateur (test dédié) | `api/app/core/logging.py` | |

## D. Configuration du LLM local

| ID | Description | Responsable | Statut | Preuve d'implémentation | Fichiers | Reste à faire |
|---|---|---|---|---|---|---|
| D1 | Évaluation matérielle et choix du modèle | Membre 2 | Implémenté et vérifié | CPU Ryzen 5 4650U, 16 Go, sans GPU dédié : choix de `qwen2.5:7b` | `docs/setup/model-selection.md` | Réévaluer 14B sur machine GPU |
| D2 | Interface d'inférence indépendante du moteur | Membre 2 | Implémenté et vérifié | protocole `InferenceClient` ; tests avec client simulé | `api/app/inference/base.py` | |
| D3 | Client Ollama (JSON structuré, température 0, délais) | Membre 2 | Implémenté et vérifié | tests `test_ollama_client.py` ; appels réels réussis | `api/app/inference/ollama_client.py` | |
| D4 | Script d'initialisation du modèle | Membre 2 | __D4_STATUS__ | __D4_EVIDENCE__ | `scripts/setup_model.py`, `docker-compose.setup.yml` | __D4_REMAINING__ |
| D5 | Vérification de l'inférence locale multilingue et temps de réponse | Membre 2 | __D5_STATUS__ | __D5_EVIDENCE__ | `results/sprint-1/` | __D5_REMAINING__ |

## E. Classification et extraction TALN

| ID | Description | Responsable | Statut | Preuve d'implémentation | Fichiers | Reste à faire |
|---|---|---|---|---|---|---|
| E1 | Taxonomie des urgences (énumérations contrôlées) | Membre 2 | Implémenté et vérifié | `test_enums.py` | `api/app/domain/emergencies/enums.py` | |
| E2 | Extraction des observations avec preuves textuelles | Membre 2 | Implémenté et vérifié | `test_extraction.py` ; évaluation réelle | `api/app/nlp/extraction.py`, `api/app/schemas/observations.py` | |
| E3 | Prompt de classification versionné, exemples synthétiques | Membre 2 | Implémenté et vérifié | `classification-v1.0.0` ; exemples validés par test | `api/app/nlp/prompts.py` | Itérer sur les erreurs observées |
| E4 | Gestion multilingue (FR, AR, darija arabe et latin, mixte) | Membre 2 | __E4_STATUS__ | __E4_EVIDENCE__ | `api/app/nlp/language.py`, `api/app/nlp/prompts.py` | __E4_REMAINING__ |
| E5 | Négations, ambiguïtés, contradictions, informations manquantes | Membre 2 | Implémenté et vérifié | `tests/scenarios/test_negation_ambiguity.py` ; cas réels de l'évaluation | `api/app/domain/emergencies/rules.py` | |
| E6 | Schémas Pydantic stricts du résultat TALN | Membre 2 | Implémenté et vérifié | `test_output_validation.py` (champs inconnus, valeurs hors liste rejetés) | `api/app/schemas/llm_output.py`, `api/app/schemas/responses.py` | |
| E7 | Validation métier déterministe | Les deux | Implémenté et vérifié | `test_rules.py` | `api/app/domain/emergencies/rules.py` | |
| E8 | Repli sécurisé (statuts et raisons prédéfinis) | Les deux | Implémenté et vérifié | `test_fallback.py`, tests 502/503 | `api/app/guardrails/fallback.py` | Validation des messages par un référent |

## F. Intégration et validation

| ID | Description | Responsable | Statut | Preuve d'implémentation | Fichiers | Reste à faire |
|---|---|---|---|---|---|---|
| F1 | Intégration du pipeline complet | Les deux | Implémenté et vérifié | requête HTTP réelle jusqu'à la réponse JSON validée | `api/app/nlp/service.py` | |
| F2 | Déploiement et connectivité Qdrant | Membre 1 | Implémenté et vérifié | `/ready` : `vector_store up` ; `/readyz` OK via override de dev ; test live | `api/app/retrieval/qdrant_client.py` | Ingestion et recherche (Sprint 2) |
| F3 | Garde-fous initiaux | Les deux | Implémenté et vérifié | `tests/security/test_output_enforcement.py` | `api/app/guardrails/` | |
| F4 | Tests automatisés (unitaires, intégration, scénarios, sécurité, live) | Les deux | __F4_STATUS__ | __F4_EVIDENCE__ | `tests/` | |
| F5 | Jeu d'évaluation synthétique, script et exécution | Les deux | __F5_STATUS__ | __F5_EVIDENCE__ | `data/evaluation/`, `scripts/evaluate_classification.py`, `results/sprint-1/` | __F5_REMAINING__ |
