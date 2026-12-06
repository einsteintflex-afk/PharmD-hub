import { FormEvent, ReactNode, useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { ApiError, post } from "../lib/api";
import { useAuth } from "../lib/auth";
import { Field } from "../components/ui";

function Shell({ title, children, footer }: { title: string; children: ReactNode; footer?: ReactNode }) {
  return (
    <div className="flex min-h-screen items-center justify-center bg-gradient-to-br from-navy-800 to-navy-600 p-4">
      <div className="w-full max-w-md">
        <div className="mb-6 text-center text-white">
          <div className="mx-auto mb-3 flex h-14 w-14 items-center justify-center rounded-2xl bg-teal-500 text-3xl">℞</div>
          <div className="text-2xl font-bold">PharmD Clinical Hub</div>
          <div className="text-sm text-navy-200">Clinical pharmacy education · PASCO · GPPQE</div>
        </div>
        <div className="card"><h1 className="mb-4">{title}</h1>{children}</div>
        {footer && <div className="mt-4 text-center text-sm text-navy-100">{footer}</div>}
      </div>
    </div>
  );
}

function useForm() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const run = async (fn: () => Promise<void>) => { setBusy(true); setError(null); try { await fn(); } catch (e) { setError(e instanceof ApiError ? e : new ApiError(0, String(e))); } finally { setBusy(false); } };
  return { busy, error, run, setError };
}
const Err = ({ e }: { e: ApiError | null }) => (e ? <div role="alert" className="mb-3 rounded-lg bg-red-50 p-3 text-sm text-red-700">{e.message}</div> : null);
const fieldErr = (e: ApiError | null, f: string) => e?.fields?.find((x) => x.field === f)?.message;

export function Login() {
  const { login } = useAuth(); const nav = useNavigate(); const f = useForm();
  const [email, setEmail] = useState(""); const [password, setPassword] = useState("");
  const submit = (e: FormEvent) => { e.preventDefault(); void f.run(async () => { await login(email, password); nav("/"); }); };
  return (
    <Shell title="Sign in" footer={<>New here? <Link className="font-semibold underline" to="/register">Create an account: 5 days free</Link></>}>
      <form onSubmit={submit} className="space-y-4" noValidate>
        <Err e={f.error} />
        <Field label="E-mail"><input className="input" type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} /></Field>
        <Field label="Password"><input className="input" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
        <button className="btn-primary w-full" disabled={f.busy || !email || !password}>{f.busy ? "Signing in…" : "Sign in"}</button>
        <div className="text-center text-sm"><Link className="text-teal-700 underline" to="/forgot-password">Forgot your password?</Link></div>
      </form>
    </Shell>
  );
}

export function Register() {
  const f = useForm(); const [done, setDone] = useState(false);
  const [v, setV] = useState({ full_name: "", email: "", password: "", university: "" });
  const set = (k: string) => (e: any) => setV({ ...v, [k]: e.target.value });
  const submit = (e: FormEvent) => { e.preventDefault(); void f.run(async () => { await post("/api/auth/register", { ...v, university: v.university || null }); setDone(true); }); };
  if (done) return <Shell title="Check your e-mail" footer={<Link className="underline" to="/login">Back to sign in</Link>}><p className="text-sm text-slate-600" data-testid="register-done">If this e-mail can be registered, we have sent a verification link. Verifying starts your <b>5-day free trial</b> with full access to everything.</p></Shell>;
  return (
    <Shell title="Create your account" footer={<>Already registered? <Link className="font-semibold underline" to="/login">Sign in</Link></>}>
      <form onSubmit={submit} className="space-y-4" noValidate>
        <Err e={f.error} />
        <Field label="Full name" error={fieldErr(f.error, "full_name")}><input className="input" autoComplete="name" required value={v.full_name} onChange={set("full_name")} /></Field>
        <Field label="E-mail" error={fieldErr(f.error, "email")}><input className="input" type="email" autoComplete="email" required value={v.email} onChange={set("email")} /></Field>
        <Field label="University (optional)"><input className="input" value={v.university} onChange={set("university")} /></Field>
        <Field label="Password" hint="At least 10 characters with a letter and a digit" error={fieldErr(f.error, "password")}><input className="input" type="password" autoComplete="new-password" required value={v.password} onChange={set("password")} /></Field>
        <button className="btn-teal w-full" disabled={f.busy}>{f.busy ? "Creating…" : "Create account"}</button>
        <p className="text-xs text-slate-500">One free 5-day trial per person. It starts when you verify your e-mail.</p>
      </form>
    </Shell>
  );
}

export function VerifyEmail() {
  const [sp] = useSearchParams(); const [state, setState] = useState<"working" | "ok" | "err">("working"); const [msg, setMsg] = useState(""); const [info, setInfo] = useState<any>(null);
  useEffect(() => {
    const token = sp.get("token");
    if (!token) { setState("err"); setMsg("This link is missing its token."); return; }
    post("/api/auth/verify-email", { token }).then((r) => { setInfo(r); setState("ok"); }).catch((e) => { setMsg(e.message); setState("err"); });
  }, [sp]);
  return (
    <Shell title="E-mail verification" footer={<Link className="underline" to="/login">Go to sign in</Link>}>
      {state === "working" && <p>Verifying…</p>}
      {state === "ok" && <p data-testid="verified" className="text-sm text-slate-700">✅ E-mail verified. {info?.trial_granted ? "Your 5-day free trial has started." : info?.trial_denied_reason ? `Note: ${info.trial_denied_reason}. You can subscribe for full access.` : ""}</p>}
      {state === "err" && <p role="alert" className="text-sm text-red-700">{msg}</p>}
    </Shell>
  );
}

export function ForgotPassword() {
  const f = useForm(); const [email, setEmail] = useState(""); const [sent, setSent] = useState(false);
  return (
    <Shell title="Reset password" footer={<Link className="underline" to="/login">Back to sign in</Link>}>
      {sent ? <p className="text-sm" data-testid="reset-sent">If an account exists for that e-mail, a reset link has been sent.</p> :
        <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); void f.run(async () => { await post("/api/auth/forgot-password", { email }); setSent(true); }); }}>
          <Err e={f.error} />
          <Field label="E-mail"><input className="input" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></Field>
          <button className="btn-primary w-full" disabled={f.busy}>Send reset link</button>
        </form>}
    </Shell>
  );
}

export function ResetPassword({ invite = false }: { invite?: boolean }) {
  const [sp] = useSearchParams(); const f = useForm(); const nav = useNavigate(); const [pw, setPw] = useState(""); const [name, setName] = useState(""); const [done, setDone] = useState(false);
  const token = sp.get("token") || "";
  const submit = (e: FormEvent) => { e.preventDefault(); void f.run(async () => { await post(invite ? "/api/auth/accept-invite" : "/api/auth/reset-password", invite ? { token, password: pw, full_name: name } : { token, password: pw }); setDone(true); setTimeout(() => nav("/login"), 1500); }); };
  return (
    <Shell title={invite ? "Accept administrator invitation" : "Choose a new password"}>
      {done ? <p data-testid="reset-done">Done. Redirecting to sign in…</p> :
        <form onSubmit={submit} className="space-y-4">
          <Err e={f.error} />
          {invite && <Field label="Full name"><input className="input" required value={name} onChange={(e) => setName(e.target.value)} /></Field>}
          <Field label="New password" hint="At least 10 characters with a letter and a digit"><input className="input" type="password" autoComplete="new-password" required value={pw} onChange={(e) => setPw(e.target.value)} /></Field>
          <button className="btn-primary w-full" disabled={f.busy || !token}>Save password</button>
        </form>}
    </Shell>
  );
}
