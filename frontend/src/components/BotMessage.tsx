import { pages } from "../format";
import { useI18n } from "../i18n";
import { ProtocolText } from "./ProtocolText";
import type { AssistanceResponse } from "../types";

export function BotMessage({ response }: { response: AssistanceResponse }) {
  const { t } = useI18n();
  const { status, protocol } = response;
  return (
    <div className="bot-content">
      <div className="chips">
        <span className={`chip chip-${status}`}>{t.status[status]}</span>
        {status !== "technical_failure" && (
          <span className="chip">{t.emergencyType[response.emergency_type]}</span>
        )}
      </div>

      <p dir="auto">{response.user_message}</p>

      {response.clarification_questions.length > 0 && (
        <ul className="questions" dir="auto">
          {response.clarification_questions.map((q) => (
            <li key={q}>{q}</li>
          ))}
        </ul>
      )}

      {protocol && (
        <section className="protocol">
          <h2>
            {t.answer.protocol}: <span lang="fr">{protocol.section_title}</span>
          </h2>
          <ProtocolText text={protocol.text} />
          <p className="source">
            {t.answer.source}: <bdi lang="fr">{protocol.source_title}</bdi>, {t.answer.sheet} {protocol.section_code},{" "}
            {pages(t, protocol.page_start, protocol.page_end)}
          </p>
          <p className="notice" dir="auto">{protocol.notice}</p>
        </section>
      )}

      {status === "classified" && response.protocol_status === "unavailable" && (
        <p className="warning">{t.answer.unavailable}</p>
      )}
      {status === "classified" && response.protocol_status === "not_found" && (
        <p className="warning">{t.answer.notFound}</p>
      )}

      {response.sources.length > 0 && (
        <details className="sources">
          <summary>{t.answer.passages} ({response.sources.length})</summary>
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
