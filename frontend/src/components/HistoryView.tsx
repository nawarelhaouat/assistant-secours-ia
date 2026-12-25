import { useState } from "react";
import orb from "../assets/orb.webp";
import { dayAndTime } from "../format";
import { EMERGENCY_LABELS, STATUS_LABELS } from "../labels";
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

function summary(c: Conversation, waiting: boolean): { label: string; tone: string } | null {
  if (waiting) return { label: "Analyse en cours", tone: "pending" };
  const last = c.messages.findLast((m) => m.role === "bot");
  if (!last) return null;
  const { status, emergency_type } = last.response;
  const label = status === "classified" ? EMERGENCY_LABELS[emergency_type] : STATUS_LABELS[status];
  return { label: label ?? status, tone: status };
}

export function HistoryView({ conversations, activeId, pending, onOpen, onNew, onRemove, onClear }: Props) {
  const [confirming, setConfirming] = useState(false);
  const sorted = [...conversations].sort((a, b) => b.updatedAt - a.updatedAt);

  if (sorted.length === 0) {
    return (
      <div className="page empty">
        <img src={orb} alt="" width={140} height={140} />
        <h1>Aucune conversation</h1>
        <p>Vos échanges apparaîtront ici tant que cet onglet reste ouvert.</p>
        <button type="button" className="pill" onClick={onNew}>
          <span className="pill-icon">
            <PlusIcon size={18} />
          </span>
          Commencer
        </button>
      </div>
    );
  }

  return (
    <div className="page">
      <div className="page-column">
        <div className="page-head">
          <div>
            <h1>Historique</h1>
            <p>Conservé dans cet onglet, effacé à sa fermeture.</p>
          </div>
          {confirming ? (
            <div className="confirm">
              <button type="button" className="quiet" onClick={() => setConfirming(false)}>
                Annuler
              </button>
              <button type="button" className="quiet danger" onClick={onClear}>
                Confirmer
              </button>
            </div>
          ) : (
            <button type="button" className="quiet" onClick={() => setConfirming(true)}>
              <TrashIcon size={16} />
              Tout effacer
            </button>
          )}
        </div>

        <ul className="history">
          {sorted.map((c) => {
            const first = c.messages.find((m) => m.role === "user");
            const title = first?.text ?? "Conversation";
            const info = summary(c, pending.has(c.id));
            return (
              <li key={c.id} className={c.id === activeId ? "current" : undefined}>
                <button type="button" className="history-open" onClick={() => onOpen(c.id)}>
                  <span className="history-title" dir="auto">
                    {title}
                  </span>
                  <span className="history-info">
                    {info && <span className={`chip chip-${info.tone}`}>{info.label}</span>}
                    {dayAndTime(c.updatedAt)}
                  </span>
                </button>
                <button
                  type="button"
                  className="icon-button"
                  aria-label={`Supprimer la conversation : ${title}`}
                  title="Supprimer"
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
