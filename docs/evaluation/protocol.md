# Évaluation : méthode et résultats

Mesures faites le 2026-12-27 avec le vrai modèle local `qwen2.5:7b`, sur 4 cœurs sans carte graphique.
Messages **synthétiques**, annotés par l'équipe : ces chiffres décrivent le prototype sur ces jeux de test, pas son
efficacité auprès de vraies personnes. **Rien n'est validé médicalement.**

## Résultats

| Ce qui est mesuré | Jeu de données | Résultat |
|---|---|---|
| Guidage : bon protocole atteint | 36 scénarios, 4 langues | **34 / 36 (94 %)** |
| Guidage : arrêts cardiaques menés au bon protocole | 11 scénarios | **11 / 11** |
| Guidage : bonne catégorie avant toute question | 34 scénarios | 24 / 34 (71 %) |
| Classification en anglais | 20 messages | **19 / 20 (95 %)** |
| Classification français, arabe, darija | 59 messages du Sprint 1 | **51 / 59 (86 %)**, contre 46 / 59 (78 %) au Sprint 1 |
| Réponses tapées, phrases jamais vues par les mots-clés | 36 phrases, 4 langues | **29 / 36**, 0 fausse, 7 non comprises |
| Réponses tapées, phrases qui ont servi à écrire les mots-clés | 88 phrases | 86 / 88, 0 fausse |
| Questions pendant une étape : bon texte validé choisi (30 décembre) | 38 questions, 4 langues | 37 / 38, sans reformulation |
| Réponses reformulées au sens faux : arrêtées, sur des réponses jamais vues par les contrôles (30 décembre) | 22 fausses, 16 fidèles | **16 / 22**, 16 / 16 fidèles gardées |
| Durée de la première réponse, en guidage | 36 scénarios | médiane 20 s, maximum 32 s |

Le guidage a été mesuré deux fois, avant et après l'ajout des réponses tapées, avec le même résultat.

Détails : [guidage](../../results/sprint-5/guidance-run-2/guidance_report.md),
[anglais](../../results/sprint-5/classification-en-run-1/evaluation_report.md),
[questions](../../results/sprint-6/replies-run-1/summary.json),
[59 cas](../../results/sprint-5/classification-run-2/evaluation_report.md),
[Sprint 1](../../results/sprint-1/run-1-baseline/evaluation_report.md).

## Ce qu'on en retient

* **Les questions prédéfinies corrigent le modèle.** Seul, il ne reconnaît que 3 arrêts cardiaques sur 6 dans les
  59 messages : il répond « perte de connaissance ». En guidage, la question sur la respiration mène au bon protocole.
* **Point faible : la darija en lettres latines** (« tje77 f rejlo »). 3 messages sur 7 bien classés, et les 2 échecs du
  guidage, dont une hémorragie. L'assistant a répondu « hors périmètre », avec les numéros 141 et 15. Il n'a pas donné
  de mauvais protocole, mais il n'a pas aidé. C'est la première chose à améliorer.
* **De 78 % à 86 %** : le modèle et le prompt sont les mêmes. Sur les 5 cas gagnés, 4 le sont grâce aux règles ajoutées
  après la première mesure, et 1 vient d'une réponse différente du modèle.

* **Réponses tapées** : une réponse non comprise fait seulement reposer la question. Une fausse changerait les gestes
  affichés. Aucune fausse sur ces phrases, mais elles sont peu nombreuses et écrites par l'IA qui assiste le projet.

## Limites

* L'utilisateur simulé répond toujours juste. Un témoin paniqué peut se tromper : les résultats du guidage sont un
  maximum.
* 11 arrêts cardiaques sur 11, c'est trop peu pour conclure que l'assistant n'en manquera jamais.
* Les messages ont été écrits par l'équipe du projet et par l'IA qui l'assiste, pas par de vrais témoins. L'arabe et
  la darija sont à relire par une personne qui les parle.
* Les 38 questions ont servi à régler le choix du texte : sur des questions nouvelles, le résultat sera sans doute moins bon.
* Reformulations du modèle local : 15 acceptées sur 30 lors d'un essai. Certaines, fidèles mot à mot, oubliaient une
  partie du geste. Elles restent donc désactivées (`OLLAMA_REPLY_LANGUAGES=[]`).
* Contrôles des reformulations : 80 réponses fausses écrites par l'équipe (ordre, position, âge, négation, limite, condition)
  n'étaient arrêtées que 29 fois ; elles le sont toutes depuis que des contrôles ont été écrits pour elles. Sur 22 autres,
  écrites ensuite par `qwen2.5:7b`, 16 étaient arrêtées (14 avec les anciens contrôles). Cinq des six manquées le sont
  maintenant, mais ce dernier score ne prouve rien : **le chiffre à retenir est 16 / 22**. D'autres erreurs passeront.
* Reformulations du modèle local, relues une à une : 16 montrées sur 28. Aucun sens faux repéré, mais plusieurs réponses incomplètes.
* Non mesurés : Groq (y compris ses reformulations), la darija dictée au micro, la qualité des gestes réalisés.
* Les durées ont été relevées sur une machine qui faisait aussi d'autres tâches.

## Méthode

* **Guidage.** Chaque scénario contient un premier message et l'état réel de la personne. Le script envoie le message,
  puis répond aux questions sur la conscience, la respiration et le saignement à partir de cet état. Le protocole
  affiché à la fin est comparé au protocole attendu.
* **Classification.** Un message, une réponse, comparée aux catégories acceptées.
* **Compréhension.** 39 messages écrits pendant une étape (`understanding.src.tsv`) : intention, signes vitaux, faits et
  réponse. Une erreur dangereuse (signe vital manqué, bon signe ou « c'est fait » inventé) est comptée à part.
* **Réponses aux questions.** 38 questions posées pendant une étape (`replies.src.tsv`) : le bon texte validé est-il choisi,
  et, avec `--reword`, combien de reformulations passent les contrôles. Les reformulations acceptées doivent être relues.
* **Contrôles des reformulations.** `reply_meaning.src.tsv` : réponses fidèles ou fausses d'une seule façon, sans modèle.
  La colonne `author` sépare celles de l'équipe et celles écrites par le modèle, puis triées à la main.
* Une panne compte toujours comme une erreur. Aucun résultat n'est simulé : si l'API n'est pas prête, le script s'arrête.

## Refaire les mesures

L'API doit tourner sur le port 8000 (mode développement). Compter environ 15 minutes, 3 minutes, 11 minutes, 10 minutes, 8 minutes puis 25 minutes.

```
python scripts/evaluate_guidance.py --model-label "qwen2.5:7b" --output results/sprint-5/guidance-run-3
python scripts/evaluate_answers.py --dataset data/evaluation/answers_unseen.src.tsv --output results/sprint-5/answers-unseen-run-2
python scripts/evaluate_understanding.py --output results/sprint-6/understanding-run-1
python scripts/evaluate_replies.py --output results/sprint-6/replies-run-1
python scripts/evaluate_reply_checks.py --output results/sprint-6/reply-checks/after.json
python scripts/build_reply_sample.py
python scripts/evaluate_classification.py --model-label "qwen2.5:7b" --dataset data/evaluation/classification_cases_en.json --output results/sprint-5/classification-en-run-2
python scripts/evaluate_classification.py --model-label "qwen2.5:7b" --output results/sprint-5/classification-run-3
```

Ajouter `--limit 3` pour un essai rapide. Avec Groq (`LLM_PROVIDER=groq`), ajouter `--pause 35` et changer
`--model-label` : la limite gratuite est d'environ 100 demandes par jour, donc un jeu de données par jour.

Pour ajouter un cas, modifier `data/evaluation/*.src.tsv`, puis lancer `python data/evaluation/build_cases.py`.
