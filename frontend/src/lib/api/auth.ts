import { apiFetch } from "@/lib/api-client";
import type { LoginRequest, SessionInfo, TokenResponse } from "@/types/auth";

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
