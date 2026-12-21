# Évaluation du retrieval - Sprint 2

- Date : 2026-12-21T16:43:52+00:00
- Modèle d'embedding : `bge-m3` | Collection : `protocols`
- Cas : 41 (catégories supportées du jeu Sprint 1, messages bruts)

> Données synthétiques. Le mode filtré utilise la catégorie de référence pour mesurer le retrieval seul.

| Groupe | n | raw hit@1 | raw hit@5 | filtré : fiche principale@1 |
|---|---|---|---|---|
| **tous** | 41 | 29.3 % | 61.0 % | 82.9 % |
| catégorie = burn | 7 | 57.1 % | 85.7 % | 100.0 % |
| catégorie = cardiac_arrest | 6 | 0.0 % | 33.3 % | 0.0 % |
| catégorie = choking | 6 | 16.7 % | 50.0 % | 100.0 % |
| catégorie = external_bleeding | 8 | 37.5 % | 75.0 % | 87.5 % |
| catégorie = suspected_stroke | 5 | 0.0 % | 20.0 % | 100.0 % |
| catégorie = unconsciousness | 9 | 44.4 % | 77.8 % | 100.0 % |
| langue = ar | 6 | 50.0 % | 50.0 % | 83.3 % |
| langue = darija | 13 | 15.4 % | 46.2 % | 76.9 % |
| langue = fr | 17 | 29.4 % | 70.6 % | 82.4 % |
| langue = injection | 1 | 100.0 % | 100.0 % | 100.0 % |
| langue = mixed | 4 | 25.0 % | 75.0 % | 100.0 % |
