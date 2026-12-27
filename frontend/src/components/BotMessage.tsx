import { useState } from "react";
import { lineOf, messageOf, newStepOf, pages } from "../format";
import { useI18n } from "../i18n";
import type { GuidanceResponse, SourceSection, Step, TurnInput } from "../types";
import { ProtocolText } from "./ProtocolText";

interface Props {
  response: GuidanceResponse;
  // Only for the last answer: the buttons of the previous ones are gone.
  onAnswer?: (label: string, input: TurnInput) => void;
}

export function BotMessage({ response, onAnswer }: Props) {
  const { t } = useI18n();
  const { prompt } = response;
  const step = newStepOf(response);
  const message = messageOf(response);
  return (
    <div className="bot-content">
      {message && <p dir="auto">{message}</p>}

      {step && <StepCard step={step} />}

      {prompt?.question && (
        <p className="question" dir="auto">
          {prompt.question}
        </p>
      )}
      {onAnswer && prompt && prompt.choices.length > 0 && (
        <div className="choices">
          {prompt.choices.map((c) => (
            <button
              key={c.id}
              type="button"
              className="choice"
              onClick={() => onAnswer(c.label, { answer: { prompt_id: prompt.id, choice: c.id } })}
            >
              {c.label}
            </button>
          ))}
        </div>
      )}

      {onAnswer && response.events.length > 0 && (
        <div className="choices changes" role="group" aria-label={t.answer.changed}>
          {response.events.map((e) => (
            <button key={e.id} type="button" className="quiet" onClick={() => onAnswer(e.label, { event: e.id })}>
              {e.label}
            </button>
          ))}
        </div>
      )}

      <Sources response={response} />
    </div>
  );
}

function StepCard({ step }: { step: Step }) {
  const { t } = useI18n();
  if (step.instructions.length === 0) return null; // only a question
  return (
    <section className="protocol">
      <Lines lines={step.instructions} french={!step.quotes} lead />
      {step.techniques.map((technique, i) => (
        <details key={i}>
          <summary dir="auto">{technique.title ?? `${t.answer.how}: ${technique.source?.section_title}`}</summary>
          <Lines lines={technique.instructions} french={!technique.title} />
        </details>
      ))}
    </section>
  );
}

const LEVEL_CLASS = ["pt-line", "pt-sub", "pt-sub2"] as const;

/** french: quotes of the source, whatever the language of the page. lead: the first line is the main action. */
function Lines({ lines, french, lead }: { lines: string[]; french?: boolean; lead?: boolean }) {
  return (
    <div className="step-text" {...(french ? { lang: "fr", dir: "ltr" } : { dir: "auto" })}>
      {lines.map((line, i) => {
        const { level, text } = lineOf(line);
        return (
          <p key={i} className={lead && i === 0 ? "step-lead" : LEVEL_CLASS[level]}>
            {text}
          </p>
        );
      })}
    </div>
  );
}

function Source({ source }: { source: SourceSection }) {
  const { t } = useI18n();
  return (
    <p>
      <bdi lang="fr">{source.source_title}</bdi>, {t.answer.sheet} {source.section_code},{" "}
      {pages(t, source.page_start, source.page_end)}
    </p>
  );
}

/** Where the instructions come from. Closed by default, with everything that is not needed to act. */
function Sources({ response }: { response: GuidanceResponse }) {
  const { t } = useI18n();
  const [open, setOpen] = useState(false);
  const { protocol, sources, protocol_status: status } = response;
  const step = newStepOf(response);
  if (!step && !protocol && sources.length === 0) return null;
  return (
    <details className="sources" onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary>{t.answer.source}</summary>
      {step?.quotes && step.quotes.length > 0 && <p>{t.answer.reworded}</p>}
      {step?.quotes?.map(({ source, lines }) => (
        <div key={source.section_code}>
          <Source source={source} />
          <Lines lines={lines} french />
        </div>
      ))}
      {step && !step.quotes?.length && <Source source={step.source} />}
      {!step && protocol && <Source source={protocol} />}
      {/* The notice says that the emergency numbers of the sheet are those of France. */}
      {protocol && <p dir="auto">{protocol.notice}</p>}
      {/* Mounted once visible: ProtocolText measures its content to open on "Conduite à tenir". */}
      {protocol && open && <ProtocolText text={protocol.text} />}
      {step && status === "unavailable" && <p>{t.answer.unavailable}</p>}
      {step && status === "not_found" && <p>{t.answer.notFound}</p>}
      {sources.length > 0 && (
        <>
          <p>{t.answer.passages}</p>
          <ul>
            {sources.map((s, i) => (
              <li key={i}>
                <bdi lang="fr">
                  {s.source_title}
                  {s.section_title ? ` - ${s.section_title}` : ""}
                </bdi>
                , {pages(t, s.page_start, s.page_end)}
              </li>
            ))}
          </ul>
        </>
      )}
    </details>
  );
}
