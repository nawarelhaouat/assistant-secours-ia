# Guidage étape par étape (LangGraph)

`POST /api/guide` guide l'utilisateur une étape à la fois. Le LLM ne fait que classer
les messages, extraire les observations et reconnaître une réponse prévue. Les règles
choisissent l'étape. Les consignes sont des reformulations écrites à l'avance dans les
quatre langues, et le texte exact de la fiche reste visible sous « Source ». **Rien n'est validé médicalement.**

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
    adapt -->|même étape| interpret
    interpret -->|le message répond à la question| answer
    interpret -->|même étape| fin
    navigate -->|nouveau protocole| retrieve
    navigate -->|étape suivante| fin
    retrieve --> fin
    fallback --> fin
```

* `understand` : classe le message avec le LLM.
* `clarify` : pose la prochaine question utile ou choisit le protocole.
* `adapt` : applique un changement de situation.
* `interpret` : cherche dans le message la réponse à la question affichée.
* `navigate` : va à l'étape cible et saute les questions dont la réponse est connue.
* `retrieve` : ajoute la fiche complète (RAG). Si Qdrant est arrêté, les étapes restent disponibles.
* `fallback` : arrête le guidage.
* `record` (non dessiné) : dernier nœud de chaque tour. Il écrit le journal d'où vient le
  [bilan pour les secours](first-aid-report.md), sans rien changer au guidage.

## Réponses tapées et informations déjà données

Une réponse tapée vaut un bouton. L'ordre de lecture (`api/app/nlp/`) :

1. le mot exact (« oui », « fait ») ou une réponse courte qui commence par oui ou non ;
2. des mots-clés dans les quatre langues (`keywords.py`), sans LLM ;
3. le LLM (`answers.py`), qui choisit une des réponses prévues et cite les mots du message. Sans citation exacte, sa
   réponse est ignorée.

Une information déjà écrite n'est pas redemandée : « il saigne du bras » mène directement à la compression. Seuls les
mots-clés sont utilisés avant que la question soit posée, car le LLM croit voir une réponse dans des mots sans rapport.

Garde-fous :

* un état qui s'aggrave passe toujours avant la question ;
* le LLM seul ne conclut jamais que la personne répond ou respire normalement ;
* une brûlure n'est jamais supposée légère ;
* un garrot demande deux informations écrites par l'utilisateur : le sang coule encore, et la plaie est sur un membre.

* une question (« et maintenant ? », « je fais quoi ? ») ou un simple « ok » ne valide jamais une étape : le bilan
  dirait aux secours qu'un geste a été fait ;
* en cas d'étouffement, la question est « est-elle éveillée ? » et non « répond-elle ? » : une personne éveillée qui
  s'étouffe ne peut pas parler.

Si la réponse n'est pas comprise, la question est reposée avec des mots plus simples et les mêmes boutons.
Un message qui ne change rien affiche de nouveau l'étape en cours. « La situation a changé » n'est annoncé que si l'état
de la personne a changé, pas quand une étape terminée mène à un autre protocole.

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
Les consignes affichées, les titres et les questions, en quatre langues, sont aussi rédigés par l'équipe.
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
2. Modifier le texte affiché, dans les quatre langues, dans `api/app/domain/protocols/texts/`.
3. Lancer `python scripts/check_protocol_steps.py` : chaque citation doit exister dans le PDF.
4. Lancer `python scripts/build_review_pack.py` pour mettre à jour le dossier de relecture.
5. Lancer `pytest`. Un lien cassé ou une réponse oubliée empêche aussi l'API de démarrer.
