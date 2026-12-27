import { useRef, useState } from "react";
import { ChatView } from "./components/ChatView";
import { Composer } from "./components/Composer";
import { HistoryView } from "./components/HistoryView";
import { SettingsView } from "./components/SettingsView";
import { Sidebar } from "./components/Sidebar";
import { Topbar } from "./components/Topbar";
import { Welcome } from "./components/Welcome";
import { useI18n } from "./i18n";
import { useTheme } from "./theme";
import type { RequestLanguage } from "./types";
import { MAX_LENGTH, useConversations } from "./useConversations";
import { useView } from "./useView";

export default function App() {
  const [view, goTo] = useView();
  const { language: interfaceLanguage } = useI18n();
  const [theme, toggleTheme] = useTheme();
  const { conversations, active, pending, send, retry, open, remove, clear } = useConversations(interfaceLanguage);
  const [input, setInput] = useState("");
  const [language, setLanguage] = useState<RequestLanguage>("auto");
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const loading = active !== null && pending.has(active.id);
  // Conversation being read: its message box is reduced to one line until it is used again.
  const [reading, setReading] = useState<string | null>(null);

  function openConversation(id: string | null) {
    open(id);
    setInput("");
    goTo("conversation");
  }

  function submit() {
    const text = input.trim();
    if (loading || !text) return;
    send(text, { message: text }, language);
    setInput("");
  }

  function fillExample(text: string) {
    setInput(text);
    inputRef.current?.focus();
  }

  const last = active?.messages.at(-1);
  const phase = last?.role === "bot" ? last.response.phase : null;
  const canStartNew = view === "conversation" ? active !== null : view === "historique" && conversations.length > 0;

  return (
    <div className="shell">
      <Sidebar view={view} theme={theme} onToggleTheme={toggleTheme} />
      <div className="content">
        <Topbar onNew={canStartNew ? () => openConversation(null) : null} />
        {view === "conversation" && (
          <main className="conversation">
            {active ? (
              <ChatView
                key={active.id}
                conversation={active}
                loading={loading}
                onScroll={() => setReading(active.id)}
                onRetry={() => retry(language)}
                onAnswer={(label, turn) => send(label, turn, language)}
              />
            ) : (
              <Welcome onExample={fillExample} />
            )}
            <Composer
              inputRef={inputRef}
              value={input}
              onChange={setInput}
              onDictated={(text) => setInput((before) => `${before.trimEnd()} ${text}`.trim().slice(0, MAX_LENGTH))}
              onSend={submit}
              language={language}
              onLanguage={setLanguage}
              loading={loading}
              phase={phase}
              compact={active !== null && reading === active.id}
              onExpand={() => setReading(null)}
            />
          </main>
        )}
        {view === "historique" && (
          <main className="page-main">
            <HistoryView
              conversations={conversations}
              activeId={active?.id ?? null}
              pending={pending}
              onOpen={openConversation}
              onNew={() => openConversation(null)}
              onRemove={remove}
              onClear={clear}
            />
          </main>
        )}
        {view === "parametres" && (
          <main className="page-main">
            <SettingsView />
          </main>
        )}
      </div>
    </div>
  );
}
