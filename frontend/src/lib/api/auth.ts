import { apiFetch } from "@/lib/api-client";
import type { ChangePasswordRequest, LoginRequest, SessionInfo, TokenResponse } from "@/types/auth";

export function login(body: LoginRequest) {
  return apiFetch<TokenResponse>("/api/auth/login", {
    method: "POST",
    body,
    skipAuth: true,
  });
}

export function logout() {
  return apiFetch<{ message: string }>("/api/auth/logout", { method: "POST" });
}

export function me() {
  return apiFetch<SessionInfo>("/api/auth/me");
}

/** Returns a fresh token — the old one is invalidated server-side. */
export function changePassword(body: ChangePasswordRequest) {
  return apiFetch<TokenResponse>("/api/auth/change-password", { method: "POST", body });
}
