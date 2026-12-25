// Mirrors AssistanceResponse in api/app/schemas/responses.py.

export type RequestLanguage = "auto" | "fr" | "en" | "ar" | "darija";

export type ClassificationStatus =
  | "classified"
  | "clarification_required"
  | "out_of_scope"
  | "technical_failure";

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

export interface AssistanceResponse {
  request_id: string;
  status: ClassificationStatus;
  language: string;
  emergency_type: EmergencyType;
  candidate_types: string[];
  observations: Record<string, string | null | unknown>;
  missing_information: string[];
  requires_clarification: boolean;
  clarification_questions: string[];
  fallback_reason: string | null;
  user_message: string;
  warnings: string[];
  prompt_version: string;
  disclaimer: string;
  protocol_status: ProtocolStatus;
  protocol: Protocol | null;
  sources: SourceReference[];
}

// Conversations kept by the frontend (the API is stateless).

export type ErrorCode = "unreachable" | "rejected" | "unexpected";

export type Message =
  // payload: what was really sent to the API (previous description included), reused by "Réessayer".
  | { id: string; at: number; role: "user"; text: string; combined: boolean; payload: string }
  | { id: string; at: number; role: "bot"; response: AssistanceResponse }
  | { id: string; at: number; role: "error"; code: ErrorCode; detail?: string };

export interface Conversation {
  id: string;
  createdAt: number;
  updatedAt: number;
  messages: Message[];
  // Description to resend with the next message after a clarification question.
  context: string | null;
}
