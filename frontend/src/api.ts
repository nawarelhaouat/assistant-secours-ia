import type { AssistanceResponse, RequestLanguage } from "./types";

export class ApiError extends Error {}

/**
 * POST /api/assist. The API answers 502/503 with a valid AssistanceResponse
 * (safe fallback), so those bodies are returned like a 200.
 */
export async function assist(message: string, language: RequestLanguage): Promise<AssistanceResponse> {
  let response: Response;
  try {
    response = await fetch("/api/assist", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message, language }),
    });
  } catch {
    throw new ApiError("Impossible de joindre l'API. Est-elle démarrée ?");
  }
  const body = await response.json().catch(() => null);
  if (body && typeof body === "object" && "status" in body) {
    return body as AssistanceResponse;
  }
  const detail = body?.error?.message ?? `HTTP ${response.status}`;
  throw new ApiError(`Requête refusée : ${detail}`);
}
