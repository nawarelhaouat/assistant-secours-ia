import { type FormEvent, type RefObject, useState } from "react";
import { useDictation } from "../dictation";
import { LANGUAGES, useI18n } from "../i18n";
import type { Phase, RequestLanguage } from "../types";
import { MAX_LENGTH } from "../useConversations";
import { Dropdown } from "./Dropdown";
import { ChevronIcon, GlobeIcon, MicIcon, SendIcon, StopIcon } from "./Icons";

interface Props {
  inputRef: RefObject<HTMLTextAreaElement | null>;
  value: string;
  onChange: (value: string) => void;
  /** Text of a recording, to add to what is already written. */
  onDictated: (text: string) => void;
  onSend: () => void;
  language: RequestLanguage;
  onLanguage: (language: RequestLanguage) => void;
  loading: boolean;
  // Phase of the last answer: decides what the user is invited to write.
  phase: Phase | null;
  /** Reduced to one line, to leave the room to the conversation. */
  compact: boolean;
  onExpand: () => void;
}

export function Composer({
  inputRef,
  value,
  onChange,
  onDictated,
  onSend,
  language,
  onLanguage,
  loading,
  phase,
  compact,
  onExpand,
}: Props) {
  const { t } = useI18n();
  const languages = [{ value: "auto" as const, label: t.composer.auto }, ...LANGUAGES];

  // True from a dictated text until it is sent or erased.
  const [dictated, setDictated] = useState(false);
  const dictation = useDictation(language, (text) => {
    onDictated(text);
    setDictated(true);
    onExpand();
    inputRef.current?.focus();
  });
  const recording = dictation.state === "recording";
  const busy = dictation.state !== "idle";
  // A recording, or the reason why it failed, stays in full view.
  const small = compact && !busy && !dictation.error;

  const invitation =
    phase === "clarification" ? t.composer.answer : phase === "guidance" ? t.composer.change : t.composer.describe;

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    submit();
  }

  function submit() {
    // Otherwise the end of the recording would land in the next message.
    if (busy) return;
    onSend();
    if (!loading) setDictated(false);
  }

  return (
    <div className="composer-area">
      <form className={`composer${small ? " compact" : ""}`} onSubmit={onSubmit}>
        <div className="composer-inner">
          <textarea
            ref={inputRef}
            // Empty: the placeholder follows the interface. Otherwise the text decides.
            dir={value ? "auto" : undefined}
            rows={small ? 1 : 2}
            value={value}
            maxLength={MAX_LENGTH}
            aria-label={
              phase === "clarification"
                ? t.composer.answerLabel
                : phase === "guidance"
                  ? t.composer.messageLabel
                  : t.composer.describeLabel
            }
            placeholder={invitation}
            onFocus={onExpand}
            onClick={onExpand}
            onChange={(e) => {
              onChange(e.target.value);
              onExpand();
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault();
                submit();
              }
            }}
          />
          <div className="composer-row">
            {!small && (
              <Dropdown
                className="message-language"
                buttonClassName="language"
                label={t.composer.messageLanguage}
                value={language}
                options={languages}
                onChange={onLanguage}
              >
                <GlobeIcon size={17} />
                <span>{languages.find((o) => o.value === language)?.label}</span>
                <ChevronIcon size={15} />
              </Dropdown>
            )}
            {!small && value.length >= MAX_LENGTH * 0.8 && (
              <span className="counter">
                {value.length} / {MAX_LENGTH}
              </span>
            )}
            <button
              type="button"
              className={`mic${recording ? " recording" : ""}`}
              aria-label={recording ? t.voice.stop : t.voice.dictate}
              title={recording ? t.voice.stop : t.voice.dictate}
              disabled={busy && !recording}
              onClick={recording ? dictation.stop : dictation.start}
            >
              {recording ? <StopIcon size={19} /> : busy ? <span className="spinner" aria-hidden="true" /> : <MicIcon size={19} />}
              {recording && <span className="mic-time">{`0:${String(dictation.seconds).padStart(2, "0")}`}</span>}
            </button>
            <button type="submit" className="send" disabled={loading || busy || !value.trim()}>
              <SendIcon size={17} />
              <span className="send-label">{t.composer.send}</span>
            </button>
          </div>
          <p className={`voice-status${dictation.error ? " error" : ""}`} role="status">
            {dictation.state === "transcribing"
              ? t.voice.transcribing
              : dictation.error
                ? t.voice.errors[dictation.error]
                : dictated && value && !busy
                  ? t.voice.check
                  : ""}
          </p>
        </div>
      </form>
    </div>
  );
}
