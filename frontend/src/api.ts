import type { InterfaceLanguage } from "./i18n";
import type { DictationErrorCode, ErrorCode, GuidanceResponse, Report, RequestLanguage, TurnInput } from "./types";

export class ApiError extends Error {
  readonly code: ErrorCode;
  readonly detail?: string;

  constructor(code: ErrorCode, detail?: string) {
    super(detail ?? code);
    this.code = code;
    this.detail = detail;
  }
}

/**
 * POST /api/guide: one turn of a guidance session (none yet: sessionId null).
 * The API answers 502/503 with a valid GuidanceResponse (safe fallback), so
 * those bodies are returned like a 200.
 * language: language of the message. responseLanguage: language of the answer.
 */
export async function guide(
  sessionId: string | null,
  input: TurnInput,
  language: RequestLanguage,
  responseLanguage: InterfaceLanguage,
): Promise<GuidanceResponse> {
  let response: Response;
  try {
    response = await fetch("/api/guide", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: sessionId, ...input, language, response_language: responseLanguage }),
    });
  } catch {
    throw new ApiError("unreachable");
  }
  const body = await response.json().catch(() => null);
  if (body && typeof body === "object" && "phase" in body) {
    return body as GuidanceResponse;
  }
  if (body?.error?.code === "session_not_found") throw new ApiError("expired");
  throw new ApiError("rejected", body?.error?.message ?? `HTTP ${response.status}`);
}

/** POST /api/guide/report: first aid report of one situation (case) of the session. */
export async function fetchReport(
  sessionId: string,
  situation: number,
  responseLanguage: InterfaceLanguage,
): Promise<Report> {
  let response: Response;
  try {
    response = await fetch("/api/guide/report", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: sessionId, case: situation, response_language: responseLanguage }),
    });
  } catch {
    throw new ApiError("unreachable");
  }
  const body = await response.json().catch(() => null);
  if (response.ok && body && "observations" in body) return body as Report;
  if (body?.error?.code === "session_not_found") throw new ApiError("expired");
  throw new ApiError("rejected", body?.error?.message ?? `HTTP ${response.status}`);
}

export class DictationError extends Error {
  readonly code: DictationErrorCode;

  constructor(code: DictationErrorCode) {
    super(code);
    this.code = code;
  }
}

/** POST /api/transcribe: text of a recording (WAV), empty when nobody speaks. */
export async function transcribe(wav: Blob, language: RequestLanguage, signal: AbortSignal): Promise<string> {
  let response: Response;
  try {
    response = await fetch(`/api/transcribe?language=${language}`, { method: "POST", body: wav, signal });
  } catch {
    throw new DictationError("unreachable");
  }
  const body = await response.json().catch(() => null);
  if (response.ok && typeof body?.text === "string") return body.text;
  if (body?.error?.code === "speech_unavailable") throw new DictationError("notInstalled");
  // The proxy of Vite answers 5xx without JSON when the API is stopped.
  throw new DictationError(body ? "failed" : "unreachable");
}
