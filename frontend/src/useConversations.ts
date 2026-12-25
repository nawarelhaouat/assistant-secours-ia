import { useCallback, useEffect, useState } from "react";
import { ApiError, assist } from "./api";
import type { InterfaceLanguage } from "./i18n";
import { loadState, saveState } from "./storage";
import type { Conversation, Message, RequestLanguage } from "./types";

// Same limit as MAX_MESSAGE_LENGTH in the API (.env.example).
export const MAX_LENGTH = 1000;

// crypto.randomUUID is missing when the page is opened over plain http on a LAN address.
const newId = () => `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;

/** responseLanguage: the interface language, used by the API for its answers. */
export function useConversations(responseLanguage: InterfaceLanguage) {
  const [state, setState] = useState(loadState);
  // Conversations waiting for an answer. Not saved: a reload cancels the request.
  const [pending, setPending] = useState<ReadonlySet<string>>(new Set());

  useEffect(() => saveState(state), [state]);

  const active = state.conversations.find((c) => c.id === state.activeId) ?? null;

  const update = useCallback((id: string, change: (c: Conversation) => Conversation) => {
    setState((prev) => ({
      ...prev,
      conversations: prev.conversations.map((c) => (c.id === id ? change(c) : c)),
    }));
  }, []);

  // The answer goes to the conversation that asked, even if another one is open by then.
  const request = useCallback(
    async (id: string, payload: string, language: RequestLanguage) => {
      setPending((prev) => new Set(prev).add(id));
      let message: Message;
      let context: string | null | undefined;
      try {
        const response = await assist(payload, language, responseLanguage);
        message = { id: newId(), at: Date.now(), role: "bot", response };
        context = response.status === "clarification_required" ? payload : null;
      } catch (err) {
        const { code, detail } = err instanceof ApiError ? err : { code: "unexpected" as const, detail: undefined };
        message = { id: newId(), at: Date.now(), role: "error", code, detail };
      }
      update(id, (c) => ({
        ...c,
        updatedAt: message.at,
        messages: [...c.messages, message],
        context: context === undefined ? c.context : context,
      }));
      setPending((prev) => {
        const next = new Set(prev);
        next.delete(id);
        return next;
      });
    },
    [responseLanguage, update],
  );

  const send = useCallback(
    (text: string, language: RequestLanguage) => {
      const trimmed = text.trim();
      if (!trimmed || (active && pending.has(active.id))) return;
      const context = active?.context ?? null;
      const combined = context !== null;
      const payload = (combined ? `${context}\n${trimmed}` : trimmed).slice(-MAX_LENGTH);
      const now = Date.now();
      const message: Message = { id: newId(), at: now, role: "user", text: trimmed, combined, payload };
      const id = active?.id ?? newId();
      if (active) {
        update(id, (c) => ({ ...c, updatedAt: now, messages: [...c.messages, message] }));
      } else {
        const created: Conversation = { id, createdAt: now, updatedAt: now, messages: [message], context: null };
        setState((prev) => ({ conversations: [created, ...prev.conversations], activeId: id }));
      }
      void request(id, payload, language);
    },
    [active, pending, request, update],
  );

  /** Sends the last user message again after an error or a reload during the analysis. */
  const retry = useCallback(
    (language: RequestLanguage) => {
      if (!active || pending.has(active.id)) return;
      const last = active.messages.findLast((m) => m.role === "user");
      if (!last) return;
      update(active.id, (c) => ({ ...c, messages: c.messages.filter((m, i) => m.role !== "error" || i < c.messages.length - 1) }));
      void request(active.id, last.payload, language);
    },
    [active, pending, request, update],
  );

  const open = useCallback((id: string | null) => setState((prev) => ({ ...prev, activeId: id })), []);

  const remove = useCallback((id: string) => {
    setState((prev) => ({
      conversations: prev.conversations.filter((c) => c.id !== id),
      activeId: prev.activeId === id ? null : prev.activeId,
    }));
  }, []);

  const clear = useCallback(() => setState({ conversations: [], activeId: null }), []);

  return { conversations: state.conversations, active, pending, send, retry, open, remove, clear };
}
