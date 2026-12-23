"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, getToken, setToken } from "./api";
import type { MeResponse, User, WorkspaceSummary } from "./types";

type AuthContextValue = {
  user: User | null;
  workspace: WorkspaceSummary | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => void;
  refresh: () => Promise<void>;
  setWorkspace: (ws: WorkspaceSummary) => void;
};

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [workspace, setWorkspace] = useState<WorkspaceSummary | null>(null);
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => {
    if (!getToken()) {
      setUser(null);
      setWorkspace(null);
      setLoading(false);
      return;
    }
    try {
      const me = await api<MeResponse>("/api/auth/me");
      setUser(me.user);
      setWorkspace(me.workspace);
    } catch {
      setToken(null);
      setUser(null);
      setWorkspace(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const login = useCallback(async (email: string, password: string) => {
    const res = await api<{ access_token: string; user: User; workspace: WorkspaceSummary | null }>("/api/auth/login", {
      method: "POST",
      body: { email, password },
      auth: false,
    });
    setToken(res.access_token);
    setUser(res.user);
    setWorkspace(res.workspace);
    setLoading(false);
  }, []);

  const logout = useCallback(() => {
    const token = getToken();
    if (token) {
      api("/api/auth/logout", { method: "POST" }).catch(() => undefined);
    }
    setToken(null);
    setUser(null);
    setWorkspace(null);
    if (typeof window !== "undefined") window.location.href = "/login";
  }, []);

  const value = useMemo(
    () => ({ user, workspace, loading, login, logout, refresh, setWorkspace }),
    [user, workspace, loading, login, logout, refresh],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
