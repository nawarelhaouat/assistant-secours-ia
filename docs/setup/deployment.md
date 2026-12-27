# Déployer l'assistant

`docker-compose.prod.yml` ajoute au projet le chatbot, servi par [Caddy](https://caddyserver.com/docs/), et met la page
et l'API derrière une seule adresse. Rien d'autre n'est accessible : ni l'API directement, ni Ollama, ni Qdrant.

```mermaid
graph LR
    nav([navigateur]) -->|une seule adresse| web[web : Caddy]
    web -->|page| web
    web -->|/api| api[API]
    api --> ollama[Ollama] & qdrant[Qdrant]
```

> **Aucun hébergement n'est choisi, et rien n'est en ligne.** Le contenu n'est
> [pas validé médicalement](../validation/README.md) : garder l'application sur un ordinateur, ou dans une démonstration
> avec des données simulées.

## Sur un ordinateur (démonstration)

Les commandes sont les mêmes dans cmd, PowerShell et bash, à la racine du projet.

**1. Une seule fois : modèles et fiches.** À sauter si le chatbot fonctionne déjà sur cette machine : les modèles et
l'index sont dans des volumes Docker, réutilisés tels quels.

```
docker compose -f docker-compose.yml -f docker-compose.setup.yml up -d ollama
docker compose exec ollama ollama pull qwen2.5:7b
docker compose exec ollama ollama pull bge-m3
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d ollama qdrant
python -m pip install "./api[rag]"
python scripts/build_chunks.py
python scripts/index_protocols.py --ollama-url http://localhost:11435
```

Pour la dictée : `python scripts/setup_speech.py`.

**2. Démarrer.**

```
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
```

Ouvrir <http://localhost:8080>. Le micro et la position fonctionnent, car `localhost` est accepté par les navigateurs.

**3. Arrêter.** Les modèles sont gardés, les sessions sont effacées.

```
docker compose -f docker-compose.yml -f docker-compose.prod.yml down
```

Pour revenir au mode développement (API sur le port 8000, `/docs`), relancer la commande habituelle avec
`docker-compose.dev.yml`.

## Sur un serveur avec un nom de domaine

À faire seulement après la liste ci-dessous. Dans `.env` :

```
SITE_ADDRESS=secours.example.ma
WEB_BIND=0.0.0.0
WEB_PORT=80
WEB_HTTPS_PORT=443
```

Le nom de domaine doit pointer vers le serveur, avec les ports 80 et 443 ouverts. Caddy obtient alors le certificat
https tout seul. Https est obligatoire : sans lui, les navigateurs refusent le micro et la position.

**Mémoire.** Il faut 16 Go de RAM pour `qwen2.5:7b`, plus 1,6 Go avec la dictée. Sans carte graphique, une réponse
prend environ 20 secondes, et les demandes simultanées attendent leur tour.

## Avant d'ouvrir à d'autres personnes

- [ ] Relecture par une personne qualifiée, [page signée](../validation/README.md).
- [ ] Résultats de l'[évaluation](../evaluation/protocol.md) jugés acceptables par cette personne.
- [ ] Données de santé : ce sont des données sensibles pour la
      [loi 09-08](https://www.cndp.ma/wp-content/uploads/2022/08/Loi-09-08-Fr.pdf), qui prévoit une autorisation
      préalable (articles 12 et 21) ou, dans un cadre de soins, une déclaration (article 22). Demander à la CNDP ce qui
      s'applique **avant** de traiter de vraies données.
- [ ] `LLM_PROVIDER=ollama`. Avec `groq`, les messages partent chez un prestataire à l'étranger.
- [ ] Accès limité aux personnes prévues : l'application n'a pas de comptes, et aucune limite de demandes par personne.
- [ ] Hébergeur et pays choisis, et une personne chargée des mises à jour.

## Limites connues

* Un seul processus pour l'API : les sessions sont dans sa mémoire et disparaissent à chaque redémarrage.
* Pas de sauvegarde à prévoir : aucune conversation n'est enregistrée.
* Pas de surveillance : `docker compose ps` indique si chaque service est en bonne santé.

## En cas de problème

| Symptôme | Cause et solution |
|---|---|
| `!reset` refusé au démarrage | Docker Compose trop ancien : mettre à jour Docker Desktop. |
| Le port 8080 est déjà pris | `WEB_PORT=8090` dans `.env`. |
| « Erreur technique » à chaque message | Le modèle manque : `docker compose exec ollama ollama list`. |
| « La fiche complète n'est pas indexée » | Refaire l'indexation (étape 1). Les étapes du guidage restent disponibles. |
| Page inaccessible depuis un téléphone | Normal : elle n'est ouverte qu'à cet ordinateur. Il faut un nom de domaine et https. |
