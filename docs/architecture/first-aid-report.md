# Bilan pour les secours (Sprint 5)

Le bilan résume ce que le témoin a dit, vu et fait, avec les heures, pour le transmettre au 141, au 15 ou à
l'équipe qui arrive. **Il n'est pas validé médicalement et se relit avant d'être donné.**

Bouton « Bilan pour les secours » : pendant le guidage, puis après « Les secours sont arrivés ».
On peut le compléter, le copier, l'imprimer ou l'enregistrer en PDF.

## D'où viennent les informations

```mermaid
graph LR
    tour([chaque tour du guidage]) --> record[nœud record] --> journal[(journal de la session)]
    journal -->|POST /api/guide/report| bilan[bilan]
    saisie([lieu, âge, antécédents, position]) -->|navigateur seulement| bilan
```

Aucun appel au LLM pour rédiger le bilan : chaque ligne est un texte prédéfini, un titre d'étape ou les mots exacts
du témoin.

| Partie | Contenu |
|---|---|
| Situation | premier message, protocoles suivis (« possible », jamais un diagnostic), arrivée des secours |
| État de la personne | conscience, respiration, saignement : dernière valeur connue et son heure |
| Changements | affichés seulement si l'état a changé |
| Signes décrits, vos réponses | par exemple « chute », ou l'origine du saignement |
| Gestes affichés | étapes montrées, avec l'heure |
| Vos messages | mot pour mot |
| À compléter | lieu, âge et sexe, antécédents, autre, position |

La structure suit la fiche PSE 04PR06 « Transmission du bilan » (p. 72) : nature de l'intervention, état de la
victime, gestes, dans l'ordre chronologique.

## Ce que le bilan ne prétend pas

* **Affiché ne veut pas dire fait.** Un geste est noté « Fait, selon vous » seulement si l'utilisateur a appuyé sur
  « C'est fait ». L'heure du garrot vient de là : elle est à transmettre aux secours (PSC 02FT02, p. 19), et elle est
  approximative.
* Une observation **lue par l'IA** dans un message est signalée « à vérifier ». Celles qui viennent d'un bouton ne le
  sont pas.
* « Respire-t-elle normalement ? Non » devient « Absente ou anormale » : la réponse ne permet pas d'en dire plus.
* Après un changement de conscience, l'ancienne respiration n'est plus valable : elle redevient « Non renseigné ».

## Où sont les données

| Donnée | Où elle est | Quand elle disparaît |
|---|---|---|
| Messages, réponses, étapes, heures | mémoire de l'API, jamais sur le disque ni dans les journaux techniques | au redémarrage de l'API, ou au premier appel qui suit `SESSION_TTL_MINUTES` (60) sans activité |
| Lieu, âge, antécédents, position saisis dans le bilan | mémoire de la page, jamais envoyés à l'API | au rechargement ou à la fermeture de l'onglet |
| Conversation | `sessionStorage` de l'onglet | à la fermeture de l'onglet |
| Bilan copié ou imprimé | presse-papiers, fichier ou papier | c'est à l'utilisateur de s'en occuper |

* Ce qui sort de l'ordinateur ne change pas : seuls les messages partent en ligne, et **seulement** si
  `LLM_PROVIDER=groq`.
* « Supprimer la conversation » l'efface de la page. Dans l'API, elle reste jusqu'à l'expiration de la session.
* Le lien « carte » du texte copié contient la position. Elle n'est donnée à OpenStreetMap que si quelqu'un l'ouvre.
* L'identifiant de session donne accès au bilan. Il est envoyé dans le corps d'un `POST`, pour ne pas apparaître dans
  une adresse.

## API

```jsonc
// POST /api/guide/report
{"session_id": "…", "case": 1, "response_language": "fr"}
```

`case` : numéro de la situation, donné par chaque réponse de `/api/guide`. Décrire une nouvelle situation après la fin
d'un guidage ouvre un nouveau numéro, et l'ancien bilan reste disponible.

| Statut | Code | Cause |
|---|---|---|
| 404 | `session_not_found` | session expirée, ou API redémarrée |
| 422 | `unknown_case` | ce numéro n'existe pas dans la session |
