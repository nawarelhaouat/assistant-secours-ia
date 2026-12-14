# Git workflow

| Branch | Purpose |
|---|---|
| `main` | stable, demonstrable versions (tagged at the end of each sprint, e.g. `sprint-1`) |
| `develop` | integration branch; every feature branch is merged here first |
| `feature/backend-infra` | backend and infrastructure (Member 1) |
| `feature/nlp-classification` | NLP, prompts, evaluation (Member 2) |

Rules:
1. Branch from `develop`; open a merge/pull request back to `develop`.
2. Before merging: `ruff check`, `ruff format --check` and `pytest` must pass.
3. `develop` is merged into `main` at sprint review, then tagged.
4. Commit messages: imperative, scoped, e.g. `feat(nlp): ground observations in message evidence`,
   `fix(api): return 503 on inference timeout`, `docs(sprint-1): update backlog`.
5. Never commit `.env`, model files, volumes or evaluation scratch outputs (see `.gitignore`).

Local initialization (already done in this repository):

```powershell
git init -b main
git add .
git commit -m "chore: initialize Sprint 1 foundation"
git branch develop
git branch feature/backend-infra
git branch feature/nlp-classification
```

No remote is configured; adding one (`git remote add origin <url>`) and pushing is left to the team.
