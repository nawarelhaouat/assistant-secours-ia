# Installation and reproducibility guide

Target: a team member clones the repository and reproduces the Sprint 1 environment.

## 1. Tools

* Docker Desktop with Compose v2, Git, Python 3.11 or 3.12.
* Internet access during setup (images, Python packages, model).

## 2. Clone and configure

```powershell
git clone <repository-url> assistant-secours-ia
cd assistant-secours-ia
Copy-Item .env.example .env
```

## 3. Build and setup phase

```powershell
docker compose build
docker compose -f docker-compose.yml -f docker-compose.setup.yml up -d ollama
docker compose exec ollama ollama pull qwen2.5:7b
docker compose exec ollama ollama list
```

The pull is about 4.7 GB. If it is interrupted (or the container is recreated), run it again: Ollama
resumes partial downloads.

## 4. Runtime

```powershell
docker compose up -d --force-recreate
docker compose ps                       # 3 services "healthy"
```

## 5. Verification

```powershell
python -m pip install "./api[dev,eval]"
python scripts/check_services.py --classify
```

Expected: every line `[OK]`. The first classification includes model loading and may take up to a few
minutes on CPU.

Check network isolation (optional):

```powershell
docker exec secours-qdrant bash -c "timeout 4 bash -c ':> /dev/tcp/1.1.1.1/443' && echo egress || echo no-egress"
docker network ls --filter name=secours
```

## 6. Tests and evaluation

```powershell
$env:PYTHONPATH = "api"
python -m pytest
python scripts/evaluate_classification.py --model-label "qwen2.5:7b"
```

## 7. Using an existing host Ollama instead (optional)

```powershell
ollama pull qwen2.5:7b
docker compose -f docker-compose.yml -f docker-compose.host-ollama.yml up -d api qdrant
```

This is the configuration used for the Sprint 1 live evaluation (see the progress report).

## 8. Known issue observed on the reference machine (2026-12-14)

During Sprint 1 verification, `ollama pull` inside the container (setup network) downloaded about
857 MB, then every request to the registry's storage CDN failed with `connect: connection refused`
from the Docker Desktop VM, while Docker Hub pulls worked. The partial blobs are kept in the
`secours_ollama_models` volume and a later `ollama pull` resumes them. Until the network allows it,
use the host Ollama variant (section 7), which is how the live tests and the evaluation were run.
