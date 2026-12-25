import { useI18n } from "../i18n";
import { PhoneIcon, PlusIcon } from "./Icons";

/** The Moroccan emergency numbers stay visible on every page. */
export function Topbar({ onNew }: { onNew: (() => void) | null }) {
  const { t } = useI18n();
  return (
    <header className="topbar">
      {onNew ? (
        <button type="button" className="pill new-chat" onClick={onNew} aria-label={t.newConversation}>
          <span className="pill-icon">
            <PlusIcon size={18} />
          </span>
          <span className="new-chat-label">{t.newConversation}</span>
        </button>
      ) : (
        <p className="brand">{t.appName}</p>
      )}
      <div className="pill emergency" role="group" aria-label={t.emergency.label}>
        <span className="pill-icon">
          <PhoneIcon size={18} />
        </span>
        <a href="tel:141">
          <strong>141</strong> {t.emergency.samu}
        </a>
        <a href="tel:15">
          <strong>15</strong> {t.emergency.civilProtection}
        </a>
      </div>
    </header>
  );
}
