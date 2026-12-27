import type { FormEvent, RefObject } from "react";
import { LANGUAGES, useI18n } from "../i18n";
import type { Phase, RequestLanguage } from "../types";
import { MAX_LENGTH } from "../useConversations";
import { Dropdown } from "./Dropdown";
import { ChevronIcon, GlobeIcon, SendIcon } from "./Icons";

interface Props {
  inputRef: RefObject<HTMLTextAreaElement | null>;
  value: string;
  onChange: (value: string) => void;
  onSend: () => void;
  language: RequestLanguage;
  onLanguage: (language: RequestLanguage) => void;
  loading: boolean;
  // Phase of the last answer: decides what the user is invited to write.
  phase: Phase | null;
}

export function Composer({ inputRef, value, onChange, onSend, language, onLanguage, loading, phase }: Props) {
  const { t } = useI18n();
  const languages = [{ value: "auto" as const, label: t.composer.auto }, ...LANGUAGES];

  const invitation =
    phase === "clarification" ? t.composer.answer : phase === "guidance" ? t.composer.change : t.composer.describe;

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    onSend();
  }

  return (
    <div className="composer-area">
      <form className="composer" onSubmit={onSubmit}>
        <div className="composer-inner">
          <textarea
            ref={inputRef}
            // Empty: the placeholder follows the interface. Otherwise the text decides.
            dir={value ? "auto" : undefined}
            rows={2}
            value={value}
            maxLength={MAX_LENGTH}
            aria-label={phase === "clarification" ? t.composer.answerLabel : t.composer.describeLabel}
            placeholder={invitation}
            onChange={(e) => onChange(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault();
                onSend();
              }
            }}
          />
          <div className="composer-row">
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
            {value.length >= MAX_LENGTH * 0.8 && (
              <span className="counter">
                {value.length} / {MAX_LENGTH}
              </span>
            )}
            <button type="submit" className="send" disabled={loading || !value.trim()}>
              <SendIcon size={17} />
              {t.composer.send}
            </button>
          </div>
        </div>
      </form>
      <p className="disclaimer">
        {t.composer.disclaimer}
      </p>
    </div>
  );
}
