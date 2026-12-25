import type { FormEvent, RefObject } from "react";
import { LANGUAGE_OPTIONS } from "../labels";
import type { RequestLanguage } from "../types";
import { MAX_LENGTH } from "../useConversations";
import { GlobeIcon, SendIcon } from "./Icons";

interface Props {
  inputRef: RefObject<HTMLTextAreaElement | null>;
  value: string;
  onChange: (value: string) => void;
  onSend: () => void;
  language: RequestLanguage;
  onLanguage: (language: RequestLanguage) => void;
  loading: boolean;
  answering: boolean;
}

export function Composer({ inputRef, value, onChange, onSend, language, onLanguage, loading, answering }: Props) {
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
            dir="auto"
            rows={2}
            value={value}
            maxLength={MAX_LENGTH}
            aria-label={answering ? "Votre réponse" : "Description de la situation"}
            placeholder={answering ? "Répondez à la question ci-dessus…" : "Décrivez la situation…"}
            onChange={(e) => onChange(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault();
                onSend();
              }
            }}
          />
          <div className="composer-row">
            <label className="language">
              <GlobeIcon size={17} />
              <select
                aria-label="Langue du message"
                value={language}
                onChange={(e) => onLanguage(e.target.value as RequestLanguage)}
              >
                {LANGUAGE_OPTIONS.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
            </label>
            {value.length >= MAX_LENGTH * 0.8 && (
              <span className="counter">
                {value.length} / {MAX_LENGTH}
              </span>
            )}
            <button type="submit" className="send" disabled={loading || !value.trim()}>
              <SendIcon size={17} />
              Envoyer
            </button>
          </div>
        </div>
      </form>
      <p className="disclaimer">
        Urgence réelle : appelez d'abord les secours. Prototype académique ENSA, non validé médicalement.
      </p>
    </div>
  );
}
