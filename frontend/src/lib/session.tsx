"use client";

import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { me } from "@/lib/api/auth";
import { ApiError } from "@/lib/api-client";
import type { SessionInfo } from "@/types/auth";

type SessionState =
  | { status: "loading" }
  | { status: "ready"; user: SessionInfo }
  | { status: "error"; message: string };

interface SessionContextValue {
  state: SessionState;
  refresh: () => void;
}

const SessionContext = createContext<SessionContextValue | null>(null);

/**
 * Loads GET /api/auth/me once per app-shell mount and shares it. The backend
 * is the authority on role/permissions — this only drives navigation and
 * which pages render; every API call is still authorized server-side.
 */
export function SessionProvider({ children }: { children: React.ReactNode }) {
  const [state, setState] = useState<SessionState>({ status: "loading" });

  const refresh = useCallback(() => {
    me()
      .then((user) => setState({ status: "ready", user }))
      .catch((err) => {
        // 401 already cleared the token and redirected to /login in api-client.
        setState({
          status: "error",
          message: err instanceof ApiError ? err.message : "Couldn't load your session.",
        });
      });
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  return <SessionContext.Provider value={{ state, refresh }}>{children}</SessionContext.Provider>;
}

export function useSession(): SessionContextValue {
  const ctx = useContext(SessionContext);
  if (!ctx) throw new Error("useSession must be used inside <SessionProvider>");
  return ctx;
}

/** The signed-in user. Only call below a point where the session is known to be ready. */
export function useCurrentUser(): SessionInfo {
  const { state } = useSession();
  if (state.status !== "ready") throw new Error("useCurrentUser called before the session loaded");
  return state.user;
}
