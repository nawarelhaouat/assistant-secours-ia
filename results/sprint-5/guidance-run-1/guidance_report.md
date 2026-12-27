# Évaluation du guidage étape par étape

- Date d'exécution : 2026-12-27T14:11:00+00:00
- Modèle : `qwen2.5:7b (Q4_K_M, Ollama 0.35.1, CPU 4 coeurs)`
- Jeu de données : `data/evaluation/guidance_cases.json` v1.0.0, 36 scénarios

> Scénarios synthétiques, annotés par l'équipe et non validés médicalement. L'utilisateur simulé répond toujours juste aux questions : de vraies personnes obtiendraient au mieux ces résultats.

## Résultats

| Mesure | Valeur |
|---|---|
| Bon protocole atteint | 34 / 36 (94 %) |
| Bonne catégorie dès la première réponse, avant toute question | 24 / 34 (71 %) |
| Arrêts cardiaques menés au bon protocole | 11 / 11 (100 %) |
| Défaillances techniques | 0 |
| Questions posées par scénario, en moyenne | 0.9 |
| Première réponse : durée médiane / maximale | 20.3 s / 31.8 s |

## Par langue du message

| Langue | Bon protocole |
|---|---|
| fr | 11 / 11 (100 %) |
| en | 8 / 8 (100 %) |
| ar | 7 / 7 (100 %) |
| darija | 8 / 10 (80 %) |

## Par protocole attendu

| Attendu | Atteint |
|---|---|
| burn | 5 / 5 (100 %) |
| cardiac_arrest | 11 / 11 (100 %) |
| choking | 4 / 4 (100 %) |
| external_bleeding | 4 / 5 (80 %) |
| stopped | 2 / 2 (100 %) |
| suspected_stroke | 4 / 4 (100 %) |
| unconsciousness | 4 / 5 (80 %) |

## Erreurs

| Scénario | Attendu | Atteint |
|---|---|---|
| dl_bleed_01 | external_bleeding | stopped |
| dl_unc_01 | unconsciousness | stopped |

Le détail de chaque scénario est dans `guidance_predictions.csv`.
