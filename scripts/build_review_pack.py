"""Write the document a qualified first aid professional needs to review the prototype.

Usage (from the repository root)::

    python scripts/build_review_pack.py

The document lists everything the assistant can display or decide: steps, quotes,
questions, transitions, predefined texts. It is generated from the application itself,
so it cannot differ from what the users see. Open it in a browser to print it or to
save it as a PDF.

The fingerprint identifies the reviewed content. Any later change of a text or of a rule
gives another fingerprint: a validation is only worth for the fingerprint it names.
"""

from __future__ import annotations

import hashlib
import json
import sys
from collections.abc import Iterable, Mapping
from html import escape
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "api")]

from app.domain.protocols.adaptation import (  # noqa: E402
    PRIORITY,
    SituationEvent,
    adapt_to_event,
    available_events,
)
from app.domain.protocols.library import get_library  # noqa: E402
from app.domain.protocols.models import DONE, SourceQuote, Step, StructuredProtocol  # noqa: E402
from app.domain.protocols.questions import CHOICE_LABELS, QUESTIONS, SELF_QUESTIONS, Texts, asked  # noqa: E402
from app.guardrails.conversation_texts import all_texts  # noqa: E402
from app.guardrails.guidance import (  # noqa: E402
    CHOKING_CONSCIOUSNESS,
    CHOKING_CONSCIOUSNESS_SIMPLER,
    CLARIFICATION_CHOICES,
    CLARIFICATION_TEXTS,
    EVENT_LABELS,
    NOTICES,
    REMINDERS,
    SIMPLER_CLARIFICATIONS,
)
from app.guardrails.report import FIELD_LABELS, NOT_KNOWN, NOT_NORMAL, SIGN_LABELS, VALUE_LABELS  # noqa: E402

OUTPUT = ROOT / "docs" / "validation" / "dossier-validation-medicale.html"
LANGUAGES = {"fr": "Français", "en": "Anglais", "ar": "Arabe", "darija": "Darija"}

# Decisions taken by the team that no source settles, or that depend on the country.
OPEN_POINTS = (
    "Pour répondre à une question (« où je mets mes mains ? »), l'IA peut reformuler les textes de ce dossier, ou un "
    "passage du PSC, sans rien y ajouter. Un programme refuse la réponse si un nombre, un geste, une partie du corps, un "
    "objet, un ordre, une position, une limite ou une interdiction ne correspond pas, mais il peut manquer une erreur ou "
    "un oubli. Ces réponses ne sont pas écrites à l'avance : un échantillon est à relire dans "
    "« echantillon-reponses.html ». Est-ce acceptable ?",
    "Les fiches viennent des références françaises PSC (ministère de l'Intérieur, juillet 2026). "
    "Conviennent-elles au Maroc, ou faut-il une référence marocaine ?",
    "Numéros affichés par l'assistant : 141 (SAMU) et 15 (Protection civile). Les fiches citées mot pour mot "
    "peuvent mentionner les numéros français ; un avertissement est affiché. Est-ce suffisant ?",
    "Un AVC suspecté suit la fiche « Malaises » (02PR05). Est-ce adapté, en particulier pour l'urgence de l'appel ?",
    "Quand l'utilisateur ne sait pas si la respiration est normale, l'arrêt cardiaque est retenu.",
    "Quand l'utilisateur ne sait pas si une brûlure est grave, elle est traitée comme grave.",
    "Quand la cause d'une perte de connaissance est inconnue, la victime est laissée sur le dos.",
    "Les consignes affichées sont des reformulations courtes des fiches, écrites par l'équipe en français, puis en "
    "anglais, en arabe et en darija. Chaque étape de ce dossier montre la reformulation à côté du texte d'origine. "
    "A-t-on ajouté, oublié ou adouci un geste, un chiffre ou une condition ? Chaque langue est à relire.",
    "Une réponse tapée est comprise par mots-clés, puis par l'IA qui choisit parmi les réponses prévues. Ce qui a déjà "
    "été dit n'est plus demandé, et peut faire passer une question. Quand la réponse n'est pas claire, la question est "
    "reposée plus simplement. L'IA seule ne conclut jamais que la personne répond ou respire normalement.",
    "L'assistant ne demande pas l'âge avant la réanimation : les consignes adulte, enfant et nourrisson "
    "sont affichées ensemble.",
    "En cas d'étouffement, l'assistant demande si la personne est éveillée, et non si elle répond : une personne "
    "éveillée qui s'étouffe ne peut pas parler, et un « non » menait à la réanimation sans claques dans le dos. "
    "Faut-il poser cette question, ou commencer les claques dès que la personne ne peut plus parler ni tousser ?",
    "Le bilan indique « affiché, non confirmé » tant que l'utilisateur n'a pas appuyé sur « C'est fait » ou écrit "
    "que c'est fait. Une question (« et maintenant ? ») ou un simple « ok » ne compte pas. "
    "Sa structure suit la fiche PSE 04PR06 (p. 72). Convient-elle à une équipe de secours au Maroc ?",
)

STYLE = """
body { max-width: 900px; margin: 24px auto; padding: 0 16px; font: 15px/1.5 "Segoe UI", Arial, "Noto Sans Arabic", sans-serif; color: #1b1b1f; }
h1 { font-size: 26px; line-height: 1.25; } h2 { margin-top: 40px; padding-bottom: 4px; border-bottom: 2px solid #1b1b1f; font-size: 21px; }
h3 { margin: 0 0 6px; font-size: 16px; } code { font-size: 13px; }
table { width: 100%; border-collapse: collapse; margin: 8px 0; } th, td { padding: 5px 8px; border: 1px solid #b9b9c2; text-align: start; vertical-align: top; }
th { background: #f1f1f4; } .compare td { width: 50%; } .status { padding: 10px 14px; border: 2px solid #96201d; color: #96201d; font-weight: 700; }
.step { margin: 14px 0; padding: 12px 14px; border: 1px solid #b9b9c2; border-radius: 6px; }
.quote { margin: 2px 0; } .l1 { margin-inline-start: 18px; } .l2 { margin-inline-start: 36px; }
.source, .titles { color: #55555f; font-size: 13px; } .review { margin-top: 10px; padding-top: 8px; border-top: 1px dashed #b9b9c2; }
.line { display: block; height: 24px; border-bottom: 1px dotted #55555f; }
@media print { body { margin: 0; font-size: 11pt; } .step, tr { break-inside: avoid; } h2, h3 { break-after: avoid; } }
"""


def content() -> dict[str, Any]:
    """Everything that is reviewed, as plain data."""
    texts: dict[str, Mapping[Any, Texts]] = {
        "notices": NOTICES,
        "reminders": REMINDERS,
        "events": EVENT_LABELS,
        "clarifications": CLARIFICATION_TEXTS,
        "clarifications_simpler": SIMPLER_CLARIFICATIONS,
        "clarifications_choking": {"text": CHOKING_CONSCIOUSNESS, "simpler": CHOKING_CONSCIOUSNESS_SIMPLER},
        "clarification_choices": CLARIFICATION_CHOICES,
        "report_fields": FIELD_LABELS,
        "report_values": {"/".join(k): v for k, v in VALUE_LABELS.items()},
        "report_other": {"not_known": NOT_KNOWN, "not_normal": NOT_NORMAL},
        "report_signs": SIGN_LABELS,
        "conversation": {str(i): texts for i, texts in enumerate(all_texts())},
        "questions_to_victim": {name: asked(name, to_victim=True)[0] for name in SELF_QUESTIONS},
    }
    return {
        "protocols": [p.model_dump(mode="json") for p in get_library()],
        "questions": {
            name: {
                "text": dict(q.text),
                "simpler": dict(q.simpler or {}),
                "choices": {c: dict(t) for c, t in q.choices.items()},
            }
            for name, q in QUESTIONS.items()
        },
        "transitions": {p.category.value: transitions(p) for p in get_library()},
        "texts": {group: {str(k): dict(v) for k, v in items.items()} for group, items in texts.items()},
        "open_points": list(OPEN_POINTS),
    }


def fingerprint(data: dict[str, Any]) -> str:
    raw = json.dumps(data, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]


def transitions(protocol: StructuredProtocol) -> list[tuple[str, str]]:
    """Effect of each "the situation changes" button, for the usual state of the person in this protocol."""
    category = protocol.category.value
    usual = {
        "cardiac_arrest": ("unconscious", "abnormal"),
        "unconsciousness": ("unconscious", "normal"),
        "choking": ("conscious", "abnormal"),
    }.get(category, ("conscious", "normal"))
    observations = {"consciousness": usual[0], "breathing": usual[1], "external_bleeding": "unknown"}
    rows = []
    for event in available_events(category):
        if event is SituationEvent.HELP_ARRIVED:
            effect = "fin du guidage"
        else:
            change = adapt_to_event(category, observations, event)
            if change.target:
                effect = f"passe à « {_target_name(change.target, category)} »"
            elif change.recheck:
                effect = (
                    f"demande d'abord « {CLARIFICATION_TEXTS[change.recheck]['fr']} » ; si non : fiche "
                    "de la personne qui ne répond pas ; si oui : même étape, rappeler les secours"
                )
            elif change.worsened:
                effect = "même étape, rappeler les secours"
            else:
                effect = "même étape"
        rows.append((EVENT_LABELS[event]["fr"], effect))
    return rows


def _target_name(target: str, protocol: str) -> str:
    library = get_library()
    if "/" not in target and (found := _protocol(target)):
        return found.section_title
    category, step_id = library.resolve(target, protocol)
    title = library.step(category, step_id).title["fr"]
    other = _protocol(category)
    return title if category == protocol or other is None else f"{other.section_title} : {title}"


def _protocol(category: str) -> StructuredProtocol | None:
    return next((p for p in get_library() if p.category.value == category), None)


def _quotes(lines: Iterable[str]) -> str:
    html = []
    for line in lines:
        level = 1 if line.startswith("o ") else 2 if line.startswith("§ ") else 0
        html.append(f'<p class="quote l{level}">• {escape(line[2:] if level else line)}</p>')
    return "".join(html)


def _comparison(quotes: Iterable[str], text: Mapping[Any, Iterable[str]]) -> str:
    """The words of the source next to the words that the user reads, then the other languages."""

    def lines(lang: str) -> str:
        return "".join(f'<p class="quote">{escape(line)}</p>' for line in text[lang])

    others = "".join(
        f'<tr><th>{name}</th><td dir="auto" lang="{"ary" if lang == "darija" else lang}">{lines(lang)}</td></tr>'
        for lang, name in LANGUAGES.items()
        if lang != "fr"
    )
    return (
        '<table class="compare"><tr><th>Texte de la fiche</th><th>Texte affiché, en français</th></tr>'
        f"<tr><td>{_quotes(quotes)}</td><td>{lines('fr')}</td></tr></table><table>{others}</table>"
    )


def _to_victim(text: Mapping[Any, Iterable[str]]) -> str:
    rows = "".join(
        f'<tr><th>{name}</th><td dir="auto">'
        + "".join(f'<p class="quote">{escape(line)}</p>' for line in text[lang])
        + "</td></tr>"
        for lang, name in LANGUAGES.items()
    )
    return f"<p><strong>Texte affiché si l'utilisateur est lui-même blessé</strong></p><table>{rows}</table>"


def _pages(first: int, last: int) -> str:
    return f"p. {first}" if first == last else f"p. {first}-{last}"


def _review() -> str:
    return (
        '<div class="review">☐ Conforme &nbsp; ☐ À corriger &nbsp; ☐ À supprimer &nbsp; Remarque :'
        '<span class="line"></span></div>'
    )


def _rule(rule: SourceQuote) -> str:
    return (
        f'<p class="source">Règle : « {escape(rule.quote)} » ({escape(rule.source_id)}, p. {rule.page})</p>'
    )


def _step(step: Step, protocol: StructuredProtocol) -> str:
    category = protocol.category.value
    titles = " · ".join(
        f'<bdi lang="{"ary" if lang == "darija" else lang}">{escape(step.title[lang])}</bdi>'
        for lang in LANGUAGES
        if lang != "fr"
    )
    parts = [f"<h3>{escape(step.title['fr'])}</h3>", f'<p class="titles">{titles}</p>']
    if step.instructions:
        parts.append(_comparison(step.instructions, step.text))
        if step.self_text:
            parts.append(_to_victim(step.self_text))
    for technique in step.techniques:
        parts.append(
            f"<p><strong>Comment faire : {escape(technique.section_title)}</strong> "
            f'<span class="source">({technique.section_code}, '
            f"{_pages(technique.page_start, technique.page_end)})</span></p>"
            f"{_comparison(technique.instructions, technique.text)}"
        )
        if technique.self_text:
            parts.append(_to_victim(technique.self_text))
    question = QUESTIONS[step.question] if step.question else None
    if question:
        parts.append(f"<p><strong>Question : {escape(question.text['fr'])}</strong></p>")
    if step.next:
        labels = question.choices if question else {DONE: CHOICE_LABELS[DONE]}
        rows = "".join(
            f"<tr><td>{escape(labels[choice]['fr'])}</td><td>{escape(_target_name(target, category))}</td></tr>"
            for choice, target in step.next.items()
        )
        parts.append(f"<table><tr><th>Réponse</th><th>Étape suivante</th></tr>{rows}</table>")
    else:
        parts.append("<p>Dernière étape : affichée jusqu'à l'arrivée des secours.</p>")
    if step.if_unconscious:
        parts.append(
            "<p>Si la personne ne répond pas, cette étape est remplacée par "
            f"« {escape(_target_name(step.if_unconscious, category))} ».</p>"
        )
    if step.explains:
        names = ", ".join(f"« {escape(_target_name(target, category))} »" for target in step.explains)
        parts.append(f"<p>Si l'utilisateur pose une question, l'assistant peut aussi montrer : {names}.</p>")
    parts.extend(_rule(rule) for rule in step.rule_sources)
    return f'<div class="step">{"".join(parts)}{_review()}</div>'


def _texts_table(title: str, items: Iterable[Texts]) -> str:
    head = "".join(f"<th>{name}</th>" for name in LANGUAGES.values())
    rows = "".join(
        "<tr>" + "".join(f'<td dir="auto">{escape(texts[lang])}</td>' for lang in LANGUAGES) + "</tr>"
        for texts in items
    )
    return f"<h3>{escape(title)}</h3><table><tr>{head}</tr>{rows}</table>{_review()}"


def render() -> str:
    code = fingerprint(content())
    protocols = sorted(get_library(), key=lambda p: PRIORITY.index(p.category.value))
    points = "".join(f'<div class="step">{escape(point)}{_review()}</div>' for point in OPEN_POINTS)
    sections = []
    for protocol in protocols:
        rows = "".join(
            f"<tr><td>{escape(event)}</td><td>{escape(effect)}</td></tr>"
            for event, effect in transitions(protocol)
        )
        sections.append(
            f"<h2>Protocole : {escape(protocol.section_title)}</h2>"
            f'<p class="source">{escape(protocol.source_title)}, fiche {protocol.section_code}, '
            f"{_pages(protocol.page_start, protocol.page_end)}</p>"
            f"{''.join(_step(step, protocol) for step in protocol.steps)}"
            f'<div class="step"><h3>Si la situation change pendant ce protocole</h3>'
            f"<table><tr><th>Bouton</th><th>Effet</th></tr>{rows}</table>{_review()}</div>"
        )
    questions = "".join(
        f"<h3>{escape(q.text['fr'])}</h3><table>"
        "<tr><th></th><th>Question</th><th>Si la réponse n'est pas comprise</th><th>Réponses</th></tr>"
        + "".join(
            f"<tr><th>{name}</th><td dir='auto'>{escape(q.text[lang])}</td>"
            f"<td dir='auto'>{escape(q.simpler[lang] if q.simpler else '')}</td>"
            f"<td dir='auto'>{escape(' / '.join(c[lang] for c in q.choices.values()))}</td></tr>"
            for lang, name in LANGUAGES.items()
        )
        + f"</table>{_review()}"
        for q in QUESTIONS.values()
    )
    report = [*FIELD_LABELS.values(), *VALUE_LABELS.values(), NOT_NORMAL, NOT_KNOWN, *SIGN_LABELS.values()]
    order = ", ".join(p.section_title for p in protocols)
    return f"""<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Dossier de validation médicale - Assistant Secours IA</title>
<style>{STYLE}</style>
</head>
<body>
<h1>Dossier de validation médicale<br>Assistant Secours IA, prototype académique ENSA</h1>
<p class="status">NON VALIDÉ. Ce dossier sert à préparer la relecture par une personne qualifiée en secourisme
ou en médecine d'urgence. Il n'a encore été relu par personne.</p>
<p>Empreinte du contenu : <code>{code}</code>. Elle change dès qu'un texte ou une règle change :
une validation ne vaut que pour l'empreinte qu'elle cite.</p>
<h2>Comment relire</h2>
<p>L'assistant classe la situation décrite par un témoin, pose des questions prédéfinies, puis affiche une étape à la
fois. Le modèle de langage (IA) ne choisit jamais l'étape : il classe, repère des observations et reconnaît une réponse prévue.
Quand le témoin pose une question, il peut aussi expliquer avec ses mots un texte de ce dossier (premier point à trancher).
Ce dossier contient tout ce que l'assistant peut décider, et tous les textes écrits à l'avance :</p>
<ul>
<li>le « texte de la fiche » est cité mot pour mot de la fiche indiquée ;</li>
<li>le « texte affiché » est ce que lit l'utilisateur : il a été écrit par l'équipe à partir de cette fiche ;</li>
<li>les titres, les questions, les messages et l'enchaînement des étapes sont écrits par l'équipe.</li>
</ul>
<p>Cochez une case par bloc et notez vos remarques. La dernière page est à signer.</p>
<h2>Points à trancher</h2>
<p>Choix de l'équipe, à confirmer ou à corriger en priorité.</p>
{points}
<div class="step">Ordre de priorité quand la situation change : {escape(order)}.{_review()}</div>
{"".join(sections)}
<h2>Questions des étapes, dans les quatre langues</h2>
{questions}
<h2>Autres textes prédéfinis</h2>
{_texts_table("Questions de clarification", CLARIFICATION_TEXTS.values())}
{_texts_table("Les mêmes, si la réponse n'est pas comprise", SIMPLER_CLARIFICATIONS.values())}
{_texts_table("En cas d'étouffement, au lieu de « répond-elle »", (CHOKING_CONSCIOUSNESS, CHOKING_CONSCIOUSNESS_SIMPLER))}
{_texts_table("Messages de l'assistant", NOTICES.values())}
{_texts_table("Rappel ajouté sous une réponse à une question", REMINDERS.values())}
{_texts_table("Boutons « La situation change ? »", EVENT_LABELS.values())}
{_texts_table("Questions posées à un utilisateur blessé", [asked(n, to_victim=True)[0] for n in SELF_QUESTIONS])}
{_texts_table("Premiers mots écrits par l'équipe, et boutons d'un utilisateur blessé", all_texts())}
{_texts_table("Mots du bilan pour les secours", report)}
<h2>Conclusion de la relecture</h2>
<div class="step">
<p>Empreinte du contenu relu : <code>{code}</code></p>
<p>☐ Contenu accepté &nbsp; ☐ Accepté après les corrections notées &nbsp; ☐ Refusé</p>
<p>Langues relues : ☐ français &nbsp; ☐ anglais &nbsp; ☐ arabe &nbsp; ☐ darija</p>
<p>Nom, fonction et qualification :<span class="line"></span></p>
<p>Limites d'usage à respecter :<span class="line"></span><span class="line"></span></p>
<p>Date et signature :<span class="line"></span></p>
</div>
</body>
</html>
"""


def main() -> int:
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(render(), encoding="utf-8", newline="\n")
    print(f"{OUTPUT.relative_to(ROOT)} written, content {fingerprint(content())}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
