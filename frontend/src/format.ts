import type { AssistanceResponse } from "./types";

export function pages(start: number, end: number): string {
  return start === end ? `p. ${start}` : `p. ${start}-${end}`;
}

export function time(at: number): string {
  return new Date(at).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
}

export function dayAndTime(at: number): string {
  const date = new Date(at);
  const day =
    date.toDateString() === new Date().toDateString()
      ? "Aujourd'hui"
      : date.toLocaleDateString("fr-FR", { day: "numeric", month: "long" });
  return `${day}, ${time(at)}`;
}

/** Plain text of an answer, for the clipboard. The protocol is copied word for word. */
export function responseText(response: AssistanceResponse): string {
  const { protocol } = response;
  const parts = [response.user_message, ...response.clarification_questions.map((q) => `- ${q}`)];
  if (protocol) {
    parts.push(
      "",
      protocol.text,
      "",
      `Source : ${protocol.source_title}, fiche ${protocol.section_code}, ${pages(protocol.page_start, protocol.page_end)}`,
      protocol.notice,
    );
  }
  return parts.join("\n");
}
