import { PhoneIcon, PlusIcon } from "./Icons";

/** The Moroccan emergency numbers stay visible on every page. */
export function Topbar({ onNew }: { onNew: (() => void) | null }) {
  return (
    <header className="topbar">
      {onNew ? (
        <button type="button" className="pill new-chat" onClick={onNew} aria-label="Nouvelle conversation">
          <span className="pill-icon">
            <PlusIcon size={18} />
          </span>
          <span className="new-chat-label">Nouvelle conversation</span>
        </button>
      ) : (
        <p className="brand">Assistant Secours IA</p>
      )}
      <div className="pill emergency" role="group" aria-label="Numéros d'urgence au Maroc">
        <span className="pill-icon">
          <PhoneIcon size={18} />
        </span>
        <a href="tel:141">
          <strong>141</strong> SAMU
        </a>
        <a href="tel:15">
          <strong>15</strong> Protection civile
        </a>
      </div>
    </header>
  );
}
