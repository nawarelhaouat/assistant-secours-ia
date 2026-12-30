# Hardware assessment and model selection

## Reference machine (measured on 2026-12-14)

| Resource | Value |
|---|---|
| OS | Windows 10 Pro 22H2 (build 19045) |
| CPU | AMD Ryzen 5 PRO 4650U, 6 cores / 12 threads |
| RAM | 16 GB (Docker Desktop WSL2 VM limited to ~8 GB) |
| GPU | AMD Radeon integrated graphics (512 MB dedicated), no CUDA: **CPU-only inference** |
| Free disk | ~22 GB on C: |
| Ollama | native Windows 0.40.22 (already holding `qwen2.5:7b`); container 0.35.1 |

## Decision

| Candidate | Q4 size | Fit on this machine | Decision |
|---|---|---|---|
| Qwen2.5-14B (Sprint 0 target) | ~9 GB | exceeds the 8 GB Docker VM; on host would leave little RAM; estimated > 1 min per request on CPU | rejected for Sprint 1 (kept as target for a GPU machine) |
| **Qwen2.5-7B-Instruct** (`qwen2.5:7b`, Q4_K_M, 7.6B params) | 4.7 GB | fits in 8 GB; already present locally (no extra download) | **selected** |
| Qwen2.5-3B (`qwen2.5:3b`) | ~1.9 GB | faster, weaker multilingual extraction expected | documented fallback for 8 GB machines |

Rationale: 7B is the largest Qwen2.5 variant that runs reliably within the available memory on CPU,
while preserving reasonable Arabic/French ability. Only one model was downloaded.

Measured on this machine (not a benchmark, single runs):
* cold load of `qwen2.5:7b` in native Ollama: 11.8 s;
* first classification through the Docker API (cold, long few-shot prompt): 105 s;
* warm classification: about 20 to 30 s per request (see `results/sprint-1/` for the full distribution).

## With an NVIDIA graphics card (measured on 2026-12-30, RTX 4060 Laptop 8 GB)

`docker-compose.gpu.yml` runs the same model on the card (4.7 GB of its memory). A message typed during a step took
4 to 9 seconds, against 15 to 27 seconds on the processor of the same computer. The first message after a start is slower.

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml -f docker-compose.gpu.yml up -d
```

## Configuration

```dotenv
OLLAMA_MODEL=qwen2.5:7b          # or qwen2.5:3b, qwen2.5:14b on a GPU machine
OLLAMA_INFERENCE_TIMEOUT_S=180
OLLAMA_TEMPERATURE=0
OLLAMA_NUM_CTX=4096
```

Inference uses Ollama structured outputs (`format` = JSON schema of `ModelClassificationOutput`),
temperature 0 and a fixed seed for reproducibility.

## Using Groq instead of the local model (optional)

Groq runs the classification online. Keep `qwen2.5:7b` installed: it takes over when Groq does not
answer. Ollama and `bge-m3` are also needed for protocol retrieval. Create a free key at https://console.groq.com/keys and put it in `.env`
(never in `.env.example`, which is committed):

```dotenv
LLM_PROVIDER=groq
GROQ_API_KEY=your_key
```

Then recreate the API container:

```
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --no-deps --build api
```

Set `LLM_PROVIDER=ollama` and run the same command to go back to the local model.

* **Privacy:** the messages leave your machine and are sent to Groq. Use simulated data only.
* **Limits:** the documentation (read on 2026-12-25) gives 100 requests per day and 8,000 tokens per
  minute for `openai/gpt-oss-120b`. The exact limits are in the Groq account. Over the limit, the local model
  answers instead (see below) and the API logs `groq_request_failed` with the cause.
* **Fallback:** when Groq reaches its limit, is slow or cannot be reached, the same message goes to the
  local model. Groq is left alone for as long as it asks (one minute for other failures, one hour at most),
  then tried again. Answers are slower meanwhile, and questions get the validated texts word for word.
  `GROQ_FALLBACK=false` turns this off, for example to measure Groq alone.
* **Results:** the Sprint 1 metrics were measured with `qwen2.5:7b` and do not apply. Evaluate again,
  with a pause between the cases to stay under the limits:

```
python scripts/evaluate_classification.py --pause 35 --model-label "openai/gpt-oss-120b (Groq)" --output results/groq
```
