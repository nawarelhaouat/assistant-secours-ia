import { useState } from "react";
import orb from "../assets/orb.webp";
import { dayAndTime, statusOf } from "../format";
import { type Texts, useI18n } from "../i18n";
import type { Conversation } from "../types";
import { PlusIcon, TrashIcon } from "./Icons";

interface Props {
  conversations: Conversation[];
  activeId: string | null;
  pending: ReadonlySet<string>;
  onOpen: (id: string) => void;
  onNew: () => void;
  onRemove: (id: string) => void;
  onClear: () => void;
}

function summary(c: Conversation, waiting: boolean, t: Texts): { label: string; tone: string } | null {
  if (waiting) return { label: t.history.pending, tone: "pending" };
  const last = c.messages.findLast((m) => m.role === "bot");
  if (!last) return null;
  const status = statusOf(last.response);
  return { label: status === "classified" ? t.emergencyType[last.response.emergency_type] : t.status[status], tone: status };
}

export function HistoryView({ conversations, activeId, pending, onOpen, onNew, onRemove, onClear }: Props) {
  const { t, dates } = useI18n();
  const [confirming, setConfirming] = useState(false);
  const sorted = [...conversations].sort((a, b) => b.updatedAt - a.updatedAt);

  if (sorted.length === 0) {
    return (
      <div className="page empty">
        <img src={orb} alt="" width={140} height={140} />
        <h1>{t.history.empty}</h1>
        <p>{t.history.emptyHint}</p>
        <button type="button" className="pill" onClick={onNew}>
          <span className="pill-icon">
            <PlusIcon size={18} />
          </span>
          {t.history.start}
        </button>
      </div>
    );
  }

  return (
    <div className="page">
      <div className="page-column">
        <div className="page-head">
          <div>
            <h1>{t.history.title}</h1>
            <p>{t.history.subtitle}</p>
          </div>
          {confirming ? (
            <div className="confirm">
              <button type="button" className="quiet" onClick={() => setConfirming(false)}>
                {t.history.cancel}
              </button>
              <button type="button" className="quiet danger" onClick={onClear}>
                {t.history.confirm}
              </button>
            </div>
          ) : (
            <button type="button" className="quiet" onClick={() => setConfirming(true)}>
              <TrashIcon size={16} />
              {t.history.clear}
            </button>
          )}
        </div>

        <ul className="history">
          {sorted.map((c) => {
            const first = c.messages.find((m) => m.role === "user");
            const title = first?.text ?? t.nav.conversation;
            const info = summary(c, pending.has(c.id), t);
            return (
              <li key={c.id} className={c.id === activeId ? "current" : undefined}>
                <button type="button" className="history-open" onClick={() => onOpen(c.id)}>
                  <span className="history-title" dir="auto">
                    {title}
                  </span>
                  <span className="history-info">
                    {info && <span className={`chip chip-${info.tone}`}>{info.label}</span>}
                    {dayAndTime(c.updatedAt, t, dates)}
                  </span>
                </button>
                <button
                  type="button"
                  className="icon-button"
                  aria-label={`${t.history.remove}: ${title}`}
                  title={t.history.remove}
                  onClick={() => onRemove(c.id)}
                >
                  <TrashIcon size={18} />
                </button>
              </li>
            );
          })}
        </ul>
      </div>
    </div>
  );
}
