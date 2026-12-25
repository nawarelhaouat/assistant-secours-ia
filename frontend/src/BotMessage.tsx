import { EMERGENCY_LABELS, STATUS_LABELS } from "./labels";
import { ProtocolText } from "./ProtocolText";
import type { AssistanceResponse } from "./types";

function pages(start: number, end: number): string {
  return start === end ? `p. ${start}` : `p. ${start}-${end}`;
}

export function BotMessage({ response }: { response: AssistanceResponse }) {
  const { status, protocol } = response;
  return (
    <div className="bot-content">
      <div className="chips">
        <span className={`chip chip-${status}`}>{STATUS_LABELS[status] ?? status}</span>
        {status !== "technical_failure" && (
          <span className="chip">{EMERGENCY_LABELS[response.emergency_type] ?? response.emergency_type}</span>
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
          <h3>Protocole : {protocol.section_title}</h3>
          <ProtocolText text={protocol.text} />
          <p className="source">
            Source : {protocol.source_title}, fiche {protocol.section_code},{" "}
            {pages(protocol.page_start, protocol.page_end)}
          </p>
          <p className="notice">{protocol.notice}</p>
        </section>
      )}

      {status === "classified" && response.protocol_status === "unavailable" && (
        <p className="warning">La base de protocoles est indisponible pour le moment (Qdrant ou modèle d'embedding).</p>
      )}
      {status === "classified" && response.protocol_status === "not_found" && (
        <p className="warning">Aucune fiche de protocole indexée pour cette situation.</p>
      )}

      {response.sources.length > 0 && (
        <details className="sources">
          <summary>Passages consultés ({response.sources.length})</summary>
          <ul>
            {response.sources.map((s, i) => (
              <li key={i}>
                {s.source_title}
                {s.section_title ? ` - ${s.section_title}` : ""}, {pages(s.page_start, s.page_end)}{" "}
                <span className="score">score {s.score.toFixed(3)}</span>
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}
