# Rapport d'évaluation expérimentale : sprint-5-synthetic-classification-en

- Date d'exécution : 2026-12-27T14:16:51+00:00
- Modèle : `qwen2.5:7b (Q4_K_M, Ollama 0.35.1, CPU 4 coeurs)` | Version du prompt : `classification-v1.0.0`
- Cible : http://127.0.0.1:8000 | Jeu de données : `data/evaluation/classification_cases_en.json` v1.0.0
- Nombre de cas : 20

> Données synthétiques et annotations d'ingénierie non validées médicalement. Ces chiffres décrivent le prototype sur ce jeu de test uniquement.

## Métriques globales

| Métrique | Valeur |
|---|---|
| Exactitude (catégorie acceptée) | 95.0 % |
| F1 macro | 0.964 |
| Taux de rejet (`undetermined`) | 20.0 % |
| Validité des sorties structurées | 100.0 % |
| Exactitude des observations (globale) | 95.2 % |
| Exactitude de la langue | 100.0 % |
| Accord sur la demande de clarification | 94.1 % (n=17) |
| Défaillances techniques | aucune |
| Latence moyenne / médiane / P95 / max | 17.6 s / 17.3 s / 21.8 s / 24.1 s |

## Métriques par catégorie

| Catégorie | Précision | Rappel | F1 | Support |
|---|---|---|---|---|
| cardiac_arrest | 1.00 | 1.00 | 1.00 | 3 |
| choking | 1.00 | 1.00 | 1.00 | 2 |
| external_bleeding | 1.00 | 1.00 | 1.00 | 2 |
| burn | 1.00 | 1.00 | 1.00 | 2 |
| unconsciousness | 1.00 | 0.75 | 0.86 | 4 |
| suspected_stroke | 1.00 | 1.00 | 1.00 | 2 |
| out_of_scope | 1.00 | 1.00 | 1.00 | 2 |
| undetermined | 0.75 | 1.00 | 0.86 | 3 |

## Exactitude par observation

| Champ | Exactitude | n |
|---|---|---|
| consciousness | 90.0 % | 10 |
| breathing | 100.0 % | 8 |
| external_bleeding | 100.0 % | 3 |

## Matrice de confusion

![Matrice de confusion](confusion_matrix.png)

## Conventions de calcul

- Une prédiction est correcte si la catégorie retournée figure dans `accepted_types`.
- Pour la matrice et les métriques par classe, l'étiquette de référence est la prédiction si elle est acceptée, sinon la première catégorie acceptée.
- Les défaillances techniques forment une colonne `technical_failure` et comptent comme erreurs.
- Le taux de rejet est calculé sur les cas ayant reçu une réponse non technique.
- La validité structurée exclut du dénominateur les délais dépassés et l'indisponibilité.
- Les latences sont mesurées côté client (requête HTTP complète).

Le détail cas par cas figure dans `predictions.csv`.
