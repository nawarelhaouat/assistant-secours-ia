import { useState } from "react";
import { pages, quotedLine, statusOf } from "../format";
import { useI18n } from "../i18n";
import type { GuidanceResponse, Protocol, SourceSection, Step, TurnInput } from "../types";
import { ProtocolText } from "./ProtocolText";

interface Props {
  response: GuidanceResponse;
  // Only for the last answer: the buttons of the previous ones are gone.
  onAnswer?: (label: string, input: TurnInput) => void;
}

export function BotMessage({ response, onAnswer }: Props) {
  const { t } = useI18n();
  const { step, prompt, protocol } = response;
  const status = statusOf(response);
  return (
    <div className="bot-content">
      <div className="chips">
        <span className={`chip chip-${status}`}>{t.status[status]}</span>
        {response.phase !== "stopped" && <span className="chip">{t.emergencyType[response.emergency_type]}</span>}
      </div>

      <p dir="auto">{response.user_message}</p>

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
        <div className="changes">
          <p>{t.answer.changed}</p>
          <div className="choices">
            {response.events.map((e) => (
              <button key={e.id} type="button" className="quiet" onClick={() => onAnswer(e.label, { event: e.id })}>
                {e.label}
              </button>
            ))}
          </div>
        </div>
      )}

      {protocol && <FullSheet protocol={protocol} />}
      {step && response.protocol_status === "unavailable" && <p className="notice">{t.answer.unavailable}</p>}
      {step && response.protocol_status === "not_found" && <p className="notice">{t.answer.notFound}</p>}

      {response.sources.length > 0 && (
        <details className="sources">
          <summary>
            {t.answer.passages} ({response.sources.length})
          </summary>
          <ul>
            {response.sources.map((s, i) => (
              <li key={i}>
                <bdi lang="fr">
                  {s.source_title}
                  {s.section_title ? ` - ${s.section_title}` : ""}
                </bdi>
                , {pages(t, s.page_start, s.page_end)}{" "}
                <span className="score">
                  {t.answer.score} {s.score.toFixed(3)}
                </span>
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}

function StepCard({ step }: { step: Step }) {
  const { t } = useI18n();
  return (
    <section className="protocol">
      <h2>
        {t.answer.step} {step.number}: <bdi>{step.title}</bdi>
      </h2>
      {step.instructions.length > 0 && (
        <>
          <Quote lines={step.instructions} />
          {step.techniques.map((technique) => (
            <details key={technique.source.section_code}>
              <summary>
                {t.answer.how}: <bdi lang="fr">{technique.source.section_title}</bdi>
              </summary>
              <Quote lines={technique.instructions} />
              <Source source={technique.source} />
            </details>
          ))}
          <Source source={step.source} />
          <p className="source">{t.answer.quoted}</p>
        </>
      )}
    </section>
  );
}

const LEVEL_CLASS = ["pt-bullet", "pt-sub", "pt-sub2"] as const;

/** Quoted word for word: only the bullet marks are replaced by the layout. */
function Quote({ lines }: { lines: string[] }) {
  return (
    <div className="step-text" lang="fr" dir="ltr">
      {lines.map((line, i) => {
        const { level, text } = quotedLine(line);
        return (
          <p key={i} className={LEVEL_CLASS[level]}>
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
    <p className="source">
      {t.answer.source}: <bdi lang="fr">{source.source_title}</bdi>, {t.answer.sheet} {source.section_code},{" "}
      {pages(t, source.page_start, source.page_end)}
    </p>
  );
}

function FullSheet({ protocol }: { protocol: Protocol }) {
  const { t } = useI18n();
  const [open, setOpen] = useState(false);
  return (
    <section className="protocol">
      <details className="full-sheet" onToggle={(e) => setOpen(e.currentTarget.open)}>
        <summary>
          {t.answer.full}: <bdi lang="fr">{protocol.section_title}</bdi>
        </summary>
        {/* Mounted once visible: ProtocolText measures its content to open on "Conduite à tenir". */}
        {open && <ProtocolText text={protocol.text} />}
      </details>
      <Source source={protocol} />
      <p className="notice" dir="auto">
        {protocol.notice}
      </p>
    </section>
  );
}
