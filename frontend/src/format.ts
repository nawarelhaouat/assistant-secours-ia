import type { Texts } from "./i18n";
import type { GuidanceResponse, SourceSection } from "./types";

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
  "answer",
  "answer_calm",
]);

/** Step to write in this answer. */
export function newStepOf({ notice, step }: GuidanceResponse) {
  return step && (step.show ?? !SAME_STEP.has(notice)) ? step : null;
}

/**
 * Step that stays to be done after the answer to a question. Without it, "Done" could seem to be about
 * the gesture that was just explained. Null when the step is only a question: it is shown anyway.
 */
export function currentStepOf(response: GuidanceResponse) {
  const { reply, step } = response;
  const kept = reply || step?.show === false;
  return kept && step && step.instructions.length > 0 && !newStepOf(response) ? step : null;
}

/** "PSC, sheet 02PR07, p. 45-46". The code is missing for some passages. */
export function sourceDetails(t: Texts, { section_code, page_start, page_end }: SourceSection): string {
  const sheet = section_code ? `${t.answer.sheet} ${section_code}, ` : "";
  return `${sheet}${pages(t, page_start, page_end)}`;
}

/** General messages, useless after first words that answer what the user wrote. The others are about safety. */
const REPLACED_BY_LEAD = new Set<GuidanceResponse["notice"]>([
  "question",
  "next_step",
  "noted",
  "not_understood",
  "keep_going",
  "how",
  "now",
  "reassure",
  "fact_noted",
  "answer",
  "answer_calm",
]);

/** Message to show and read aloud. Null when the step or the question speaks for itself. */
export function messageOf({ notice, step, prompt, reply, user_message, lead }: GuidanceResponse): string | null {
  if (lead && REPLACED_BY_LEAD.has(notice)) return null;
  // "Here is what the sheets say" only introduces exact words.
  if (notice === "answer" && reply?.reworded) return null;
  // "Call 141 or 15" is not said twice in the same answer.
  if (notice === "started" && step?.instructions.some((line) => line.includes("141"))) return null;
  return INTRODUCTIONS.has(notice) && (step || prompt?.question) ? null : user_message;
}

/** Plain text of an answer, for the clipboard. */
export function responseText(response: GuidanceResponse, t: Texts): string {
  const { prompt } = response;
  const step = newStepOf(response);
  const message = messageOf(response);
  const parts = [response.lead, message].filter((text): text is string => Boolean(text));
  if (response.reply) {
    parts.push(...response.reply.lines);
    if (response.reply.reminder) parts.push(response.reply.reminder);
    if (response.reply.reworded) parts.push(t.answer.byModel);
    parts.push(
      ...response.reply.sources.map(({ source: s }) => `${t.answer.source}: ${s.source_title}, ${sourceDetails(t, s)}`),
    );
  }
  const current = currentStepOf(response);
  if (current) parts.push("", `${t.answer.currentStep}: ${current.title}`);
  if (step) {
    const lines = step.instructions.map(lineOf).map(({ level, text }) => (level ? `- ${text}` : text));
    if (lines.length > 0) {
      parts.push(
        "",
        ...lines,
        `${t.answer.source}: ${step.source.source_title}, ${sourceDetails(t, step.source)}`,
      );
    }
  }
  if (prompt?.question) parts.push("", prompt.question);
  return parts.join("\n").trim();
}
