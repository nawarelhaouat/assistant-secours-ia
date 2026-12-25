import type { InterfaceLanguage } from "./i18n";
import type { AssistanceResponse, ErrorCode, RequestLanguage } from "./types";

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
 * POST /api/assist. The API answers 502/503 with a valid AssistanceResponse
 * (safe fallback), so those bodies are returned like a 200.
 * language: language of the message. responseLanguage: language of the answer.
 */
export async function assist(
  message: string,
  language: RequestLanguage,
  responseLanguage: InterfaceLanguage,
): Promise<AssistanceResponse> {
  let response: Response;
  try {
    response = await fetch("/api/assist", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message, language, response_language: responseLanguage }),
    });
  } catch {
    throw new ApiError("unreachable");
  }
  const body = await response.json().catch(() => null);
  if (body && typeof body === "object" && "status" in body) {
    return body as AssistanceResponse;
  }
  throw new ApiError("rejected", body?.error?.message ?? `HTTP ${response.status}`);
}
