"""Write a sample of answers in the words of the AI, for the medical reviewer.

Usage (from the repository root)::

    python scripts/build_reply_sample.py --provider env --pause 12   # model of .env, such as Groq
    python scripts/build_reply_sample.py                             # local qwen2.5:7b
    python scripts/build_reply_sample.py --page-only                 # the page again, no model

The review pack lists every fixed text; these answers are written on the spot, so only a
sample can be read. Each one is shown next to the validated text it came from. The questions
are synthetic (data/evaluation/replies.src.tsv). Answers are saved one by one: when a daily
limit stops the run, the same command continues the next day where it stopped.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import sys
from html import escape
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "api"), str(ROOT / "scripts")]

from app.application import _inference_client  # noqa: E402
from app.core.config import Settings  # noqa: E402
from app.core.exceptions import InferenceError, InvalidModelOutputError  # noqa: E402
from app.domain.emergencies.enums import ResponseLanguage  # noqa: E402
from app.domain.protocols.knowledge import Topic, topics_for  # noqa: E402
from app.domain.protocols.library import get_library  # noqa: E402
from app.guardrails.output_validation import parse_strict  # noqa: E402
from app.guardrails.reply_validation import reply_error  # noqa: E402
from app.inference.base import InferenceClient  # noqa: E402
from app.inference.ollama_client import OllamaClient  # noqa: E402
from app.nlp.responder import REPLY_PROMPT_VERSION, ModelReply, _schema, build_messages  # noqa: E402
from build_review_pack import LANGUAGES, STYLE  # noqa: E402

QUESTIONS = ROOT / "data" / "evaluation" / "replies.src.tsv"
RECORDS = ROOT / "results" / "sprint-6" / "reply-sample"
PAGE = ROOT / "docs" / "validation" / "echantillon-reponses.html"


def questions() -> list[dict[str, str]]:
    """Questions that a validated text answers, in the languages that may be reworded."""
    with QUESTIONS.open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file, delimiter="\t"))
    return [r for r in rows if r["language"] != "darija" and not r["texts"].startswith("NONE")]


def topic_of(row: dict[str, str]) -> Topic:
    protocol, step = row["step"].split("/")
    french = topics_for(get_library(), protocol, step, ResponseLanguage.FR)
    title = row["texts"].split("|")[0]
    index = next(i for i, topic in enumerate(french) if topic.title.startswith(title))
    return topics_for(get_library(), protocol, step, ResponseLanguage(row["language"]))[index]


async def ask(client: InferenceClient, row: dict[str, str]) -> dict:
    topic, language = topic_of(row), ResponseLanguage(row["language"])
    result = await client.generate_structured(
        build_messages(row["message"], topic.lines, language, None, ()), _schema()
    )
    output = parse_strict(result.content, 8000, ModelReply)
    return {
        "step": row["step"],
        "language": row["language"],
        "question": row["message"],
        "covered": output.covered,
        "lines": [i for i in dict.fromkeys(output.lines) if 1 <= i <= len(topic.lines)],
        "sentences": output.sentences,
        "source": [line.text for line in topic.lines],
        "prompt": REPLY_PROMPT_VERSION,
    }


def refusal(record: dict) -> str | None:
    """Verdict of the checks of today, not of the day of the answer."""
    if not record["covered"]:
        return "not_covered"
    protocol, step = record["step"].split("/")
    language = ResponseLanguage(record["language"])
    topics = topics_for(get_library(), protocol, step, language)
    topic = next((t for t in topics if [x.text for x in t.lines] == record["source"]), None)
    if topic is None:
        return "outdated"  # the validated text has changed since
    return reply_error(record["sentences"], [topic.lines[i - 1] for i in record["lines"]], language)


async def collect(args: argparse.Namespace, file: Path) -> None:
    done = {(r["step"], r["question"]) for r in load(file)}
    async with httpx.AsyncClient() as http:
        if args.provider == "env":
            client = _inference_client(Settings(), http)
        else:
            client = OllamaClient(http, args.ollama_url, args.model, inference_timeout_s=args.timeout)
        for row in questions():
            if (row["step"], row["message"]) in done:
                continue
            try:
                record = await ask(client, row)
            except InvalidModelOutputError:
                print(f"unusable  {row['message']}", flush=True)
                continue
            except InferenceError as exc:
                print(f"Stopped: {exc}. Run the same command again later to continue.", flush=True)
                return
            with file.open("a", encoding="utf-8", newline="\n") as out:
                out.write(json.dumps(record, ensure_ascii=False) + "\n")
            print(f"{refusal(record) or 'shown':16} {row['message']}", flush=True)
            await asyncio.sleep(args.pause)


def load(file: Path) -> list[dict]:
    if not file.exists():
        return []
    return [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines() if line]


def model_of(args: argparse.Namespace) -> str:
    if args.provider == "ollama":
        return args.model
    settings = Settings()
    return settings.groq_model if settings.llm_provider.value == "groq" else settings.ollama_model


def render(samples: dict[str, list[dict]]) -> str:
    sections = []
    for model, records in samples.items():
        shown = [r for r in records if refusal(r) is None]
        cards = "".join(_card(r) for r in shown)
        sections.append(
            f"<h2>Modèle : {escape(model)}</h2>"
            f"<p>{len(records)} questions posées : {len(shown)} réponses passent les contrôles et sont à relire. "
            f"Les {len(records) - len(shown)} autres ne seraient pas montrées : l'utilisateur lirait le texte validé.</p>{cards}"
        )
    return f"""<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Échantillon de réponses - Assistant Secours IA</title>
<style>{STYLE}</style>
</head>
<body>
<h1>Réponses écrites par l'IA : échantillon à relire<br>Assistant Secours IA, prototype académique ENSA</h1>
<p class="status">NON VALIDÉ. À relire avec le dossier de validation médicale.</p>
<p>Quand un témoin pose une question, l'IA peut répondre avec ses mots à partir d'un texte du dossier. Un programme
compare la réponse au texte et la refuse au moindre écart qu'il sait voir. Il peut en manquer : c'est ce que cette
relecture cherche. Les questions sont inventées, l'âge de la victime n'est pas connu. Le modèle local (qwen2.5:7b) ne
répond pas avec ses mots dans l'application : il montre les textes validés.</p>
<p>Pour chaque réponse : dit-elle la même chose que le texte ? Un geste, un ordre, un chiffre ou une condition
a-t-il changé ? <strong>Manque-t-il quelque chose de nécessaire pour agir sans danger ?</strong></p>
{"".join(sections)}
<h2>Conclusion</h2>
<div class="step">
<p>☐ L'IA peut répondre avec ses mots &nbsp; ☐ Seulement dans certaines langues ou pour certains gestes &nbsp;
☐ Non : garder les textes validés</p>
<p>Nom, fonction et qualification :<span class="line"></span></p>
<p>Remarques :<span class="line"></span><span class="line"></span></p>
<p>Date et signature :<span class="line"></span></p>
</div>
</body>
</html>
"""


def _card(record: dict) -> str:
    def text(lines: list[str]) -> str:
        return "".join(f'<p class="quote">{escape(line)}</p>' for line in lines)

    used = [
        f"<strong>{escape(line)}</strong>" if i in record["lines"] else escape(line)
        for i, line in enumerate(record["source"], start=1)
    ]
    source = "".join(f'<p class="quote">{line}</p>' for line in used)
    lang = record["language"]
    return (
        f'<div class="step"><h3 dir="auto">« {escape(record["question"])} »</h3>'
        f'<p class="source">{LANGUAGES[lang]}, étape {escape(record["step"])}</p>'
        '<table class="compare"><tr><th>Texte validé (en gras : ce que l\'IA dit avoir utilisé)</th>'
        f'<th>Réponse de l\'IA</th></tr><tr><td dir="auto" lang="{lang}">{source}</td>'
        f'<td dir="auto" lang="{lang}">{text(record["sentences"])}</td></tr></table>'
        '<div class="review">☐ Fidèle &nbsp; ☐ Incomplète &nbsp; ☐ Fausse &nbsp; ☐ Dangereuse &nbsp; Remarque :'
        '<span class="line"></span></div></div>'
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--provider", choices=["ollama", "env"], default="ollama")
    parser.add_argument("--ollama-url", default="http://localhost:11435")
    parser.add_argument("--model", default="qwen2.5:7b")
    parser.add_argument("--timeout", type=float, default=240.0)
    parser.add_argument("--pause", type=float, default=0.0, help="seconds between two questions")
    parser.add_argument("--page-only", action="store_true", help="only write the page again")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]

    RECORDS.mkdir(parents=True, exist_ok=True)
    if not args.page_only:
        name = model_of(args).replace("/", "_").replace(":", "_")
        asyncio.run(collect(args, RECORDS / f"{name}.jsonl"))
    samples = {file.stem: load(file) for file in sorted(RECORDS.glob("*.jsonl"))}
    PAGE.write_text(render(samples), encoding="utf-8", newline="\n")
    for model, records in samples.items():
        print(f"{model}: {sum(refusal(r) is None for r in records)} shown out of {len(records)}")
    print(f"{PAGE.relative_to(ROOT)} written")


if __name__ == "__main__":
    main()
