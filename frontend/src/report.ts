import type { Texts } from "./i18n";
import { time } from "./format";
import { coordinates, mapLink, type Position } from "./location";
import type { Report } from "./types";

/** What the assistant never asks. Typed by the user, kept in this page only: never sent to the API. */
export interface ReportNotes {
  place: string;
  person: string;
  history: string;
  other: string;
  position: Position | null;
}

export type NoteField = Exclude<keyof ReportNotes, "position">;
export const NOTE_FIELDS: NoteField[] = ["place", "person", "history", "other"];

const EMPTY: ReportNotes = { place: "", person: "", history: "", other: "", position: null };

// Survives the closing of the dialog, not the reload of the page.
const notes = new Map<string, ReportNotes>();
const key = (sessionId: string, situation: number) => `${sessionId}/${situation}`;

export function savedNotes(sessionId: string, situation: number): ReportNotes {
  return notes.get(key(sessionId, situation)) ?? EMPTY;
}

export function saveNotes(sessionId: string, situation: number, value: ReportNotes): void {
  notes.set(key(sessionId, situation), value);
}

export interface TimelineItem {
  at: string;
  kind: "message" | "fact" | "situation" | "answer" | "step" | "help";
  text: string;
  /** Extracted from a message by the LLM, to be checked. */
  toCheck?: boolean;
  answer?: string;
  /** Steps only: null when the user never pressed "done". */
  doneAt?: string | null;
}

/** Everything that was said, seen and done, in one chronological list. */
export function timeline(report: Report, t: Texts): TimelineItem[] {
  const changed = (field: string) => report.history.filter((o) => o.field === field).length > 1;
  const items: TimelineItem[] = [
    ...report.messages.map((m) => ({ at: m.at, kind: "message" as const, text: m.text })),
    // What comes from a message and never changed is already in the state of the person.
    ...report.history
      .filter((o) => o.at && o.value !== "unknown" && (o.origin !== "message" || changed(o.field)))
      .map((o) => ({
        at: o.at as string,
        kind: "fact" as const,
        text: `${o.label}: ${o.value_label}`,
        toCheck: o.origin === "message",
      })),
    // A single situation is already the heading of the report.
    ...(report.protocols.length > 1 ? report.protocols : []).map((p) => ({
      at: p.at,
      kind: "situation" as const,
      text: t.emergencyType[p.emergency_type],
    })),
    ...report.answers.map((a) => ({ at: a.at, kind: "answer" as const, text: a.question, answer: a.answer })),
    ...report.steps.map((s) => ({
      at: s.at,
      kind: "step" as const,
      text: s.title,
      doneAt: s.done_at,
      answer: s.answer ? `${s.answer.question} ${s.answer.answer}` : undefined,
    })),
    ...(report.help_arrived_at ? [{ at: report.help_arrived_at, kind: "help" as const, text: t.report.helpArrived }] : []),
  ];
  // Stable: within one turn, the order above is kept.
  items.sort((a, b) => Date.parse(a.at) - Date.parse(b.at));
  // Facts that follow each other share a line.
  return items.reduce<TimelineItem[]>((merged, item) => {
    const before = merged.at(-1);
    if (item.kind === "fact" && before?.kind === "fact" && before.at === item.at && before.toCheck === item.toCheck) {
      merged[merged.length - 1] = { ...before, text: `${before.text} · ${item.text}` };
    } else merged.push(item);
    return merged;
  }, []);
}

/** At least one line carries the mark explained by "toCheck". */
export function hasToCheck(report: Report): boolean {
  return report.signs.length > 0 || report.history.some((o) => o.origin === "message" && o.value !== "unknown");
}

export function positionText(position: Position): string {
  return `${coordinates(position)} (± ${position.accuracy} m)`;
}

/** Plain text of the report, for the clipboard. Same order as on the screen. */
export function reportText(report: Report, own: ReportNotes, t: Texts, dates: string): string {
  const r = t.report;
  const at = (iso: string) => time(Date.parse(iso), dates);
  const day = new Date(report.started_at).toLocaleDateString(dates, { day: "numeric", month: "long", year: "numeric" });
  const lines = [`${r.title} - ${day}`];
  const section = (title: string, content: string[]) => {
    if (content.length > 0) lines.push("", title.toUpperCase(), ...content.map((line) => `- ${line}`));
  };
  const mark = (toCheck?: boolean) => (toCheck ? " *" : "");

  const situation = report.protocols.at(-1);
  lines.push("");
  if (situation) lines.push(t.emergencyType[situation.emergency_type]);
  lines.push(...report.observations.map((o) => `${o.label}: ${o.value_label}${mark(o.origin === "message")}`));
  if (report.signs.length > 0) lines.push(`${r.signs}: ${report.signs.map((s) => s.label).join(", ")} *`);
  if (hasToCheck(report)) lines.push(`* ${r.toCheck}`);
  section(
    r.timeline,
    timeline(report, t).map((item) => {
      const parts = [`${at(item.at)} ${item.kind === "message" ? `« ${item.text} »` : item.text}${mark(item.toCheck)}`];
      if (item.kind === "answer") parts[0] += ` ${item.answer}`;
      if (item.kind === "step") {
        parts.push(item.doneAt ? `${r.done} ${at(item.doneAt)}` : r.shown);
        if (item.answer) parts.push(item.answer);
      }
      return parts.join(". ");
    }),
  );
  section(
    r.completed,
    [
      ...NOTE_FIELDS.filter((f) => own[f].trim()).map((f) => `${r.fields[f]}: ${own[f].trim()}`),
      ...(own.position ? [`${t.location.title}: ${positionText(own.position)} ${mapLink(own.position)}`] : []),
    ],
  );
  lines.push("", report.disclaimer);
  return lines.join("\n");
}
