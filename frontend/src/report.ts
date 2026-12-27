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

/** The state of the person changed at least once: the list of changes says more than the last state. */
export function hasChanges(report: Report): boolean {
  return report.history.length > new Set(report.history.map((o) => o.field)).size;
}

export function positionText(position: Position): string {
  return `${coordinates(position)} (± ${position.accuracy} m)`;
}

/** Plain text of the report, for the clipboard. Same order as on the screen. */
export function reportText(report: Report, own: ReportNotes, t: Texts, dates: string): string {
  const r = t.report;
  const at = (iso: string) => time(Date.parse(iso), dates);
  const day = new Date(report.started_at).toLocaleDateString(dates, { day: "numeric", month: "long", year: "numeric" });
  const lines = [`${r.title} - ${day}`, r.warning];
  const section = (title: string, content: string[]) => {
    if (content.length > 0) lines.push("", title.toUpperCase(), ...content.map((line) => `- ${line}`));
  };

  section(r.situation, [
    `${r.started}: ${at(report.started_at)}`,
    ...report.protocols.map((p) => `${at(p.at)} ${t.emergencyType[p.emergency_type]}`),
    ...(report.help_arrived_at ? [`${r.helpArrived}: ${at(report.help_arrived_at)}`] : []),
  ]);
  const observation = (o: Report["observations"][number]) =>
    `${o.label}: ${o.value_label}${o.at ? ` (${at(o.at)}${o.origin === "message" ? `, ${r.toCheck}` : ""})` : ""}`;
  section(r.state, report.observations.map(observation));
  if (hasChanges(report)) section(r.changes, report.history.map(observation));
  section(`${r.signs} (${r.toCheck})`, report.signs.map((s) => `${s.label} (${at(s.at)})`));
  section(r.answers, report.answers.map((a) => `${at(a.at)} ${a.question} ${a.answer}`));
  section(
    r.steps,
    report.steps.map((s) => {
      const status = s.done_at ? `${r.done} ${at(s.done_at)}` : r.shown;
      return `${at(s.at)} ${s.title}: ${status}${s.answer ? `. ${s.answer.question} ${s.answer.answer}` : ""}`;
    }),
  );
  section(r.words, report.messages.map((m) => `${at(m.at)} « ${m.text} »`));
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
