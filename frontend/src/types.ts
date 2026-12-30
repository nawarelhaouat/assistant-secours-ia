import type { InterfaceLanguage } from "./i18n";

// Mirrors GuidanceResponse in api/app/schemas/guidance.py.

export type RequestLanguage = "auto" | "fr" | "en" | "ar" | "darija";

export type Phase = "clarification" | "guidance" | "completed" | "stopped";

export type EmergencyType =
  | "cardiac_arrest"
  | "choking"
  | "external_bleeding"
  | "burn"
  | "unconsciousness"
  | "suspected_stroke"
  | "out_of_scope"
  | "undetermined";

export type ProtocolStatus = "found" | "not_applicable" | "not_found" | "unavailable";

export interface Protocol {
  source_id: string;
  source_title: string;
  section_code: string;
  section_title: string;
  page_start: number;
  page_end: number;
  text: string;
  notice: string;
}

export interface SourceReference {
  source_id: string;
  source_title: string;
  section_title: string | null;
  page_start: number;
  page_end: number;
  score: number;
}

export interface SourceSection {
  source_title: string;
  section_code: string;
  section_title: string;
  page_start: number;
  page_end: number;
}

export interface Step {
  id: string;
  number: number;
  title: string;
  // In the language of the answer. The first line is the main action, "- " starts an item of a list.
  instructions: string[];
  // Answers saved by older versions have the quotes here, with a source instead of a title.
  techniques: { title?: string; source?: SourceSection; instructions: string[]; open?: boolean }[];
  source: SourceSection;
  // Exact quotes, in French. "o " and "§ " start the sub-levels, as in the source.
  quotes?: { source: SourceSection; lines: string[] }[];
  is_final: boolean;
  // false: already on screen just above. Absent in answers saved by older versions.
  show?: boolean;
}

export interface Reply {
  lines: string[];
  // true: written by the model from the quoted sources, and checked. false: validated wording.
  reworded: boolean;
  reminder: string | null;
  sources: { source: SourceSection; lines: string[] }[];
}

export interface Choice {
  id: string;
  label: string;
}

export interface GuidanceResponse {
  request_id: string;
  session_id: string;
  // Situation number in the session, for the report. Absent in answers saved by older versions.
  case?: number;
  phase: Phase;
  language: string;
  emergency_type: EmergencyType;
  changed_from: EmergencyType | null;
  notice: string;
  user_message: string;
  // First words, a reaction to what the user wrote. Absent in answers saved by older versions.
  lead?: string | null;
  // Answer to a question of the user. Absent in answers saved by older versions.
  reply?: Reply | null;
  step: Step | null;
  prompt: { id: string; question: string | null; choices: Choice[] } | null;
  events: Choice[];
  observations: Record<string, string>;
  fallback_reason: string | null;
  warnings: string[];
  protocol_status: ProtocolStatus;
  protocol: Protocol | null;
  sources: SourceReference[];
  disclaimer: string;
}

// Mirrors ReportResponse in api/app/schemas/report.py. Dates are ISO strings (UTC).

export interface ReportObservation {
  field: string;
  label: string;
  value: string;
  value_label: string;
  at: string | null;
  // "message": extracted by the LLM from the user's words, to be checked.
  origin: "message" | "answer" | "event" | null;
}

export interface ReportAnswer {
  at: string;
  question: string;
  answer: string;
}

export interface Report {
  request_id: string;
  case: number;
  generated_at: string;
  started_at: string;
  help_arrived_at: string | null;
  protocols: { at: string; emergency_type: EmergencyType }[];
  observations: ReportObservation[];
  history: ReportObservation[];
  signs: { sign: string; label: string; at: string }[];
  answers: ReportAnswer[];
  // done_at: only when the user pressed "done". Displayed does not mean performed.
  steps: { at: string; title: string; section_code: string; done_at: string | null; answer: ReportAnswer | null }[];
  messages: { at: string; text: string }[];
  disclaimer: string;
}

/** What one turn sends: free text, the answer to a prompt, or a change of situation. */
export type TurnInput =
  | { message: string }
  | { answer: { prompt_id: string; choice: string } }
  | { event: string };

// Conversations kept by the frontend. The API only remembers the running session.

export type ErrorCode = "unreachable" | "rejected" | "expired" | "unexpected";

export type DictationErrorCode =
  | "unsupported"
  | "denied"
  | "noMicrophone"
  | "silent"
  | "notInstalled"
  | "unreachable"
  | "failed";

export type Message =
  // input: what was sent to the API, reused by "Réessayer". text: what the user typed or the button's label.
  | { id: string; at: number; role: "user"; text: string; input: TurnInput }
  // language: the one of the predefined texts, needed to read them aloud (absent in older saved messages).
  | { id: string; at: number; role: "bot"; response: GuidanceResponse; language?: InterfaceLanguage }
  | { id: string; at: number; role: "error"; code: ErrorCode; detail?: string };

export interface Conversation {
  id: string;
  createdAt: number;
  updatedAt: number;
  messages: Message[];
  // Guidance session of the API; null before the first answer or once it has expired.
  sessionId: string | null;
}
