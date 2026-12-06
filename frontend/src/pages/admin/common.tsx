import { ReactNode, useState } from "react";
export { useQuery, Spinner, ErrorBox, Badge, Empty, Field, PageHeader, fmtDate, fmtDateTime, ghs, statusTone } from "../../components/ui";

export function Msg({ ok, err }: { ok?: string; err?: string }) {
  return <>{err && <p role="alert" className="rounded-lg bg-red-50 p-2 text-sm text-red-700">{err}</p>}{ok && <p role="status" className="rounded-lg bg-teal-50 p-2 text-sm text-teal-800">{ok}</p>}</>;
}
/** Run an async action with busy/ok/err state. */
export function useAction() {
  const [busy, setBusy] = useState(false); const [ok, setOk] = useState(""); const [err, setErr] = useState("");
  const run = async (fn: () => Promise<any>, okMsg = "Saved.") => { setBusy(true); setOk(""); setErr(""); try { const r = await fn(); setOk(okMsg); return r; } catch (e) { setErr((e as Error).message); } finally { setBusy(false); } };
  return { busy, ok, err, run, setErr, setOk };
}
export const Section = ({ title, children, actions }: { title: string; children: ReactNode; actions?: ReactNode }) => (
  <section className="card"><div className="mb-3 flex flex-wrap items-center justify-between gap-2"><h2>{title}</h2>{actions}</div>{children}</section>
);
export const Table = ({ head, children }: { head: string[]; children: ReactNode }) => (
  <div className="table-wrap"><table className="tbl"><thead><tr>{head.map((h) => <th key={h}>{h}</th>)}</tr></thead><tbody>{children}</tbody></table></div>
);
/** Parse "a, b, c" or lines into a trimmed non-empty list. */
export const lines = (s: string) => s.split("\n").map((x) => x.trim()).filter(Boolean);
