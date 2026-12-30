import type { Texts } from "./i18n";
import type { GuidanceResponse } from "./types";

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

export type Status = keyof Texts["status"];

/** Label of an answer, in the history. */
export function statusOf({ phase, notice }: GuidanceResponse): Status {
  if (phase === "guidance") return "classified";
  if (phase === "clarification") return "clarification_required";
  if (phase === "completed") return "completed";
  if (notice === "stopped_unsupported") return "out_of_scope";
  return notice === "stopped_failure" ? "technical_failure" : "unclear";
}

/** Level of a line: "- " in our texts, "o " and "§ " in the quotes of the source. */
export function lineOf(line: string): { level: 0 | 1 | 2; text: string } {
  if (line.startsWith("o ") || line.startsWith("- ")) return { level: 1, text: line.slice(2) };
  if (line.startsWith("§ ")) return { level: 2, text: line.slice(2) };
  return { level: 0, text: line };
}

/** These messages only introduce what follows: the step or the question says enough. */
const INTRODUCTIONS = new Set<GuidanceResponse["notice"]>(["question", "next_step", "recheck"]);

/**
 * Answers followed by the question of the step, still on screen just above: it is not written again.
 * The others (keep_going, analysis_failed, worsened) speak of "this step": they show it.
 */
const SAME_STEP = new Set<GuidanceResponse["notice"]>([
  "not_understood",
  "noted",
  "recheck",
]);

/** Step to write in this answer. */
export function newStepOf({ notice, step }: GuidanceResponse) {
  return step && !SAME_STEP.has(notice) ? step : null;
}

/** Message to show and read aloud. Null when the step or the question speaks for itself. */
export function messageOf({ notice, step, prompt, user_message }: GuidanceResponse): string | null {
  // "Call 141 or 15" is not said twice in the same answer.
  if (notice === "started" && step?.instructions.some((line) => line.includes("141"))) return null;
  return INTRODUCTIONS.has(notice) && (step || prompt?.question) ? null : user_message;
}

/** Plain text of an answer, for the clipboard. */
export function responseText(response: GuidanceResponse, t: Texts): string {
  const { prompt } = response;
  const step = newStepOf(response);
  const message = messageOf(response);
  const parts = message ? [message] : [];
  if (step) {
    const { source, sheet } = t.answer;
    const lines = step.instructions.map(lineOf).map(({ level, text }) => (level ? `- ${text}` : text));
    if (lines.length > 0) {
      parts.push(
        "",
        ...lines,
        `${source}: ${step.source.source_title}, ${sheet} ${step.source.section_code}, ${pages(t, step.source.page_start, step.source.page_end)}`,
      );
    }
  }
  if (prompt?.question) parts.push("", prompt.question);
  return parts.join("\n").trim();
}
