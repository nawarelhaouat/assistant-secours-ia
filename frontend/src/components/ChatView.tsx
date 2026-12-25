import { useEffect, useLayoutEffect, useRef, useState } from "react";
import orbSmall from "../assets/orb-small.webp";
import { responseText, time } from "../format";
import type { AssistanceResponse, Conversation } from "../types";
import { BotMessage } from "./BotMessage";
import { CheckIcon, CopyIcon, RetryIcon } from "./Icons";

interface Props {
  conversation: Conversation;
  loading: boolean;
  onRetry: () => void;
}

export function ChatView({ conversation, loading, onRetry }: Props) {
  const { messages } = conversation;
  const last = messages.at(-1);
  const scrollerRef = useRef<HTMLDivElement>(null);
  const lastRef = useRef<HTMLDivElement>(null);
  const opened = useRef(false);

  // A new answer is shown from its first line (protocols are long); anything else scrolls to the end.
  useLayoutEffect(() => {
    const scroller = scrollerRef.current;
    if (!scroller) return;
    const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const top = last?.role === "bot" && !loading ? (lastRef.current?.offsetTop ?? 0) - 24 : scroller.scrollHeight;
    scroller.scrollTo({ top, behavior: opened.current && !reduced ? "smooth" : "instant" });
    opened.current = true;
  }, [last?.id, last?.role, loading]);

  return (
    <div className="chat" ref={scrollerRef}>
      <div className="chat-column" role="log" aria-label="Conversation">
        {messages.map((m) => (
          <div key={m.id} ref={m === last ? lastRef : undefined} className={`message ${m.role}`}>
            {m.role === "user" && (
              <>
                <p className="bubble" dir="auto">
                  {m.text}
                </p>
                <span className="meta">
                  {m.combined && "Envoyé avec votre description précédente · "}
                  {time(m.at)}
                </span>
              </>
            )}
            {m.role === "bot" && (
              <>
                <Avatar />
                <div className="bot-body">
                  <BotMessage response={m.response} />
                  <div className="meta bot-meta">
                    <span>{time(m.at)}</span>
                    <CopyButton response={m.response} />
                  </div>
                </div>
              </>
            )}
            {m.role === "error" && (
              <>
                <p>{m.text}</p>
                {m === last && !loading && <RetryButton onRetry={onRetry} />}
              </>
            )}
          </div>
        ))}

        {last?.role === "user" && !loading && (
          <div className="message error">
            <p>L'analyse a été interrompue avant la réponse.</p>
            <RetryButton onRetry={onRetry} />
          </div>
        )}

        {loading && (
          <div className="message bot loading" role="status">
            <Avatar />
            <span className="spinner" aria-hidden="true" />
            Analyse en cours (environ 25 s sur CPU)…
          </div>
        )}
      </div>
    </div>
  );
}

function Avatar() {
  return <img className="avatar" src={orbSmall} alt="" width={44} height={44} />;
}

function RetryButton({ onRetry }: { onRetry: () => void }) {
  return (
    <button type="button" className="quiet" onClick={onRetry}>
      <RetryIcon size={16} />
      Réessayer
    </button>
  );
}

function CopyButton({ response }: { response: AssistanceResponse }) {
  const [copied, setCopied] = useState(false);
  useEffect(() => {
    if (!copied) return;
    const timer = setTimeout(() => setCopied(false), 2000);
    return () => clearTimeout(timer);
  }, [copied]);

  // The clipboard only exists on https and localhost.
  if (!navigator.clipboard) return null;
  return (
    <button
      type="button"
      className="icon-button"
      aria-label={copied ? "Réponse copiée" : "Copier la réponse"}
      title={copied ? "Réponse copiée" : "Copier la réponse"}
      onClick={() => navigator.clipboard.writeText(responseText(response)).then(() => setCopied(true), () => {})}
    >
      {copied ? <CheckIcon size={18} /> : <CopyIcon size={18} />}
    </button>
  );
}
