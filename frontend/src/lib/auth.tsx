import { createContext, useCallback, useContext, useEffect, useMemo, useState, ReactNode } from "react";
import { api, onAuthEvent, post, refreshNetworkFailed, refreshSession, setToken, get } from "./api";
import { clearOfflineData, flushQueue } from "./offline";

export type Access = {
  state: string; has_access: boolean; is_admin: boolean; email_unverified: boolean;
  trial_started_at: string | null; trial_expires_at: string | null; subscription_expires_at: string | null;
  access_ends_at: string | null; seconds_remaining: number; trial_denied_reason: string | null;
  price_pesewas: number; currency: string;
};
export type User = { id: string; email: string; full_name: string; university: string | null; role: "student" | "admin"; email_verified: boolean; created_at: string; subscription: Access };

// Minimal identity snapshot (no tokens, no secrets) so a user who is OFFLINE at app start can still open their downloaded notes.
// Content access remains governed by each offline item's licence expiry; the server is authoritative whenever it is reachable.
const SNAP = "pharmd.lastUser";
const saveSnap = (u: User | null) => { try { u ? localStorage.setItem(SNAP, JSON.stringify(u)) : localStorage.removeItem(SNAP); } catch { /* storage unavailable */ } };
const loadSnap = (): User | null => { try { const r = localStorage.getItem(SNAP); return r ? (JSON.parse(r) as User) : null; } catch { return null; } };

type Ctx = {
  user: User | null; loading: boolean; offlineMode: boolean;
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
  const [offlineMode, setOfflineMode] = useState(false);

  const reload = useCallback(async () => {
    try { const u = await get<User>("/api/auth/me"); setUser(u); saveSnap(u); setOfflineMode(false); } catch { /* keep current */ }
  }, []);

  useEffect(() => {
    (async () => {
      if (await refreshSession()) { await reload(); }
      else if (refreshNetworkFailed()) { const s = loadSnap(); if (s) { setUser(s); setOfflineMode(true); } }
      else saveSnap(null);
      setLoading(false);
    })();
    return onAuthEvent((e) => {
      if (e.type === "signed_out") { setUser(null); saveSnap(null); }
      if (e.type === "subscription_required") { void reload(); }
    });
  }, [reload]);

  useEffect(() => {
    const on = () => { if (offlineMode) void (async () => { if (await refreshSession()) await reload(); })(); if (user) void flushQueue(); };
    window.addEventListener("online", on);
    if (user && navigator.onLine) void flushQueue();
    return () => window.removeEventListener("online", on);
  }, [user]);

  const login = useCallback(async (email: string, password: string) => {
    const r = await post<{ access_token: string; user: User }>("/api/auth/login", { email, password });
    setToken(r.access_token);
    setUser(r.user); saveSnap(r.user); setOfflineMode(false);
  }, []);

  const logout = useCallback(async () => {
    try { await post("/api/auth/logout"); } catch { /* ignore offline */ }
    setToken(null);
    await clearOfflineData(); // downloaded premium material is wiped on sign-out
    saveSnap(null); setOfflineMode(false);
    setUser(null);
  }, []);

  const value = useMemo(() => ({ user, loading, offlineMode, login, logout, reload, setUser }), [user, loading, offlineMode, login, logout, reload]);
  return <AuthCtx.Provider value={value}>{children}</AuthCtx.Provider>;
}
export { api };
