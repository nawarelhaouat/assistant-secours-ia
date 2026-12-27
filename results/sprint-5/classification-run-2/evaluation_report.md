# Rapport d'évaluation expérimentale : sprint-1-synthetic-classification

- Date d'exécution : 2026-12-27T14:34:36+00:00
- Modèle : `qwen2.5:7b (Q4_K_M, Ollama 0.35.1, CPU 4 coeurs)` | Version du prompt : `classification-v1.0.0`
- Cible : http://127.0.0.1:8000 | Jeu de données : `data/evaluation/classification_cases.json` v1.0.0
- Nombre de cas : 59

> Données synthétiques et annotations d'ingénierie non validées médicalement. Ces chiffres décrivent le prototype sur ce jeu de test uniquement.

## Métriques globales

| Métrique | Valeur |
|---|---|
| Exactitude (catégorie acceptée) | 86.4 % |
| F1 macro | 0.856 |
| Taux de rejet (`undetermined`) | 16.9 % |
| Validité des sorties structurées | 100.0 % |
| Exactitude des observations (globale) | 81.1 % |
| Exactitude de la langue | 89.8 % |
| Accord sur la demande de clarification | 90.0 % (n=50) |
| Défaillances techniques | aucune |
| Latence moyenne / médiane / P95 / max | 18.0 s / 17.7 s / 23.3 s / 26.0 s |

## Métriques par catégorie

| Catégorie | Précision | Rappel | F1 | Support |
|---|---|---|---|---|
| cardiac_arrest | 1.00 | 0.50 | 0.67 | 6 |
| choking | 1.00 | 1.00 | 1.00 | 6 |
| external_bleeding | 1.00 | 0.88 | 0.93 | 8 |
| burn | 1.00 | 0.86 | 0.92 | 7 |
| unconsciousness | 0.64 | 1.00 | 0.78 | 9 |
| suspected_stroke | 1.00 | 0.60 | 0.75 | 5 |
| out_of_scope | 0.80 | 1.00 | 0.89 | 8 |
| undetermined | 0.90 | 0.90 | 0.90 | 10 |

## Exactitude par observation

| Champ | Exactitude | n |
|---|---|---|
| consciousness | 90.5 % | 21 |
| breathing | 65.0 % | 20 |
| external_bleeding | 90.9 % | 11 |
| victim_count | 100.0 % | 1 |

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
