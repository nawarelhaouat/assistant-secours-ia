import type { Conversation } from "./types";

// MVP storage: sessionStorage survives a reload and is cleared when the tab is
// closed. These two functions are the only place to change once conversations
// are saved per user in a database.

const KEY = "secours:conversations:v1";

export interface SavedState {
  conversations: Conversation[];
  activeId: string | null;
}

export function loadState(): SavedState {
  try {
    const saved = JSON.parse(sessionStorage.getItem(KEY) ?? "null") as SavedState | null;
    if (saved && Array.isArray(saved.conversations)) {
      const known = saved.conversations.some((c) => c.id === saved.activeId);
      return { conversations: saved.conversations, activeId: known ? saved.activeId : null };
    }
  } catch {
    // Unreadable or blocked storage: start empty.
  }
  return { conversations: [], activeId: null };
}

export function saveState(state: SavedState): void {
  try {
    sessionStorage.setItem(KEY, JSON.stringify(state));
  } catch {
    // Storage full or blocked: the conversations stay available in memory.
  }
}
