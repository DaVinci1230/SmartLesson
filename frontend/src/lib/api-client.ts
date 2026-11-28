import { clearToken, getToken } from "@/lib/auth";

/**
 * Base URL of the SmartLesson FastAPI backend. Configurable per-environment
 * via NEXT_PUBLIC_API_BASE_URL (must be NEXT_PUBLIC_ to reach the browser
 * bundle); falls back to the local dev API.
 */
export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000";

export type ApiErrorKind = "unauthorized" | "bad_gateway" | "network" | "http";

/**
 * Typed error thrown by `apiFetch`. `kind` tells the caller which UI to
 * show without re-inspecting status codes:
 *  - "unauthorized": session already cleared + redirect to /login triggered.
 *  - "bad_gateway": backend unreachable/down (502/503/504) — show a
 *    retry-able error state, the caller decides how to retry.
 *  - "network": fetch itself failed (offline, DNS, connection refused).
 *  - "http": any other non-2xx response.
 */
export class ApiError extends Error {
  kind: ApiErrorKind;
  status?: number;

  constructor(kind: ApiErrorKind, message: string, status?: number) {
    super(message);
    this.name = "ApiError";
    this.kind = kind;
    this.status = status;
  }
}

interface ApiFetchOptions extends Omit<RequestInit, "body"> {
  body?: unknown;
  /** Skip attaching the stored JWT (e.g. for the login call itself). */
  skipAuth?: boolean;
}

function redirectToLogin() {
  if (typeof window === "undefined") return;
  if (window.location.pathname === "/login") return;
  window.location.assign("/login");
}

async function parseErrorDetail(res: Response): Promise<string> {
  try {
    const data = await res.json();
    if (typeof data?.detail === "string") return data.detail;
    // Structured errors, e.g. submit's 422 {message, checklist}.
    if (typeof data?.detail?.message === "string") return data.detail.message;
    if (Array.isArray(data?.detail)) {
      // Two shapes show up here: FastAPI's automatic pydantic validation
      // errors ([{ msg, loc, ... }, ...]) and hand-raised HTTPException(detail=[...])
      // with a plain list of strings (e.g. question-types' distribution errors).
      return data.detail
        .map((d: unknown) => (typeof d === "string" ? d : (d as { msg?: string })?.msg))
        .filter(Boolean)
        .join(", ");
    }
  } catch {
    // response body wasn't JSON — fall through to statusText
  }
  return res.statusText || "Request failed";
}

/**
 * Core request: resolves against API_BASE_URL, attaches the stored JWT, and
 * normalizes network/401/502 failures into `ApiError`. Returns the raw,
 * successful `Response` — `apiFetch` and `apiFetchBlob` differ only in how
 * they read the body.
 */
async function rawFetch(path: string, options: ApiFetchOptions = {}): Promise<Response> {
  const { body, skipAuth, headers, ...rest } = options;

  // FormData (e.g. the syllabus PDF upload) must NOT be JSON-stringified, and must NOT
  // get an explicit Content-Type -- the browser sets one with the correct multipart
  // boundary itself. Everything else keeps going through JSON as before.
  const isFormData = typeof FormData !== "undefined" && body instanceof FormData;

  const finalHeaders = new Headers(headers);
  finalHeaders.set("Accept", "application/json");
  if (body !== undefined && !isFormData) finalHeaders.set("Content-Type", "application/json");

  if (!skipAuth) {
    const token = getToken();
    if (token) finalHeaders.set("Authorization", `Bearer ${token}`);
  }

  let res: Response;
  try {
    res = await fetch(`${API_BASE_URL}${path}`, {
      ...rest,
      headers: finalHeaders,
      body: body === undefined ? undefined : isFormData ? (body as FormData) : JSON.stringify(body),
    });
  } catch {
    throw new ApiError("network", "Could not reach the SmartLesson server. Check your connection and try again.");
  }

  if (res.status === 401) {
    if (skipAuth) {
      // Public endpoint (e.g. login) rejected the request itself — this is
      // a "wrong credentials" response, not an expired session. Let the
      // caller show the backend's own message inline instead of redirecting.
      const detail = await parseErrorDetail(res);
      throw new ApiError("http", detail, 401);
    }
    clearToken();
    redirectToLogin();
    throw new ApiError("unauthorized", "Your session has expired. Please log in again.", 401);
  }

  if (res.status === 502 || res.status === 503 || res.status === 504) {
    // Not always "backend unreachable": this app also raises 502 for a
    // meaningful application error (e.g. TQS generation aborting because
    // too many questions failed) with a real, actionable `detail` message.
    // Prefer that over a generic string whenever the body actually has one.
    const detail = await parseErrorDetail(res);
    const isGenericFallback = !detail || detail === res.statusText || detail === "Request failed";
    throw new ApiError(
      "bad_gateway",
      isGenericFallback ? "The server is unavailable right now." : detail,
      res.status
    );
  }

  if (!res.ok) {
    const detail = await parseErrorDetail(res);
    // Server-side forced password change (admin-created account or admin reset):
    // every endpoint except /me, /change-password and /logout answers this.
    if (res.status === 403 && detail === "password_change_required") {
      if (typeof window !== "undefined" && window.location.pathname !== "/change-password") {
        window.location.assign("/change-password");
      }
      throw new ApiError("http", "You need to set a new password before continuing.", 403);
    }
    throw new ApiError("http", detail, res.status);
  }

  // Lets passive views (e.g. the submission readiness panel) refresh after any
  // successful change made elsewhere on the page, without wiring callbacks
  // through every wizard step.
  const method = (rest.method || "GET").toUpperCase();
  if (method !== "GET" && method !== "HEAD" && typeof window !== "undefined") {
    window.dispatchEvent(new Event(DATA_CHANGED_EVENT));
  }

  return res;
}

/** Fired on window after every successful non-GET API call. */
export const DATA_CHANGED_EVENT = "smartlesson:data-changed";

/**
 * Fetch wrapper for the SmartLesson API: resolves against API_BASE_URL,
 * attaches the stored JWT, and normalizes failures into `ApiError`.
 */
export async function apiFetch<T = unknown>(
  path: string,
  options: ApiFetchOptions = {}
): Promise<T> {
  const res = await rawFetch(path, options);
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

/**
 * Same request/error handling as `apiFetch`, but for binary downloads (e.g.
 * the TOS Excel export) — reads the body as a Blob and surfaces the
 * server-suggested filename from Content-Disposition, if present.
 */
export async function apiFetchBlob(
  path: string,
  options: ApiFetchOptions = {}
): Promise<{ blob: Blob; filename: string | null }> {
  const res = await rawFetch(path, options);
  const disposition = res.headers.get("Content-Disposition");
  const match = disposition?.match(/filename="?([^"]+)"?/);
  return { blob: await res.blob(), filename: match?.[1] ?? null };
}
