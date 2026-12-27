# Voix et géolocalisation (Sprint 4)

Trois fonctions, choisies pour quelqu'un qui aide une victime : **dicter** le message,
**écouter** la réponse les mains occupées, et **donner sa position** aux secours.
**Rien n'est validé médicalement.**

| Fonction | Où | En bref |
|---|---|---|
| Dicter le message | `api/app/speech/`, `POST /api/transcribe`, `frontend/src/dictation.ts` | Whisper sur la machine ; le texte est à vérifier avant l'envoi |
| Écouter la réponse | `frontend/src/reader.ts` | voix installées sur l'appareil ; bouton, ou lecture automatique |
| Donner sa position | `frontend/src/location.ts`, `components/LocationDialog.tsx` | coordonnées à lire au 141 ou au 15 |

## Installer la reconnaissance vocale

Une seule fois, à la racine du projet (Python suffit, sans paquet à installer) :

```
python scripts/setup_speech.py
docker compose up -d --build api
```

Le script télécharge environ 560 Mo depuis GitHub, reprend un téléchargement interrompu,
vérifie l'empreinte SHA-256 et installe 1 Go dans `models/speech` (ignoré par Git).
Sans ce modèle, le bouton du micro affiche un message et tout le reste fonctionne.

## Ce qui sort de l'ordinateur

| Donnée | Où elle va |
|---|---|
| Enregistrement du micro | du navigateur à l'API du projet. Ni enregistré, ni écrit dans les journaux, ni envoyé en ligne. |
| Texte dicté | nulle part avant « Envoyer ». Ensuite, comme un message tapé : Ollama en local, **ou Groq en ligne** si `LLM_PROVIDER=groq`. |
| Texte lu à voix haute | nulle part : seules les voix locales sont utilisées, jamais les voix en ligne du navigateur. |
| Position | ni l'API, ni le LLM, ni l'historique ne la reçoivent. **Pour la trouver, le navigateur peut interroger le service de localisation de son éditeur** (par exemple avec les réseaux Wi-Fi proches). |
| « Voir sur la carte » | la position est transmise à OpenStreetMap, seulement au clic. |

La reconnaissance vocale intégrée aux navigateurs (Web Speech API) a été écartée : selon le
navigateur, l'audio [peut être envoyé à un serveur](https://developer.mozilla.org/en-US/docs/Web/API/Web_Speech_API/Using_the_Web_Speech_API).

## Dictée

```mermaid
graph LR
    micro([micro]) --> wav[WAV 16 kHz mono] -->|POST /api/transcribe| vad[détection de la voix]
    vad --> whisper[Whisper] --> champ[champ de saisie] -->|vérifié par l'utilisateur| guide[POST /api/guide]
```

* Le navigateur convertit l'enregistrement en WAV : l'API n'a aucun format à convertir.
* La détection de la voix (Silero) écarte les silences. Sans elle, Whisper a écrit
  « Thank you. » pour un simple bruit de fond pendant nos essais.
* Avec « Détection auto », la langue est choisie entre le français, l'anglais et l'arabe.
* 55 secondes au plus par enregistrement (60 dans l'API, `MAX_AUDIO_SECONDS`).
* Le texte n'est **jamais envoyé automatiquement** : une négation perdue peut changer la situation.

### Résultats mesurés et limites

Essais du 2026-12-27 avec des voix **de synthèse**, sur 4 cœurs sans carte graphique :

| Essai | Résultat |
|---|---|
| Français, 2 phrases courtes | exactes |
| Anglais, 2 phrases courtes | exactes, à une virgule près |
| Français, récit de 33 s | 3,6 % de mots faux |
| Arabe, 2 phrases courtes | **plusieurs mots faux**, dont « لا يتنفس » (ne respire pas) |
| Durée | environ 1 s pour une phrase, 8 s pour 33 s de récit |

* **Darija : non mesurée.** Whisper n'a pas la darija, elle est transcrite comme de l'arabe.
  Il faut l'essayer avec de vraies voix avant d'en parler comme d'une langue prise en charge.
  Des versions de Whisper entraînées sur la darija existent, par exemple
  [whisper-large-v3-turbo-darija](https://huggingface.co/anaszil/whisper-large-v3-turbo-darija) ;
  elles sont à convertir et à comparer.
* Une voix de synthèse ne remplace pas de vraies personnes, avec du bruit et du stress.
* Le modèle occupe environ 1,6 Go de mémoire, en plus d'Ollama. S'il en manque, augmenter la
  mémoire de Docker Desktop.

## Lecture à voix haute

* Sont lus : le message, le titre de l'étape, les consignes mot pour mot et la question.
* Les consignes restent en français, donc lues par une voix française même si l'interface est
  dans une autre langue.
* La darija est lue par une voix arabe, marocaine si elle existe.
* Sans voix installée pour une langue, l'interface l'indique et lit le reste.
* La lecture s'arrête quand on enregistre, quand on répond ou quand on quitte la conversation.

## Position

* Le navigateur demande l'autorisation au clic sur « Ma position », jamais avant.
* Une seule mesure, puis « Actualiser » : les chiffres ne changent pas pendant qu'on les lit.
* Au-delà de 200 m d'incertitude (choix de l'équipe), l'interface demande aussi une adresse ou un
  repère. Un ordinateur sans GPS est souvent dans ce cas.
* Le micro et la position exigent `https` ou `localhost` : c'est une règle des navigateurs.
  Depuis un téléphone sur `http://192.168…`, ils sont donc refusés.

## Essayer l'API seule

```
curl -X POST "http://localhost:8000/api/transcribe?language=fr" --data-binary @phrase.wav
```

`phrase.wav` : PCM 16 bits, mono, 16 kHz. Réponse : `{"text": "Il saigne…", "language": "fr"}`.

| Statut | Code | Cause |
|---|---|---|
| 413 | `audio_too_long` | plus de `MAX_AUDIO_SECONDS` |
| 422 | `invalid_audio` | autre format que celui attendu |
| 503 | `speech_unavailable` | modèle non installé |
