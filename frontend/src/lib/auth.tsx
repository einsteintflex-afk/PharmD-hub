import { createContext, useCallback, useContext, useEffect, useMemo, useState, ReactNode } from "react";
import { api, onAuthEvent, post, refreshSession, setToken, get } from "./api";
import { clearOfflineData, flushQueue } from "./offline";

export type Access = {
  state: string; has_access: boolean; is_admin: boolean; email_unverified: boolean;
  trial_started_at: string | null; trial_expires_at: string | null; subscription_expires_at: string | null;
  access_ends_at: string | null; seconds_remaining: number; trial_denied_reason: string | null;
  price_pesewas: number; currency: string;
};
export type User = { id: string; email: string; full_name: string; university: string | null; role: "student" | "admin"; email_verified: boolean; created_at: string; subscription: Access };

type Ctx = {
  user: User | null; loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  reload: () => Promise<void>;
  setUser: (u: User | null) => void;
};
const AuthCtx = createContext<Ctx>(null as unknown as Ctx);
export const useAuth = () => useContext(AuthCtx);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  const reload = useCallback(async () => {
    try { setUser(await get<User>("/api/auth/me")); } catch { /* keep current */ }
  }, []);

  useEffect(() => {
    (async () => {
      if (await refreshSession()) { await reload(); }
      setLoading(false);
    })();
    return onAuthEvent((e) => {
      if (e.type === "signed_out") { setUser(null); }
      if (e.type === "subscription_required") { void reload(); }
    });
  }, [reload]);

  useEffect(() => {
    const on = () => { if (user) void flushQueue(); };
    window.addEventListener("online", on);
    if (user && navigator.onLine) void flushQueue();
    return () => window.removeEventListener("online", on);
  }, [user]);

  const login = useCallback(async (email: string, password: string) => {
    const r = await post<{ access_token: string; user: User }>("/api/auth/login", { email, password });
    setToken(r.access_token);
    setUser(r.user);
  }, []);

  const logout = useCallback(async () => {
    try { await post("/api/auth/logout"); } catch { /* ignore offline */ }
    setToken(null);
    await clearOfflineData(); // downloaded premium material is wiped on sign-out
    setUser(null);
  }, []);

  const value = useMemo(() => ({ user, loading, login, logout, reload, setUser }), [user, loading, login, logout, reload]);
  return <AuthCtx.Provider value={value}>{children}</AuthCtx.Provider>;
}
export { api };
