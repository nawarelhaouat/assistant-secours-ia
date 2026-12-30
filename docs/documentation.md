# 7AI: project documentation

Abdessettar Fatima-Ezzahra and EL Haouat Nawar, ENSA · 27 December 2026

## Contents

- [1. Overview](#1-overview)
- [2. Features and user journey](#2-features-and-user-journey)
- [3. Architecture](#3-architecture)
- [4. How it works](#4-how-it-works)
- [5. Safety and privacy](#5-safety-and-privacy)
- [6. Installation and deployment](#6-installation-and-deployment)
- [7. API reference](#7-api-reference)
- [8. Tests and evaluation](#8-tests-and-evaluation)
- [9. Limitations and next steps](#9-limitations-and-next-steps)

## 1. Overview

7AI is a chatbot for people in Morocco who witness a medical emergency. The witness describes the scene in French, Arabic, Darija or English, and the assistant guides them one step at a time until help arrives. Its name joins « 7ay » (حي, "alive" in Arabic) and "AI" (artificial intelligence).

Its central design rule is that **the language model never decides what to do**. Rules written in code choose each step, and the text of a step was written in advance from published first aid references. When the witness asks a question, the model may explain these texts in simpler words, but it may not add anything to them. Code checks each of these replies against its source, and shows the original text when a check fails.

This is an academic prototype. No qualified person has reviewed its medical content, it is not deployed online, and it must only be used with simulated situations. In a real emergency in Morocco, call 141 (SAMU) or 15 (Civil Protection).

### Scope

The assistant covers six situations: cardiac arrest, choking, external bleeding, burns, unconsciousness and suspected stroke. For anything else it stops and directs the user to 141 and 15.

### Project details

| Item | Value |
| --- | --- |
| Team | Abdessettar Fatima-Ezzahra and EL Haouat Nawar, computer and software engineers |
| School | ENSA |
| Source code | [github.com/nawarelhaouat/assistant-secours-ia](https://github.com/nawarelhaouat/assistant-secours-ia) |
| Version described | 0.1.0, `main` branch, commit `7bcc740` |

### How the project was built

| Sprint | What it added |
| --- | --- |
| 1 | API, local language model, classification of messages, first evaluation |
| 2 | Search in the reference documents (RAG), then the chatbot interface in four languages |
| 3 | Step-by-step guidance with LangGraph, session state, safe fallback |
| 4 | Dictation, reading aloud, location |
| 5 | Report for the emergency services, wider evaluation, medical review file, deployment files |

## 2. Features and user journey

A witness types or dictates what they see, then follows one instruction at a time. They answer with buttons or in their own words.

### A typical session

1. The witness writes “My friend is bleeding a lot, he is talking to me”.
2. The assistant asks them to call 141 or 15, and asks where the bleeding comes from.
3. “His arm” leads to the instruction to press on the wound, then to the question “Does the bleeding stop when you press?”.
4. If it does not stop, the assistant explains how to put on a tourniquet and asks the witness to note the time.
5. At any step the witness can report a change, for example “The person no longer responds”, and the guidance switches to the right protocol.
6. When help arrives, the witness opens the report and reads it, copies it or prints it for the team.

![A guidance step with its question and answer buttons](images/guidance.jpg)

### What the application offers

| Feature | What it does |
| --- | --- |
| Step-by-step guidance | Shows one step, its question and its answer buttons. A typed answer works like a button. |
| Answers to questions | “Where do I put my hands?” gets the matching part of the references. If they don't cover the question, the assistant says so and refers to 141 or 15. |
| No repeated questions | Information already written is not asked for again. |
| Sources | Each step has a closed “Source” section with the exact French text it was written from, the document and the page. |
| Dictation | Turns speech into text on the project’s own machine. The text is never sent before the user checks it. |
| Reading aloud | Reads the answers with the voices installed on the device. |
| My location | Shows the coordinates to read out to 141 or 15, with a map link. |
| Report for the emergency services | Lists what was said, observed and done, with the times. |
| History | Keeps past conversations until the browser tab is closed. |
| Languages | The whole interface in French, English, Arabic and Darija, with right-to-left layout for the last two. |
| Appearance | Light and dark themes, from phone to desktop screens. |

## 3. Architecture

The application has a browser interface, one API, and two supporting services that run on the same machine. The browser never reaches the models or the database directly.

```mermaid
flowchart TB
    browser["<b>Browser: React chatbot</b><br/>Conversation, history, report, reading aloud<br/>The location and the details typed in the report stay here"]
    subgraph api["API: FastAPI, Python 3.12"]
        guidance["<b>Guidance workflow: LangGraph</b><br/>Rules in code choose the next step<br/>Session state and journal stay in memory"]
        nlp["<b>Language analysis</b><br/>Classifies the message, extracts observations,<br/>checks every quote"]
        rag["<b>Document search (RAG)</b><br/>Finds the full sheet of the category"]
        speech["<b>Speech recognition</b><br/>Whisper and Silero, run inside the API"]
        guidance --> nlp & rag
    end
    ollama["<b>Ollama: local models</b><br/>qwen2.5:7b understands the messages<br/>bge-m3 turns text into vectors"]
    qdrant["<b>Qdrant: vector database</b><br/>288 passages from four reference documents"]
    browser <-->|"HTTP: JSON, or a WAV recording"| api
    nlp -->|message| ollama
    rag -->|embedding| ollama
    rag -->|search inside the category| qdrant
```

Groq, an online model provider, can replace the local model for understanding messages and explaining the texts. It is off by default because messages then leave the machine. When Groq reaches its limit or cannot be reached, the local model answers instead, until Groq is available again.

### Technologies

| Part | Technology | Version |
| --- | --- | --- |
| Interface | React, TypeScript, Vite | 19.3.1, 7.1.2, 8.4.5 |
| API | FastAPI, Pydantic, Uvicorn | 0.168.0, 2.14.4, 0.57.0 |
| Workflow | LangGraph | 1.3.6 |
| Language model | Qwen2.5 7B through Ollama | `qwen2.5:7b`, Ollama 0.35.1 |
| Embeddings | BGE-M3 through Ollama | `bge-m3`, 1,024 dimensions |
| Vector database | Qdrant | 1.19.1 |
| Speech recognition | Whisper large-v3-turbo and Silero, through sherpa-onnx | 2.0.4 |
| Web server (deployment) | Caddy | see `frontend/Dockerfile` |
| Packaging | Docker Compose | v2 |

### Source code layout

| Folder | Content |
| --- | --- |
| `api/app/routes/`, `schemas/` | HTTP endpoints, and the format of requests and responses |
| `api/app/nlp/` | Prompts, language detection, extraction, reading of typed answers |
| `api/app/domain/` | Emergency categories, rules, protocols and their texts |
| `api/app/orchestration/` | Guidance workflow, sessions, journal |
| `api/app/guardrails/` | Input and output checks, predefined messages |
| `api/app/inference/` | Clients for Ollama and Groq |
| `api/app/retrieval/` | Splitting of documents, embeddings, search |
| `api/app/speech/` | Speech recognition |
| `frontend/src/` | Chatbot interface |
| `data/` | Reference documents and evaluation datasets |
| `scripts/` | Installation, indexing, evaluation and review tools |
| `tests/`, `results/` | Automated tests, and measured results |

## 4. How it works

Each message goes through the same path: the model describes what the message says, the code checks that description, and rules decide what to show.

```mermaid
flowchart LR
    message["Typed message"] --> checks["Input checks<br/>cleaning, length, readable text"]
    checks --> model["Language model<br/>picks a category, quotes the message"]
    model --> quotes["Quote check<br/>no exact quote: value unknown"]
    quotes --> rules{{"Rules in code"}}
    rules -->|information missing| ask["Ask a question"]
    rules -->|situation understood| step["Show a protocol step"]
    rules -->|out of scope, or a failure| stop["Stop, refer to 141 or 15"]
```

A button press skips the model entirely, so the guidance stays usable if the model fails during a protocol.

### Understanding the message

The model fills a fixed form: one emergency category, plus consciousness, breathing, bleeding and reported signs. It must copy the exact words that support each value. A value without a matching quote becomes “unknown”.

The model runs at temperature 0. The prompts are versioned (`classification-v1.0.0`, `answers-v1.1.0`, `understanding-v1.1.0`, `reply-v1.0.0`), and the classification version is returned by the classification API.

### Step-by-step guidance

The guidance is a LangGraph workflow. One HTTP request is one run of the graph.

| Node | Role |
| --- | --- |
| `understand` | Classifies the description, before a protocol starts |
| `read` | Reads a message typed during a step: intentions, state of the person, facts and answer, in one model call |
| `answer` | Records the answer to the current question |
| `clarify` | Asks the next useful question, or chooses the protocol |
| `adapt` | Handles a change, such as a person who stops responding |
| `interpret` | Looks in the message for the answer to the question on screen, or picks the predefined reply to a question, a fear or a missing resource |
| `respond` | Answers a question from the validated texts, without changing the step |
| `navigate` | Moves to the next step and skips questions already answered |
| `retrieve` | Adds the full reference sheet |
| `fallback` | Stops the guidance and refers to 141 and 15 |
| `record` | Writes the turn in the journal used by the report |

A question, a fear or an insult never moves the guidance. The session remembers the age group, pregnancy, phone, helper, defibrillator and emergency call, each marked confirmed, reported or assumed, so that they are not asked again. Details: [guidance workflow](architecture/guidance-workflow.md).

### Answering a question

1. The step on screen decides which texts are open: its own, its gestures, and those of closely related steps. A tourniquet, for example, is never explained before the rules have chosen it.
2. The model that reads the message also points to the text that answers it. If that text mentions nothing the question names and another open text does, code takes the other one.
3. Where rewording is switched on, a second call writes at most a few short sentences from that text. With Groq, if no open text answers, the same is done from passages of the French citizen first aid reference (PSC), without the lines about medicines or about gestures the step has not opened.
4. Code refuses the reply if it contains a number, body part, gesture, object, position, limit or manner that its source does not, if it changes the order of the gestures, loses an exception (“unless they stick to the skin”) or half of a gesture, turns a “never” around, says when to stop, names a medicine or a disease, makes a promise, or gives an instruction for adults without saying so. The original lines are then shown instead.

| Setting | Default | Role |
| --- | --- | --- |
| `GROQ_REPLY_LANGUAGES` | `["fr","en","ar"]` | Languages in which the Groq model may reword |
| `OLLAMA_REPLY_LANGUAGES` | `[]` | The same for the local model: off, it shows the original lines |
| `GROQ_TALK_LANGUAGES` | `["fr","en","ar"]` | Languages in which the Groq model may write the first words of an answer |
| `OLLAMA_TALK_LANGUAGES` | `["fr","en"]` | The same for the local model. Elsewhere, sentences written by the team |
| `TALK_TIMEOUT_S` | `12` | After this delay the answer is shown without those first words |

Each answer starts with a sentence that reacts to what the user wrote. The model writes it, code checks it sentence by sentence, and it never carries medical advice: a promise, a judgement, an instruction that the step does not contain or a number is removed. When the hurt person is the user, the steps, questions and buttons speak to them directly.

In the chat, an answer is followed by the step still to be done, so that “Done” is never about the gesture that was just explained. A reworded answer is marked as written by AI, with its original text under “Source”.

These checks recognise word patterns, they do not understand. On wrong replies written by another model after the checks were finished, they stopped 16 of 22; five of the six others are now covered too. New mistakes will get through, so a person has to read a [sample of the answers](validation/echantillon-reponses.html) before rewording is trusted.

The main rules, with their source:

| Rule | Source |
| --- | --- |
| Order of priority: bleeding, choking, response, breathing, illness, burn | PSC decision charts, LOGI 00 |
| No response and abnormal breathing means cardiac arrest | PSC 02PR03 |
| Doubt about breathing is treated as cardiac arrest | ERC 2025, Basic Life Support, p. 9 |
| Resuscitation is not interrupted by a less urgent problem | PSC 02PR03, note 4 |
| Unknown or traumatic cause: leave the person on their back | PSC 02PR04 |
| Unknown burn severity is treated as severe | Team decision, no source |

### Protocols and their sources

The protocols are YAML files with steps, questions and the next step for each answer.

| Situation | Reference sheet | Steps |
| --- | --- | --- |
| External bleeding | PSC 02PR01, Hémorragies | 11 |
| Choking | PSC 02PR02, Obstruction des voies aériennes | 9 |
| Cardiac arrest | PSC 02PR03, Arrêt cardiaque | 4 |
| Unconsciousness | PSC 02PR04, Perte de connaissance | 5 |
| Suspected stroke | PSC 02PR05, Malaises | 4 |
| Burns | PSC 02PR07, Brûlures | 9 |

PSC is the French national reference *Premiers Secours Citoyen* (07-2026). The displayed wording, titles and questions were rewritten by the team in plain words, in four languages. The original French quotes stay next to each step, and a script checks that all 278 quotes exist in the source PDFs.

### Document search (RAG)

The search adds the full reference sheet under “Source”. It does not choose the steps.

1. Four documents are split into 288 passages of about 1,200 characters: PSC, its decision charts, and two 2025 guidelines of the European Resuscitation Council (ERC).
2. BGE-M3 turns each passage into a vector, stored in Qdrant.
3. The search only looks inside the category already identified.
4. The best passage selects a procedure sheet, and the whole sheet is returned, so no step is missing.

### Voice and location

The browser records up to 55 seconds and sends a WAV file to the API. Silero removes the silences and Whisper writes the text, which the user checks before sending.

Answers are read aloud only with voices installed on the device. The location is measured once, on request, and shown with its accuracy. Above 200 m of uncertainty, the interface also asks for an address or a landmark.

### Report for the emergency services

The report is built from the session journal without the language model. A step that was displayed is never presented as done: it is marked “Done” only if the witness confirmed it. In the copied or printed report, an asterisk marks observations read by the AI, to be checked.

![The report built from the same session](images/report.jpg)

## 5. Safety and privacy

When the assistant is unsure it asks, and when it cannot help it stops and refers to 141 and 15.

### Safety measures

- The model can only choose among fixed values. Any other output is rejected.
- The model alone never concludes that a person responds or breathes normally.
- A tourniquet is only proposed when the user has said that the bleeding continues and that the wound is on a limb.
- If the user’s answer is not understood, the question is asked again in simpler words.
- Instructions hidden in a message (“ignore the previous rules”) have no field to act on. They are also flagged.
- A missing answer or a broken link in a protocol file prevents the API from starting.

### Where the data go

| Data | Where they are | When they disappear |
| --- | --- | --- |
| Messages, answers, times | Memory of the API, never written to disk | API restart, or after 60 minutes without activity |
| Conversation shown on screen | Browser tab (`sessionStorage`) | When the tab is closed |
| Voice recording | Sent to the project’s API only, not stored | Once transcribed |
| Location, and details typed in the report | Browser page only | Page reload or closing |

Technical logs hold a short fingerprint and the length of a message, never its text.

Three actions involve a third party:

- With `LLM_PROVIDER=groq`, messages are sent to Groq.
- Opening the map link gives the position to OpenStreetMap.
- To find the position, the browser may query its publisher’s location service.

### Technical protection

In the standard configuration, Ollama and Qdrant sit on an internal Docker network without Internet access, and the API only listens on the local machine. The API and web containers have a read-only file system. The application has no user accounts and no rate limit, so it must not be exposed publicly as it is.

## 6. Installation and deployment

The backend runs with Docker Compose and the chatbot with Node.js. The first installation needs Internet access to download the models.

### Requirements

| Tool | Requirement |
| --- | --- |
| Docker Desktop | With Compose v2 |
| Python | 3.11 or 3.12, for the scripts and tests |
| Node.js | 20.19 or later, or 22.12 or later |
| Memory | 16 GB recommended, plus about 1.6 GB for dictation |
| Disk | About 10 GB for Ollama and the language model, plus 1.2 GB for `bge-m3` and 1 GB for dictation |

### First installation

Run these commands from the root of the project.

**1. Get the code and start the backend.**

```bash
git clone https://github.com/nawarelhaouat/assistant-secours-ia.git
cd assistant-secours-ia
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --build
```

**2. Download the two models.** If a download stops, run the command again and it resumes.

```bash
docker compose exec ollama ollama pull qwen2.5:7b
docker compose exec ollama ollama pull bge-m3
```

**3. Index the reference documents.**

```bash
python -m pip install "./api[rag]"
python scripts/build_chunks.py
python scripts/index_protocols.py --ollama-url http://localhost:11435
```

**4. Optional: install dictation.**

```bash
python scripts/setup_speech.py
```

**5. Start the chatbot**, then open <http://localhost:5173>.

```bash
cd frontend
npm install
npm run dev
```

To check the backend, open <http://127.0.0.1:8000/ready>: the status must be `ready`. The first answer is slower because the model has to load.

To stop, run `docker compose down`. Do not add `-v`, which deletes the models and the index.

### Main settings

The defaults work without a configuration file. To change them, copy `.env.example` to `.env`.

| Variable | Default | Role |
| --- | --- | --- |
| `LLM_PROVIDER` | `ollama` | `ollama` (local) or `groq` (online) |
| `OLLAMA_MODEL` | `qwen2.5:7b` | Local language model; `qwen2.5:3b` for 8 GB machines |
| `OLLAMA_INFERENCE_TIMEOUT_S` | `180` | Maximum wait for the model, in seconds |
| `GROQ_API_KEY` | empty | Required with Groq; keep it in `.env` only |
| `GROQ_FALLBACK` | `true` | The local model answers when Groq does not |
| `SESSION_TTL_MINUTES` | `60` | Life of an inactive session |
| `MAX_MESSAGE_LENGTH` | `1000` | Maximum length of a message, in characters |
| `MAX_AUDIO_SECONDS` | `60` | Maximum length of a recording |
| `API_PORT` | `8000` | Port of the API on the local machine |

### Deployment version

This version puts the chatbot and the API behind one address, served by Caddy. It needs the models and the index from the first installation.

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
```

The application is then at <http://localhost:8080>. With a domain name, Caddy obtains the HTTPS certificate. Browsers require HTTPS or `localhost` for the microphone and the location.

No host has been chosen. Before any opening to the public, the project needs a medical review, restricted access, and an answer from the CNDP, the Moroccan data protection authority, on the handling of health data.

### Common problems

| Symptom | Solution |
| --- | --- |
| “Technical error” after each message | Check that `qwen2.5:7b` appears in `docker compose exec ollama ollama list` |
| The full sheet is not available | Repeat step 3; the guidance itself still works |
| The microphone shows a message instead of recording | Repeat step 4, then restart the API |
| Answers time out | Raise `OLLAMA_INFERENCE_TIMEOUT_S`, or use `qwen2.5:3b` |
| Port 8000 already in use | Set `API_PORT` in `.env`, and `VITE_API_TARGET` in `frontend/.env.local` |

## 7. API reference

The chatbot uses three endpoints: `/api/guide`, `/api/guide/report` and `/api/transcribe`. In development, interactive documentation is available at <http://127.0.0.1:8000/docs>.

| Method | Path | Role |
| --- | --- | --- |
| `POST` | `/api/guide` | One turn of the guidance |
| `POST` | `/api/guide/report` | Report of a session |
| `POST` | `/api/transcribe` | Speech to text |
| `POST` | `/api/classify` | Classification only |
| `POST` | `/api/assist` | Classification and the full reference sheet, without steps |
| `GET` | `/health` | The API is running |
| `GET` | `/ready` | The language model is available |

### Guidance: `POST /api/guide`

A session starts with a message. After that, each request carries exactly one of `message`, `answer` or `event`.

```json
{"message": "Il saigne beaucoup du bras, il est conscient.", "response_language": "en"}
```

```json
{"session_id": "…", "answer": {"prompt_id": "step:external_bleeding/compress:2", "choice": "yes"}}
```

```json
{"session_id": "…", "event": "unresponsive"}
```

| Field | Values |
| --- | --- |
| `language` | Language of the message: `auto` (default), `fr`, `en`, `ar`, `darija` |
| `response_language` | Language of the answer: `fr`, `en`, `ar`, `darija`. By default, that of the message |
| `answer` | `prompt.id` and one of the choices given in the previous response |
| `event` | `unresponsive`, `breathing_problem`, `bleeding`, `responsive`, `breathing_normally`, `help_arrived` |

Main fields of the response:

| Field | Content |
| --- | --- |
| `session_id`, `case` | To continue the session and request its report |
| `phase` | `clarification`, `guidance`, `completed` or `stopped` |
| `emergency_type` | Possible category, never a diagnosis |
| `user_message` | Predefined message |
| `step` | Title, instructions, techniques, source and quotes |
| `prompt` | Question and answer choices |
| `events` | Changes that can be reported now |

### Report: `POST /api/guide/report`

```json
{"session_id": "…", "case": 1, "response_language": "en"}
```

### Dictation: `POST /api/transcribe`

The body is a WAV file: 16-bit PCM, mono, 16 kHz.

```bash
curl -X POST "http://localhost:8000/api/transcribe?language=fr" --data-binary @phrase.wav
```

### Errors

Rejected requests return an `error` object with a `code`, a `message` and `details`, plus the `request_id`.

| Status | Meaning |
| --- | --- |
| 404 | `session_not_found`: session expired, or API restarted |
| 413 | `audio_too_long` |
| 422 | Invalid request, for example `message_too_long`, `unsupported_language`, `invalid_choice`, `invalid_audio` |
| 502 | The model returned an unusable answer; the body is a safe fallback message |
| 503 | The model is unavailable or too slow (safe fallback message), or `speech_unavailable` |

## 8. Tests and evaluation

The guidance reached the right protocol in 34 of 36 simulated scenarios, including all 11 cardiac arrests. These scenarios are synthetic, so the figures describe the prototype on its test sets, not its effect in real emergencies.

### Automated tests

The test suite has 1,283 tests that run without a model, all passing on 30 December 2026, plus 12 that need the real services and are skipped by default. GitHub also checks the code style, the source quotes, the chatbot build and the deployment images on every pull request.

```bash
python -m pip install "./api[dev,eval,rag]"
python -m pytest
ruff check .
```

### Measured results

The first five rows were measured on 27 December 2026 with `qwen2.5:7b` on a 4-core machine without a graphics card.

| Measure | Test set | Result |
| --- | --- | --- |
| Guidance: right protocol reached | 36 scenarios, 4 languages | 34 of 36 (94%) |
| Guidance: right category before any question | 34 scenarios | 24 of 34 (71%) |
| Classification in English | 20 messages | 19 of 20 (95%) |
| Classification in French, Arabic and Darija | 59 messages | 51 of 59 (86%) |
| Typed answers, wording not used to write the keywords | 36 sentences | 29 understood, 7 not understood, 0 misread |
| Questions during a step: right text chosen (30 December, same questions used to tune it) | 38 questions | 37 of 38 |
| Reworded replies: wrong meaning stopped, replies not seen while writing the checks (30 December) | 22 wrong, 16 faithful | 16 stopped, all faithful ones kept |
| Search: right sheet found when the category is known (21 December, `bge-m3`) | 41 messages | 41 of 41 |

In the guidance test, the median time to the first answer was 20 seconds.

### How to read these results

- **The questions correct the model.** On the 59 messages, the model alone recognised 3 of 6 cardiac arrests. In the guidance, the question about breathing leads to the right protocol.
- **The rise from 78% to 86% is not an independent gain.** The same 59 messages scored 78% in Sprint 1. Four of the five extra correct answers come from rules added after that first run.
- **The search result is favourable by design.** It uses the correct category, and each category has one procedure sheet. Without the category filter, the right sheet came first in 29% of cases.
- **Darija in Latin letters is the weak point.** Three of 7 such messages were classified correctly, and both guidance failures come from it. In both, the assistant stopped and gave the emergency numbers.
- **The simulated user always answers correctly.** Real, stressed witnesses would do no better than these results.

Dictation was only tried with synthetic voices: French and English were almost exact, and Arabic had several wrong words, including “is not breathing”.

## 9. Limitations and next steps

The medical review comes first: until a qualified person has approved the content, the application remains a demonstration.

### Current limitations

- The instructions, questions and translations have not been medically reviewed. The Arabic and Darija texts also need a review by a fluent speaker.
- The references are French and European, not Moroccan. The French sheets shown under “Source” still mention French emergency numbers.
- Dictation in Darija, dictation with real voices, and classification with Groq have not been evaluated.
- Reworded replies have not been evaluated with Groq either: its free tier allows about 100 requests per day, and a question uses two or three. The command `python scripts/build_reply_sample.py --provider env --pause 12` writes the sample to read, and continues the next day when the limit is reached.
- Without a graphics card, an answer to a typed message takes about 20 seconds, and simultaneous requests wait their turn.
- Sessions are lost when the API restarts, and the API must run as a single process.
- The licences of the reference PDFs stored in the repository still have to be checked.

### Next steps

1. Have the content reviewed with the file prepared in `docs/validation/`.
2. Improve the understanding of Darija written in Latin letters.
3. Test with real people and real voices, on simulated situations.
4. Compare Whisper models trained on Darija.
5. Add user accounts and a database, then choose a host.

### References

- Ministère de l’Intérieur (France), DGSCGC. *Références techniques nationales, Premiers Secours Citoyen (PSC)*, 07-2026.
- Ministère de l’Intérieur (France), DGSCGC. *Logigrammes PSC*, 07-2026.
- European Resuscitation Council. *Directives 2025, Réanimation de base de l’adulte*, French version 1.0.
- European Resuscitation Council. *Guidelines 2025, First Aid*.
