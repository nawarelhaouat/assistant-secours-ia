import { useState } from "react";
import { currentStepOf, lineOf, messageOf, newStepOf, pages, sourceDetails } from "../format";
import { useI18n } from "../i18n";
import type { GuidanceResponse, Reply, SourceSection, Step, TurnInput } from "../types";
import { SparkleIcon } from "./Icons";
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
  const current = currentStepOf(response);
  const message = messageOf(response);
  return (
    <div className="bot-content">
      {response.lead && <p dir="auto">{response.lead}</p>}
      {message && <p dir="auto">{message}</p>}

      {response.reply && <ReplyCard reply={response.reply} />}

      {step && <StepCard step={step} />}

      {/* The buttons below are about this step, not about the answer above. */}
      {onAnswer && current && (
        <details className="current-step">
          <summary>
            <span>{t.answer.currentStep}</span>{" "}
            <strong dir="auto">{current.title}</strong>
          </summary>
          <StepCard step={current} />
        </details>
      )}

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

      {/* While something is asked, only its answers are offered. The changes wait behind one line. */}
      {onAnswer &&
        response.events.length > 0 &&
        (prompt ? (
          <details className="changes">
            <summary>{t.answer.changed}</summary>
            <Changes response={response} onAnswer={onAnswer} />
          </details>
        ) : (
          <Changes response={response} onAnswer={onAnswer} />
        ))}

      <Sources response={response} />
    </div>
  );
}

function Changes({ response, onAnswer }: Required<Props>) {
  const { t } = useI18n();
  return (
    <div className="choices" role="group" aria-label={t.answer.changed}>
      {response.events.map((e) => (
        <button key={e.id} type="button" className="quiet change" onClick={() => onAnswer(e.label, { event: e.id })}>
          {e.label}
        </button>
      ))}
    </div>
  );
}

function ReplyCard({ reply }: { reply: Reply }) {
  const { t } = useI18n();
  return (
    <section className="protocol">
      <Lines lines={reply.lines} />
      {reply.reworded && (
        <p className="by-model">
          <SparkleIcon size={16} />
          {t.answer.byModel}
        </p>
      )}
      {reply.reminder && (
        <p className="reminder" dir="auto">
          {reply.reminder}
        </p>
      )}
    </section>
  );
}

function StepCard({ step }: { step: Step }) {
  const { t } = useI18n();
  if (step.instructions.length === 0) return null; // only a question
  return (
    <section className="protocol">
      <Lines lines={step.instructions} french={!step.quotes} lead />
      {step.techniques.map((technique, i) => (
        <details key={i} open={technique.open}>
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
      <bdi lang="fr">{source.source_title}</bdi>, {sourceDetails(t, source)}
    </p>
  );
}

/** Where the instructions come from. Closed by default, with everything that is not needed to act. */
function Sources({ response }: { response: GuidanceResponse }) {
  const { t } = useI18n();
  const [open, setOpen] = useState(false);
  const { protocol, sources, protocol_status: status } = response;
  const step = newStepOf(response);
  const quotes = response.reply?.sources ?? step?.quotes ?? [];
  if (!step && !protocol && sources.length === 0 && quotes.length === 0) return null;
  return (
    <details className="sources" onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary>{t.answer.source}</summary>
      {quotes.length > 0 && <p>{response.reply?.reworded ? t.answer.explained : t.answer.reworded}</p>}
      {quotes.map(({ source, lines }, i) => (
        <div key={i}>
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
