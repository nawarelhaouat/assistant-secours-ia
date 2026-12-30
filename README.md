# 7AI

**7AI** joins « 7ay » (حي, "alive" in Arabic) and "AI" (artificial intelligence).

It is a multilingual chatbot that guides the witness of a medical emergency in Morocco, one step at a time,
until help arrives. It works in French, English, Arabic and Darija, with a language model that runs locally.

**The language model never decides what to do.** Rules in code choose each step, and the text of a step was
written in advance from published first aid references. To answer a question, the model may explain these texts
in simpler words, never add to them: code checks each reply, and shows the original text if a check fails.

> **Academic prototype.** The medical content has not been reviewed by a qualified person. Use simulated
> situations only. In a real emergency in Morocco, call 141 (SAMU) or 15 (Civil Protection).

![A guidance step with its question and answer buttons](docs/images/guidance.jpg)

**Full documentation: [docs/documentation.md](docs/documentation.md)**

## What it does

- Covers six situations: cardiac arrest, choking, external bleeding, burns, unconsciousness and suspected stroke.
  For anything else, it stops and refers to 141 and 15.
- Guides step by step with buttons or typed answers, and adapts when the situation changes.
- Answers questions such as "where do I put my hands?" from the same references, or says that it doesn't know.
- Shows the source of each step: document, page and exact text.
- Takes dictation, reads the answers aloud, and shows the position to give to the emergency services.
- Prepares a report of what was said, observed and done, with the times.

## Architecture

```mermaid
flowchart LR
    browser["React chatbot"] <--> api["FastAPI<br/>LangGraph workflow, rules, protocols, Whisper"]
    api --> ollama["Ollama<br/>qwen2.5:7b, bge-m3"]
    api --> qdrant["Qdrant<br/>reference documents"]
```

## Quick start

You need Docker Desktop, Python 3.11 or 3.12, Node.js 20.19+ or 22.12+, and 16 GB of memory.
Run the commands from the root of the project.

```bash
# 1. Backend
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --build

# 2. Models (about 6 GB, once). If a download stops, run the command again: it resumes.
docker compose exec ollama ollama pull qwen2.5:7b
docker compose exec ollama ollama pull bge-m3

# 3. Reference documents (once)
python -m pip install "./api[rag]"
python scripts/build_chunks.py
python scripts/index_protocols.py --ollama-url http://localhost:11435

# 4. Dictation (optional, once)
python scripts/setup_speech.py

# 5. Chatbot
cd frontend
npm install
npm run dev
```

Open <http://localhost:5173>. The API documentation is at <http://127.0.0.1:8000/docs>, and
<http://127.0.0.1:8000/ready> tells whether the model is available.

To stop, run `docker compose down`. Do not add `-v`: it deletes the models and the index.

To use an Ollama already installed on the computer, or if the download fails inside the container, see the
[installation guide](docs/setup/installation.md). For a single address without Node.js, see
[deployment](docs/setup/deployment.md).

## Tests

```bash
python -m pip install "./api[dev,eval,rag]"
python -m pytest
ruff check .
ruff format --check .
```

These tests simulate the language model. The real model is measured separately:

| Measure (`qwen2.5:7b`, synthetic messages) | Result |
|---|---|
| Guidance: right protocol reached | 34 of 36 scenarios |
| Classification in French, Arabic and Darija | 51 of 59 messages |
| Classification in English | 19 of 20 messages |

What these numbers do and do not show: [evaluation](docs/evaluation/protocol.md).

## Main limitations

- No medical review yet, and Arabic and Darija texts still to be checked by a fluent speaker.
- Darija written in Latin letters is often not understood.
- About 20 seconds per typed message without a graphics card.
- No user accounts and no rate limit: do not expose the application publicly.

## Documentation

| Topic | Document |
|---|---|
| Everything, in one document | [documentation.md](docs/documentation.md) |
| Step-by-step guidance (French) | [guidance-workflow.md](docs/architecture/guidance-workflow.md) |
| Voice and location (French) | [voice-and-location.md](docs/architecture/voice-and-location.md) |
| Report for the emergency services (French) | [first-aid-report.md](docs/architecture/first-aid-report.md) |
| Classification API (Sprint 1 scope) | [classification-api.md](docs/api/classification-api.md) |
| Detailed run guide (Sprint 1 scope) | [run-and-use-guide.md](docs/setup/run-and-use-guide.md) |
| Models and Groq option | [model-selection.md](docs/setup/model-selection.md) |
| Deployment (French) | [deployment.md](docs/setup/deployment.md) |
| Evaluation (French) | [protocol.md](docs/evaluation/protocol.md) |
| Medical review, not done yet (French) | [validation](docs/validation/README.md) |
| Dependencies | [dependencies.md](docs/setup/dependencies.md) |
| Sprint 1 (French) | [progress report](docs/sprint-1/etat-avancement.md), [backlog](docs/sprint-1/backlog.md), [architecture](docs/architecture/sprint-1-architecture.md) |

## Team

Abdessettar Fatima-Ezzahra and EL Haouat Nawar, computer and software engineers, ENSA.
