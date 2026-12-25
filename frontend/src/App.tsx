import { type FormEvent, useEffect, useRef, useState } from "react";
import { ApiError, assist } from "./api";
import { BotMessage } from "./BotMessage";
import { LANGUAGE_OPTIONS } from "./labels";
import type { AssistanceResponse, RequestLanguage } from "./types";

type Message =
  | { id: number; role: "user"; text: string; combined: boolean }
  | { id: number; role: "bot"; response: AssistanceResponse }
  | { id: number; role: "error"; text: string };

type NewMessage = Message extends infer M ? (M extends Message ? Omit<M, "id"> : never) : never;

// Same limit as MAX_MESSAGE_LENGTH in the API (.env.example).
const MAX_LENGTH = 1000;

const EXAMPLES = [
  "Il saigne beaucoup du bras, il est conscient et me parle.",
  "Mon père est tombé, il ne répond plus et ne respire plus.",
  "weldi bla3 chi 7aja o ma9adrch ytnfes",
  "ابني حرق يده بالماء الساخن",
];

export default function App() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [language, setLanguage] = useState<RequestLanguage>("auto");
  const [loading, setLoading] = useState(false);
  // The API is stateless. When it asks a clarification question, the answer is
  // sent together with the previous description so the situation is complete.
  const [context, setContext] = useState<string | null>(null);
  const nextId = useRef(0);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  const push = (m: NewMessage) =>
    setMessages((prev) => [...prev, { ...m, id: nextId.current++ } as Message]);

  async function send(text: string) {
    const trimmed = text.trim();
    if (!trimmed || loading) return;
    const combined = context !== null;
    const payload = (combined ? `${context}\n${trimmed}` : trimmed).slice(-MAX_LENGTH);
    push({ role: "user", text: trimmed, combined });
    setInput("");
    setLoading(true);
    try {
      const response = await assist(payload, language);
      push({ role: "bot", response });
      setContext(response.status === "clarification_required" ? payload : null);
    } catch (err) {
      push({ role: "error", text: err instanceof ApiError ? err.message : "Erreur inattendue." });
    } finally {
      setLoading(false);
    }
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    void send(input);
  }

  function reset() {
    setMessages([]);
    setContext(null);
  }

  return (
    <div className="app">
      <header>
        <div>
          <h1>Assistant Secours IA</h1>
          <p className="subtitle">Prototype académique ENSA, non validé médicalement</p>
        </div>
        <div className="header-actions">
          <select value={language} onChange={(e) => setLanguage(e.target.value as RequestLanguage)}>
            {LANGUAGE_OPTIONS.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
          <button type="button" className="secondary" onClick={reset} disabled={loading}>
            Nouvelle conversation
          </button>
        </div>
      </header>

      <div className="emergency-banner">
        Urgence réelle : appelez d'abord les secours. Maroc : <strong>141</strong> (SAMU) ·{" "}
        <strong>15</strong> (Protection civile)
      </div>

      <main className="chat">
        {messages.length === 0 && (
          <div className="welcome">
            <p>Décrivez la situation en français, en arabe ou en darija.</p>
            <div className="examples">
              {EXAMPLES.map((ex) => (
                <button key={ex} type="button" dir="auto" onClick={() => void send(ex)}>
                  {ex}
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((m) => (
          <div key={m.id} className={`message ${m.role}`}>
            {m.role === "user" && (
              <>
                <p dir="auto">{m.text}</p>
                {m.combined && <span className="combined">envoyé avec votre description précédente</span>}
              </>
            )}
            {m.role === "bot" && <BotMessage response={m.response} />}
            {m.role === "error" && <p>{m.text}</p>}
          </div>
        ))}

        {loading && (
          <div className="message bot loading">
            <span className="dots">
              <i />
              <i />
              <i />
            </span>
            Analyse en cours (environ 25 s sur CPU)…
          </div>
        )}
        <div ref={endRef} />
      </main>

      <form className="composer" onSubmit={onSubmit}>
        <textarea
          dir="auto"
          value={input}
          maxLength={MAX_LENGTH}
          placeholder={context ? "Répondez à la question ci-dessus…" : "Décrivez la situation…"}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              void send(input);
            }
          }}
          rows={2}
          disabled={loading}
        />
        <button type="submit" disabled={loading || !input.trim()}>
          Envoyer
        </button>
      </form>
    </div>
  );
}
