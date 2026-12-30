# Guidage étape par étape (LangGraph)

`POST /api/guide` guide l'utilisateur une étape à la fois. Le LLM comprend les messages
(intention, observations, faits, réponse prévue) et peut reformuler les textes validés pour
répondre à une question. Les règles choisissent l'étape. Les consignes sont des reformulations écrites à l'avance dans les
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
    start([requête]) -->|description| understand
    start -->|message pendant une étape| read
    start -->|réponse| answer
    start -->|changement| adapt
    understand --> clarify & fallback
    read --> adapt
    read -->|LLM en panne| fin
    answer --> clarify & adapt & navigate
    clarify -->|protocole trouvé| navigate
    clarify -->|situation non prise en charge| fallback
    clarify -->|question posée| fin([réponse])
    adapt -->|autre étape| navigate
    adapt -->|même étape| interpret
    interpret -->|le message répond à la question| answer
    interpret -->|question| respond
    interpret -->|même étape| fin
    respond --> fin
    navigate -->|nouveau protocole| retrieve
    navigate -->|étape suivante| fin
    retrieve --> fin
    fallback --> fin
```

* `understand` : classe la description avec le LLM, avant qu'un protocole commence.
* `read` : lit un message écrit pendant une étape, en un seul appel au LLM (voir plus bas).
* `clarify` : pose la prochaine question utile ou choisit le protocole.
* `adapt` : applique un changement de situation.
* `interpret` : cherche dans le message la réponse à la question affichée, sinon choisit le message prédéfini
  qui convient (explication, réassurance, matériel manquant…).
* `respond` : répond à une question à partir des textes validés, sans changer d'étape (voir plus bas).
* `navigate` : va à l'étape cible et saute les questions dont la réponse est connue.
* `retrieve` : ajoute la fiche complète (RAG). Si Qdrant est arrêté, les étapes restent disponibles.
* `fallback` : arrête le guidage.
* `talk` (non dessiné) : avant `record`, écrit les premiers mots de la réponse (voir plus bas).
* `record` (non dessiné) : dernier nœud de chaque tour. Il écrit le journal d'où vient le
  [bilan pour les secours](first-aid-report.md), sans rien changer au guidage.

## L'âge avant les gestes

Les gestes changent avec l'âge. « Un bébé, un enfant ou un adulte ? » est donc la première question de l'étouffement, et
elle est posée avant le massage cardiaque, mais après l'appel au 141 ou au 15, qui n'attend jamais.

* Elle n'est pas posée si l'âge est connu (« il a 3 ans »), si l'utilisateur est la personne blessée, ou si le message dit
  qu'un adulte évident est en danger (« mon père s'étouffe »).
* « Mon fils » peut être un bébé ou un adulte : l'âge est demandé. « Ma mère panique, mon fils s'étouffe » aussi : dès
  qu'une autre personne est citée, rien n'est supposé (`nlp/facts.py`).
* Une fois l'âge connu, `for_age` (`domain/protocols/knowledge.py`) n'affiche que les lignes de cet âge. Tant qu'il est
  inconnu, toutes les lignes restent. La source, elle, reste toujours complète.

## Comprendre un message pendant une étape

`nlp/understanding.py` fait un seul appel au LLM, qui voit l'étape affichée, la question et les derniers échanges des
deux côtés. Il renvoie, avec les mots exacts du message pour chaque élément :

| Élément | Valeurs |
|---|---|
| Intentions (plusieurs possibles) | nouveau signe, changement, geste terminé, « comment ? », « et maintenant ? », autre question, incompréhension, peur ou colère, matériel manquant, correction, réponse |
| État de la personne | conscience, respiration, saignement, signes, autre urgence |
| Faits | âge, grossesse, téléphone, aide sur place, défibrillateur, appel aux secours |
| Réponse | une des réponses prévues à la question affichée |

Ordre des règles (`adaptation.py`, puis `interpret` et `policy.py`) :

1. changement vital ou autre urgence ;
2. correction (« non, c'est son nez ») ;
3. réponse à la question, ou geste terminé ;
4. fait nouveau qui change l'étape (c'est un bébé, une voisine arrive) ;
5. sinon l'étape ne bouge pas, et un message prédéfini répond à l'intention.

Une question, une peur ou une insulte ne fait donc jamais avancer ni recommencer le protocole.

Garde-fous de lecture :

* un signe rassurant hésitant (« je crois qu'il respire un peu ») n'est jamais appliqué : l'étape continue ;
* « il ne répond plus », « il respire mal » sont aussi lus par mots-clés (`keywords.bad_signs`), dans les quatre langues :
  le LLM local a manqué « c'est fait mais il est tout pâle et il répond plus ». Cela marche aussi quand le LLM est en panne ;
* « c'est fait » lu par le LLM seul demande deux éléments concordants : l'intention et la réponse. En darija, il ne
  suffit jamais : le modèle local a lu « راني مخلوع بزاف » (je suis terrifié) comme « c'est fait ».

## Répondre à une question

| Étape | Code |
|---|---|
| Textes ouverts : l'étape affichée, ses gestes, et les étapes du champ `explains` du YAML. Jamais un geste que les règles n'ont pas choisi (garrot, etc.) | `domain/protocols/knowledge.py` |
| Choix du texte par le LLM (même appel que la lecture), corrigé par les mots de la question | `nlp/topics.py` |
| Reformulation, seulement dans les langues autorisées pour le modèle utilisé | `nlp/responder.py` |
| Vérification de la reformulation | `guardrails/reply_validation.py` |
| Aucun texte ne répond : passages du PSC, sans les médicaments ni les gestes non ouverts | `retrieval/side_topics.py` |

Une reformulation est refusée si elle contient un nombre, une partie du corps, un geste, un objet ou une direction
absents de la source, si elle inverse un « jamais », dit quand arrêter, nomme un médicament ou une maladie, promet
quelque chose, ou donne une consigne d'adulte sans le dire quand l'âge est inconnu. Les lignes validées sont alors
affichées mot pour mot. Un geste est toujours affiché en entier.

À l'écran, l'étape en cours est rappelée sous la réponse : « C'est fait » porte sur elle, pas sur le geste expliqué. Une
reformulation est signalée comme écrite par l'IA. Poser une question ne fait pas reformuler celle de l'étape.

Sans réponse dans les textes : « Je n'ai pas de réponse sûre », avec le 141 et le 15.

`GROQ_REPLY_LANGUAGES` et `OLLAMA_REPLY_LANGUAGES` sont l'interrupteur : une liste vide n'autorise que les textes
validés. Avant d'ajouter une langue, lancer `scripts/evaluate_replies.py --reword <langue>` et relire les réponses.

Les contrôles couvrent aussi l'ordre des gestes, la position, les limites (« au moins », « au plus »), la manière, les exceptions et
les moitiés de geste (`guardrails/reply_meaning.py`). Limite connue : ils reconnaissent des mots, pas le sens. Sur des erreurs jamais
vues, ils en ont arrêté 16 sur 22 ([mesure](../evaluation/protocol.md)).

## Parler à la bonne personne, avec ses mots

* **Qui est blessé** : le fait `victim` (`self` ou `other`) vient des mots de l'utilisateur ou du bouton « C'est moi »,
  jamais du LLM (`nlp/victim.py`). Un utilisateur blessé qui écrit est conscient : la question n'est pas posée.
* **Textes pour l'utilisateur blessé** : `domain/protocols/texts/*.self.yaml`, `SELF_QUESTIONS`. Les règles et la source sont
  les mêmes. Le protocole d'arrêt cardiaque n'en a pas.
* **Premiers mots** (`lead`) : le LLM réagit au message (`nlp/talk.py`). `guardrails/talk_validation.py` retire chaque phrase qui
  promet, juge, donne une consigne absente de l'étape, décrit l'état de la personne ou cite un nombre. S'il ne reste rien, ou avec un
  modèle lent avant une consigne urgente, une phrase de `guardrails/conversation_texts.py` ou le message prédéfini est affiché.
* **« J'ai la tête qui tourne »** d'un utilisateur blessé : jamais de réconfort, toujours « rappelez le 141 ou le 15 » (`feels_faint`).
* **Une étape déjà affichée** n'est pas répétée (`step.show`), sauf si l'utilisateur demande quoi faire.
* **Boutons de changement** : ils dépendent de l'étape et de la personne blessée (`available_events`). Pendant une question, ils sont
  repliés sous « La situation change ? ».

## Mémoire de la conversation

L'état garde les observations, les réponses, les faits (`facts`) et si l'utilisateur est stressé (`distressed`). Les
échanges des deux côtés et les gestes faits viennent du journal. Chaque fait porte un statut :

| Statut | Origine | Peut éviter une question ? |
|---|---|---|
| `confirmed` | bouton | oui |
| `reported` | écrit par l'utilisateur, lu par mots-clés | oui |
| `reported` | cité par le LLM seul | non |
| `assumed` | déduit (« mon fils » est sans doute un enfant) | non |

Un fait absent est inconnu. Les faits sont dans la réponse de l'API (`facts`).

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
* un garrot demande deux informations écrites par l'utilisateur : le sang coule encore, et la plaie est sur un membre ;
* une question (« et maintenant ? », « je fais quoi ? ») ou un simple « ok » ne valide jamais une étape : le bilan
  dirait aux secours qu'un geste a été fait ;
* en cas d'étouffement, la question est « est-elle éveillée ? » et non « répond-elle ? » : une personne éveillée qui
  s'étouffe ne peut pas parler.

Si la réponse n'est pas comprise, la question est reposée avec des mots plus simples et les mêmes boutons.
Un appel à l'aide vague (« j'ai besoin d'aide pour ma mère ») mène à une question, jamais à un arrêt.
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

Pendant un protocole, un échec du LLM garde l'étape à l'écran et les boutons continuent de fonctionner. Un signe vital
grave écrit en mots simples est quand même suivi.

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
4. Si une question peut porter sur le texte d'une autre étape, l'ajouter à `explains` dans le YAML.
5. Lancer `python scripts/build_review_pack.py` pour mettre à jour le dossier de relecture.
6. Lancer `pytest`. Un lien cassé ou une réponse oubliée empêche aussi l'API de démarrer.
