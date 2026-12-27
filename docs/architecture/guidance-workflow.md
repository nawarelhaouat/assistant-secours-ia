# Guidage étape par étape (LangGraph)

`POST /api/guide` guide l'utilisateur une étape à la fois. Le LLM ne fait que classer
les messages et extraire les observations. Les règles choisissent l'étape, et les
consignes sont citées mot pour mot des fiches. **Rien n'est validé médicalement.**

## Les six tâches

| Tâche | Où | En bref |
|---|---|---|
| Intégrer LangGraph | `api/app/orchestration/guidance.py`, `assistance.py` | les fonctions existantes deviennent les nœuds d'un graphe |
| Structurer les protocoles | `api/app/domain/protocols/data/*.yaml`, `library.py` | étapes, questions et étape suivante pour chaque réponse |
| Garder l'état de session | `api/app/orchestration/state.py`, `sessions.py` | étape, observations et réponses, en mémoire |
| Questions prédéfinies | `api/app/domain/protocols/clarification.py`, `questions.py` | une question à la fois, seulement si elle change la suite |
| Adapter le guidage | `api/app/domain/protocols/adaptation.py` | changement de protocole selon la situation |
| Repli sécurisé | `api/app/guardrails/guidance.py` | arrêt du guidage et renvoi vers le 141 et le 15 |

## Le graphe

Une requête HTTP est une exécution du graphe.

```mermaid
graph TD
    start([requête]) -->|message| understand
    start -->|réponse| answer
    start -->|changement| adapt
    understand --> clarify & adapt & fallback
    answer --> clarify & adapt & navigate
    clarify -->|protocole trouvé| navigate
    clarify -->|situation non prise en charge| fallback
    clarify -->|question posée| fin([réponse])
    adapt -->|autre étape| navigate
    adapt -->|même étape| fin
    navigate -->|nouveau protocole| retrieve
    navigate -->|étape suivante| fin
    retrieve --> fin
    fallback --> fin
```

* `understand` : seul nœud qui appelle le LLM.
* `clarify` : pose la prochaine question utile ou choisit le protocole.
* `adapt` : applique un changement de situation.
* `navigate` : va à l'étape cible et saute les questions dont la réponse est connue.
* `retrieve` : ajoute la fiche complète (RAG). Si Qdrant est arrêté, les étapes restent disponibles.
* `fallback` : arrête le guidage.
* `record` (non dessiné) : dernier nœud de chaque tour. Il écrit le journal d'où vient le
  [bilan pour les secours](first-aid-report.md), sans rien changer au guidage.

## Règles principales et leur source

| Règle | Source |
|---|---|
| Ordre : hémorragie, obstruction, réponse, respiration, malaise, brûlure | Logigrammes PSC, LOGI 00 |
| Ne répond pas et respiration anormale : arrêt cardiaque | PSC 02PR03 |
| Doute sur la respiration : traité comme un arrêt cardiaque | ERC 2025 Réanimation de base, p. 9 |
| La réanimation n'est jamais interrompue par un problème moins urgent | PSC 02PR03, note 4 |
| La victime répond de nouveau : fiche « Malaises » | PSC 02PR03 et 02PR04 |
| Cause inconnue ou traumatique : laisser sur le dos | PSC 02PR04 |

Choix de l'équipe, sans source : une gravité de brûlure inconnue est traitée comme grave.
Les titres des étapes et les questions, en quatre langues, sont aussi rédigés par l'équipe.
Ils sont **à relire par un référent**.

## Quand le guidage s'arrête

* situation hors des six catégories ;
* questions prédéfinies épuisées sans comprendre la situation ;
* échec de l'analyse avant le début d'un protocole (HTTP 502 ou 503).

Pendant un protocole, un échec du LLM garde l'étape à l'écran et les boutons continuent de fonctionner.

## Sessions

Les sessions sont dans la mémoire de l'API : pas de base de données dans le MVP. Elles sont
perdues au redémarrage, ou après `SESSION_TTL_MINUTES` (60) sans activité. L'API doit garder un
seul worker Uvicorn. Pour les conserver plus tard, il suffit de remplacer `InMemorySaver` par un
autre checkpointer LangGraph dans `sessions.py`.

## Exemple

```jsonc
// 1. Description
{"message": "Il saigne beaucoup du bras, il est conscient."}
// 2. Réponse à la question : prompt.id et un des choix de la réponse précédente
{"session_id": "…", "answer": {"prompt_id": "step:external_bleeding/site:1", "choice": "wound"}}
// 3. La situation change
{"session_id": "…", "event": "unresponsive"}
```

## Modifier un protocole

1. Modifier le fichier YAML dans `api/app/domain/protocols/data/`.
2. Lancer `python scripts/check_protocol_steps.py` : chaque consigne doit exister dans le PDF.
3. Lancer `pytest`. Un lien cassé ou une réponse oubliée empêche aussi l'API de démarrer.
