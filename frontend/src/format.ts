import type { Texts } from "./i18n";
import type { AssistanceResponse } from "./types";

export function pages(t: Texts, start: number, end: number): string {
  // Isolated left to right, otherwise Arabic text shows 15-16 as 16-15.
  return `${t.answer.page} \u2066${start === end ? start : `${start}-${end}`}\u2069`;
}

/** dates: locale of the interface language (see i18n). */
export function time(at: number, dates: string): string {
  return new Date(at).toLocaleTimeString(dates, { hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
}

export function dayAndTime(at: number, t: Texts, dates: string): string {
  const date = new Date(at);
  const day =
    date.toDateString() === new Date().toDateString()
      ? t.history.today
      : date.toLocaleDateString(dates, { day: "numeric", month: "long" });
  return `${day} · ${time(at, dates)}`;
}

/** Plain text of an answer, for the clipboard. The protocol is copied word for word. */
export function responseText(response: AssistanceResponse, t: Texts): string {
  const { protocol } = response;
  const parts = [response.user_message, ...response.clarification_questions.map((q) => `- ${q}`)];
  if (protocol) {
    const { source, sheet } = t.answer;
    const page = pages(t, protocol.page_start, protocol.page_end);
    parts.push(
      "",
      protocol.text,
      "",
      `${source}: ${protocol.source_title}, ${sheet} ${protocol.section_code}, ${page}`,
      protocol.notice,
    );
  }
  return parts.join("\n");
}
