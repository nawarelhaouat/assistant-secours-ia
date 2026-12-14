# État d'avancement du Sprint 1 : fondations techniques et traitement automatique du langage

**Projet :** assistant conversationnel agentique, sécurisé et multilingue d'aide aux premiers secours (Maroc)
**Sprint :** 1, fondations techniques et TALN
**Date :** 14 décembre 2026
**Nature :** prototype académique, données simulées uniquement, aucune validation médicale

## 1. Introduction

Le Sprint 0 a fixé les exigences fonctionnelles et non fonctionnelles, les diagrammes UML, l'architecture cible et les principes de sécurité du projet. Le Sprint 1 avait pour but de transformer ces choix en une base logicielle exécutable : un backend capable de recevoir un message en langage naturel, d'identifier une catégorie d'urgence potentielle et d'en extraire des observations structurées, au moyen d'un modèle de langage hébergé localement.

Ce document présente les travaux réalisés, les vérifications effectivement menées et les résultats obtenus. Il distingue explicitement ce qui a été implémenté et vérifié de ce qui reste partiel ou non exécuté.

[screenshot architecture du Sprint 1]

## 2. Objectifs du Sprint 1

1. Mettre en place un dépôt structuré, versionné et reproductible.
2. Conteneuriser le backend, le moteur d'inférence Ollama et la base vectorielle Qdrant.
3. Développer une API FastAPI exposant la santé, la disponibilité et la classification.
4. Intégrer un LLM local de la famille Qwen2.5 adapté au matériel disponible.
5. Implémenter la classification des urgences et l'extraction des observations en français, arabe standard et darija.
6. Valider strictement les sorties du modèle et prévoir des comportements de repli maîtrisés.
7. Fournir des tests automatisés, un jeu d'évaluation synthétique et une documentation complète.

## 3. Périmètre du sprint

Le rôle du LLM est volontairement restreint : compréhension du message, choix d'une catégorie parmi une liste fermée et extraction d'observations. Il ne produit ni instruction de premiers secours, ni diagnostic, ni recommandation de traitement. Toute décision médicale relèvera, dans les sprints suivants, de règles déterministes et de protocoles validés et versionnés.

Hors périmètre : interface React, comptes utilisateurs, référentiel de protocoles, ingestion documentaire, embeddings BGE-M3, recherche sémantique et RAG, orchestration LangGraph complète, arbres de décision médicaux, Whisper, synthèse vocale, GPS, rapports, déploiement en production et validation clinique.

## 4. Travaux réalisés

| Lot | Contenu | Bilan |
|---|---|---|
| A. Initialisation | dépôt Git, structure modulaire, dépendances épinglées, workflow Git, documentation | réalisé et vérifié |
| B. Infrastructure | Docker Compose à trois services, réseaux, volumes, health checks, configuration centralisée, script de vérification | réalisé et vérifié |
| C. Backend | application FastAPI, `/health`, `/ready`, `/api/classify`, validation, gestion des erreurs, Swagger | réalisé et vérifié |
| D. LLM local | choix matériel, interface d'inférence, client Ollama, script d'initialisation, essais multilingues | __LOT_D__ |
| E. TALN | taxonomie, extraction ancrée, prompt versionné, multilinguisme, négations et ambiguïtés, règles déterministes, repli | réalisé et vérifié (performances mesurées sur jeu synthétique) |
| F. Intégration | pipeline complet, Qdrant, garde-fous, tests, évaluation | __LOT_F__ |

Le suivi détaillé des 37 tâches figure dans `docs/sprint-1/backlog.md`.

## 5. Mise en place de l'environnement technique

L'inspection initiale a montré un dépôt vide, sur un poste Windows 10 Pro disposant de Python 3.12.10, Docker 29.8.1 (Compose v5.5.1), Git 2.56 et d'une installation native d'Ollama 0.40.22 contenant déjà le modèle `qwen2.5:7b`. Le projet a donc été initialisé de zéro.

Les dépendances Python ont été résolues ensemble puis épinglées dans `api/pyproject.toml` : FastAPI 0.168.0, Starlette 1.10.0, Uvicorn 0.57.0, Pydantic 2.14.4, Pydantic Settings 2.16.4, HTTPX 0.29.0, ainsi que Pytest 9.2.0, pytest-asyncio 1.5.0 et Ruff 0.17.7 pour la qualité, et Matplotlib 3.11.2 pour l'évaluation. Les images de conteneurs sont également épinglées (`ollama/ollama:0.35.1`, `qdrant/qdrant:v1.19.1`, base `python:3.12-slim`).

La configuration est centralisée dans une classe Pydantic Settings alimentée par les variables d'environnement, avec des valeurs par défaut sûres et un fichier `.env.example` documenté. Aucun secret n'est versionné.

Deux particularités de l'environnement de développement ont été rencontrées et documentées : le dossier de travail était virtualisé par l'application hôte, ce qui empêchait la création d'un environnement virtuel Python et l'installation en mode éditable dans ce dossier, et provoquait un dépassement de longueur de chemin pour Git. Ces points ont été contournés par un environnement virtuel externe, l'utilisation de `PYTHONPATH=api` et l'option locale `core.longpaths`.

## 6. Infrastructure conteneurisée

L'infrastructure repose sur trois services Docker Compose : `secours-api` (FastAPI), `secours-ollama` (inférence locale) et `secours-qdrant` (base vectorielle).

- Le réseau `secours_backend` est déclaré interne : Ollama et Qdrant n'y disposent d'aucune route vers Internet. Ce point a été vérifié : une tentative de connexion sortante depuis le conteneur Qdrant échoue avec « Network is unreachable ».
- Le réseau `secours_edge` sert uniquement à publier le port de l'API, lié à `127.0.0.1:8000`. Ollama et Qdrant ne publient aucun port ; Qdrant s'est révélé injoignable depuis l'hôte, comme attendu. Le conteneur de l'API conserve techniquement un accès sortant via ce réseau, même si l'application n'appelle aucun service externe ; un filtrage de sortie relèvera du durcissement de production.
- Les communications internes utilisent les noms DNS Docker (`http://ollama:11434`, `http://qdrant:6333`), jamais `localhost`.
- Les volumes nommés `secours_ollama_models` et `secours_qdrant_data` assurent la persistance du modèle et des données.
- Des health checks conditionnent le démarrage de l'API ; l'image de l'API s'exécute sous un utilisateur non privilégié, avec un système de fichiers en lecture seule.
- La phase d'installation, qui nécessite Internet pour télécharger le modèle, est séparée de l'exécution grâce au fichier `docker-compose.setup.yml`. Deux variantes documentées complètent la configuration : `docker-compose.dev.yml` (exposition locale de Ollama et Qdrant pour le débogage) et `docker-compose.host-ollama.yml` (utilisation d'un Ollama installé sur l'hôte).

[screenshot conteneurs Docker]

## 7. Développement de l'API FastAPI

L'application est construite par une fabrique (`create_app`) qui gère le cycle de vie des clients HTTP asynchrones, l'injection des dépendances et l'enregistrement des routeurs. Elle expose :

- `GET /health` : vivacité du processus ;
- `GET /ready` : disponibilité du moteur d'inférence et du modèle (200 ou 503), Qdrant étant rapporté séparément sans être requis ;
- `POST /api/classify` : classification et extraction.

La validation des requêtes rejette les messages vides ou composés d'espaces, les JSON invalides, les champs manquants ou inattendus, les types incorrects, les langues non prises en charge et les messages trop longs, avec une structure d'erreur prévisible (`code`, `message`, `details`, `request_id`). Les erreurs inattendues renvoient un message générique, sans trace d'exécution. Les journaux sont structurés en JSON et ne contiennent jamais le texte de l'utilisateur ni la sortie brute du modèle. La documentation OpenAPI est accessible via Swagger UI.

[screenshot documentation Swagger]

## 8. Intégration du modèle de langage local

Le Sprint 0 visait Qwen2.5-14B. L'évaluation du matériel (processeur AMD Ryzen 5 PRO 4650U, 16 Go de RAM, carte graphique intégrée sans accélération CUDA, machine virtuelle Docker limitée à environ 8 Go) a conduit à retenir **Qwen2.5-7B-Instruct quantifié Q4_K_M (`qwen2.5:7b`, 4,7 Go)**. Le modèle 14B dépasse la mémoire allouée à Docker et serait trop lent en inférence sur CPU ; le modèle 3B reste une solution de repli documentée. Le choix est paramétrable par la variable `OLLAMA_MODEL`.

L'accès au modèle passe par une interface indépendante du moteur (`InferenceClient`) et une implémentation Ollama qui utilise les sorties structurées (schéma JSON transmis dans le paramètre `format`), une température nulle, une graine fixe, des délais de connexion et d'inférence configurables, et une traduction des erreurs de transport en exceptions applicatives. Le remplacement futur d'Ollama par vLLM ne nécessitera qu'une nouvelle implémentation de cette interface.

__SECTION_8_RESULTS__

[screenshot inférence Ollama]

## 9. Implémentation du module TALN

**Taxonomie.** Huit valeurs contrôlées : six situations retenues au Sprint 0 (`cardiac_arrest`, `choking`, `external_bleeding`, `burn`, `unconsciousness`, `suspected_stroke`) et deux valeurs de prudence (`out_of_scope`, `undetermined`). Une catégorie représente une urgence potentielle, pas un diagnostic.

**Extraction des observations.** Conscience (`conscious`, `unconscious`, `unknown`), respiration (`normal`, `abnormal`, `absent`, `unknown`), saignement externe (`present`, `absent`, `unknown`), signes rapportés parmi une liste fermée, description de l'incident, lieu et nombre de victimes lorsqu'il est explicitement mentionné. Chaque observation connue doit être justifiée par un extrait verbatim du message. Un module d'ancrage vérifie, après normalisation (casse, ponctuation, diacritiques arabes, variantes d'alif), que cet extrait existe réellement ; à défaut, l'observation redevient `unknown` et un avertissement est émis. Le module ne peut donc pas transformer une incertitude (« je ne sais pas s'il respire ») en observation négative.

**Prompt.** Le prompt système, versionné (`classification-v1.0.0`), décrit les catégories, les règles de préservation des négations et de l'incertitude, l'interdiction de toute consigne médicale et le traitement du message utilisateur comme une donnée délimitée. Cinq exemples synthétiques (français, darija en écriture arabe et latine, cas hors périmètre, tentative d'injection) sont fournis ; un test vérifie qu'ils respectent le schéma et qu'ils sont entièrement ancrés.

**Multilinguisme.** La langue est déterminée par le modèle, avec une heuristique déterministe de secours qui ne repose pas sur la seule écriture : marqueurs lexicaux et morphologiques du darija en écriture arabe (préfixes verbaux, négation « ما...ش ») et latine (arabizi avec chiffres 3, 7, 9), marqueurs du français et de l'arabe standard, et détection des messages mixtes.

**Négations, ambiguïtés et contradictions.** Une couche de règles déterministes, indépendante du LLM, vérifie la cohérence entre catégorie et observations (par exemple, une personne déclarée consciente ne peut pas être classée en perte de connaissance), détecte les contradictions, calcule les informations manquantes requises pour chaque catégorie et décide du besoin de clarification. Une situation ambiguë conduit à `undetermined` accompagné des catégories plausibles, jamais à une classification forcée. Le cas particulier perte de connaissance ou arrêt cardiaque, qui dépend uniquement de la respiration, est résolu par une question de clarification sur la respiration.

**Réponse contrôlée.** La réponse publique est construite exclusivement à partir d'objets applicatifs validés. Les messages destinés à l'utilisateur et les questions de clarification sont des contenus prédéfinis en français, arabe et darija.

[screenshot endpoint de classification]

[screenshot réponse JSON validée]

## 10. Mécanismes initiaux de sécurité et de validation

- Validation stricte de la sortie du modèle : objet JSON unique, énumérations fermées, champs supplémentaires interdits, types stricts, taille maximale. Toute déviation déclenche le repli `invalid_model_output`.
- Absence de tout champ de texte libre « conseil » ou « traitement » dans le schéma du modèle : une injection réussie ne peut, au pire, que choisir une mauvaise valeur d'énumération.
- Champs textuels de la réponse limités à des extraits du message de l'utilisateur.
- Délimitation du message utilisateur dans le prompt, neutralisation des balises de fermeture et signalement heuristique des tentatives d'injection (`possible_prompt_injection`).
- Statuts de repli prédéfinis (`classified`, `clarification_required`, `out_of_scope`, `technical_failure`) et raisons contrôlées (`insufficient_information`, `ambiguous_situation`, `contradictory_information`, `unsupported_situation`, `invalid_model_output`, `inference_timeout`, `inference_unavailable`). Une défaillance technique ne produit jamais d'observation inventée ni de catégorie forcée.
- Aucune confiance déclarée par le modèle n'est demandée ni utilisée.
- Inférence entièrement locale ; services internes non publiés.

Le prompt système n'est pas considéré comme un mécanisme de sécurité suffisant : l'essentiel des garanties est assuré par le code.

## 11. Tests réalisés

__SECTION_11__

[screenshot résultats des tests automatisés]

## 12. Résultats effectivement obtenus

__SECTION_12__

[screenshot disponibilité Qdrant]

[screenshot matrice de confusion expérimentale]

## 13. Difficultés rencontrées

__SECTION_13__

## 14. Limites identifiées

__SECTION_14__

## 15. État d'avancement du backlog

__SECTION_15__

## 16. Perspectives du Sprint 2

- Constitution du référentiel de protocoles validés et versionnés (`data/protocols/`), avec traçabilité des sources.
- Ingestion documentaire, embeddings BGE-M3 et collections Qdrant ; recherche sémantique puis hybride.
- Pipeline RAG strict, où le LLM ne fait que sélectionner et citer des passages de protocoles validés.
- Sélection déterministe du protocole à partir du résultat de classification (`ClassificationOutcome`).
- Amélioration du prompt à partir des erreurs relevées dans `results/sprint-1/predictions.csv` et enrichissement du jeu d'évaluation, en particulier en darija.
- Préparation de la boucle de clarification qui sera orchestrée par LangGraph au Sprint 3.

## 17. Conclusion

__SECTION_17__
