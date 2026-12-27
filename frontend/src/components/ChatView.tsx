import { useEffect, useLayoutEffect, useRef, useState } from "react";
import orbSmall from "../assets/orb-small.webp";
import { responseText, time } from "../format";
import { type InterfaceLanguage, LANGUAGES, useI18n } from "../i18n";
import { readAloud, stopReading, useAutoRead, useReader } from "../reader";
import type { Conversation, GuidanceResponse, TurnInput } from "../types";
import { BotMessage } from "./BotMessage";
import { CheckIcon, CopyIcon, RetryIcon, SpeakerIcon, StopIcon } from "./Icons";
import { ReportButton } from "./ReportDialog";

interface Props {
  conversation: Conversation;
  loading: boolean;
  /** The user moves through the conversation (not the scrolling done by the page itself). */
  onScroll: () => void;
  onRetry: () => void;
  onAnswer: (label: string, input: TurnInput) => void;
}

export function ChatView({ conversation, loading, onScroll, onRetry, onAnswer }: Props) {
  const { t, dates, language } = useI18n();
  const [autoRead, toggleAutoRead] = useAutoRead();
  const { messages } = conversation;
  const last = messages.at(-1);
  const scrollerRef = useRef<HTMLDivElement>(null);
  const lastRef = useRef<HTMLDivElement>(null);
  const opened = useRef(false);
  // True while the page scrolls by itself.
  const automatic = useRef(false);
  const height = useRef(0);

  // A new answer is shown from its first line (protocols are long); anything else scrolls to the end.
  useLayoutEffect(() => {
    const scroller = scrollerRef.current;
    if (!scroller) return;
    const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const top = last?.role === "bot" && !loading ? (lastRef.current?.offsetTop ?? 0) - 24 : scroller.scrollHeight;
    automatic.current = true;
    scroller.scrollTo({ top, behavior: opened.current && !reduced ? "smooth" : "instant" });
    opened.current = true;
  }, [last?.id, last?.role, loading]);

  // The message box grew over the end of the conversation: keep the end visible.
  useEffect(() => {
    const scroller = scrollerRef.current;
    if (!scroller) return;
    const observer = new ResizeObserver(() => {
      const before = height.current;
      height.current = scroller.clientHeight;
      if (height.current < before && scroller.scrollTop + before >= scroller.scrollHeight - 2) {
        automatic.current = true;
        scroller.scrollTop = scroller.scrollHeight;
      }
    });
    observer.observe(scroller);
    return () => observer.disconnect();
  }, []);

  const byHand = () => {
    automatic.current = false;
  };

  function onScrolled() {
    // A change of height (draft erased, keyboard closed) can also move the conversation.
    if (!automatic.current && scrollerRef.current?.clientHeight === height.current) onScroll();
  }

  // Only an answer that arrives while the conversation is open, not the one found when opening it.
  const known = useRef(last?.id);
  useEffect(() => {
    if (!last || last.id === known.current) return;
    known.current = last.id;
    if (last.role === "bot" && autoRead) void readAloud(last.id, last.response, last.language ?? language);
  }, [last, autoRead, language]);

  // The old answer is outdated as soon as something new is sent.
  useEffect(() => {
    if (loading) stopReading();
  }, [loading]);
  useEffect(() => stopReading, []);

  return (
    <div
      className="chat"
      ref={scrollerRef}
      onScroll={onScrolled}
      onScrollEnd={byHand}
      onWheel={byHand}
      onTouchMove={byHand}
      onPointerDown={byHand}
    >
      <div className="chat-column" role="log" aria-label={t.nav.conversation}>
        {messages.map((m) => (
          <div key={m.id} ref={m === last ? lastRef : undefined} className={`message ${m.role}`}>
            {m.role === "user" && (
              <>
                <p className="bubble" dir="auto">
                  {m.text}
                </p>
                <span className="meta">
                  {time(m.at, dates)}
                </span>
              </>
            )}
            {m.role === "bot" && (
              <>
                <Avatar />
                <div className="bot-body">
                  <BotMessage response={m.response} onAnswer={m === last && !loading ? onAnswer : undefined} />
                  <ReportButton response={m.response} last={m === last && !loading} />
                  <div className="meta bot-meta">
                    <span>{time(m.at, dates)}</span>
                    {m === last && (
                      <button type="button" className="auto-read" aria-pressed={autoRead} onClick={toggleAutoRead}>
                        {t.reading.auto}
                      </button>
                    )}
                    <ReadButton id={m.id} response={m.response} language={m.language ?? language} />
                    <CopyButton response={m.response} />
                  </div>
                  <MissingVoice id={m.id} />
                </div>
              </>
            )}
            {m.role === "error" && (
              <>
                <p>
                  {t.chat.errors[m.code] ?? t.chat.errors.unexpected}
                  {m.detail && <bdi> ({m.detail})</bdi>}
                </p>
                {m === last && !loading && m.code !== "expired" && <RetryButton onRetry={onRetry} />}
              </>
            )}
          </div>
        ))}

        {last?.role === "user" && !loading && (
          <div className="message error">
            <p>{t.chat.interrupted}</p>
            <RetryButton onRetry={onRetry} />
          </div>
        )}

        {loading && (
          <div className="message bot loading" role="status">
            <Avatar />
            <span className="spinner" aria-hidden="true" />
            {t.chat.loading}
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
  const { t } = useI18n();
  return (
    <button type="button" className="quiet" onClick={onRetry}>
      <RetryIcon size={16} />
      {t.chat.retry}
    </button>
  );
}

function ReadButton({ id, response, language }: { id: string; response: GuidanceResponse; language: InterfaceLanguage }) {
  const { t } = useI18n();
  const reading = useReader().reading === id;
  const label = reading ? t.reading.stop : t.reading.listen;
  return (
    <button
      type="button"
      className="icon-button"
      aria-label={label}
      title={label}
      onClick={() => (reading ? stopReading() : void readAloud(id, response, language))}
    >
      {reading ? <StopIcon size={18} /> : <SpeakerIcon size={18} />}
    </button>
  );
}

function MissingVoice({ id }: { id: string }) {
  const { t } = useI18n();
  const { incomplete } = useReader();
  if (incomplete?.id !== id) return null;
  const names = LANGUAGES.filter((l) => incomplete.languages.includes(l.value)).map((l) => l.label);
  return (
    <p className="notice" role="status">
      {t.reading.noVoice.replace("{languages}", names.join(", "))}
    </p>
  );
}

function CopyButton({ response }: { response: GuidanceResponse }) {
  const { t } = useI18n();
  const [copied, setCopied] = useState(false);
  useEffect(() => {
    if (!copied) return;
    const timer = setTimeout(() => setCopied(false), 2000);
    return () => clearTimeout(timer);
  }, [copied]);

  // The clipboard only exists on https and localhost.
  if (!navigator.clipboard) return null;
  const label = copied ? t.chat.copied : t.chat.copy;
  return (
    <button
      type="button"
      className="icon-button"
      aria-label={label}
      title={label}
      onClick={() => navigator.clipboard.writeText(responseText(response, t)).then(() => setCopied(true), () => {})}
    >
      {copied ? <CheckIcon size={18} /> : <CopyIcon size={18} />}
    </button>
  );
}
