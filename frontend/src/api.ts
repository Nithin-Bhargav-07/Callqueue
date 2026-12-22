export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
  ) {
    super(message);
  }
}
export async function api<T>(path: string, body?: unknown): Promise<T> {
  const response = await fetch("/api" + path, {
    method: body === undefined ? "GET" : "POST",
    signal: AbortSignal.timeout(25000),
    credentials: "same-origin",
    headers:
      body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    if (response.status === 401 && data.code === "AUTH_REQUIRED")
      window.dispatchEvent(new Event("session-expired"));
    throw new ApiError(
      response.status,
      data.code ?? "REQUEST_FAILED",
      data.message ?? "Request failed. Please try again.",
    );
  }
  return data as T;
}
export const errorMessage = (err: unknown) =>
  err instanceof Error ? err.message : "Network unavailable. Try again.";
