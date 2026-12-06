import { Link } from "react-router-dom";
import { get } from "../lib/api";
import { useAuth } from "../lib/auth";
import { Badge, ErrorBox, fmtDate, fmtDuration, PageHeader, Spinner, STATE_LABEL, useCountdown, useQuery, Empty } from "../components/ui";

export default function Dashboard() {
  const { user } = useAuth();
  const { data: d, error, loading, reload } = useQuery(() => get<any>("/api/dashboard"), []);
  const left = useCountdown(d?.access?.state === "trial_active" ? d.access.seconds_remaining : null);
  if (loading) return <Spinner />;
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  const a = d.access;
  return (
    <div className="space-y-5">
      <PageHeader title={`Welcome, ${user?.full_name.split(" ")[0]}`} subtitle="Pick up where you left off." />
      <div className="grid gap-4 md:grid-cols-3">
        <div className="card md:col-span-1" data-testid="sub-card">
          <div className="text-xs font-semibold uppercase text-slate-500">Subscription</div>
          <div className="mt-1 flex items-center gap-2"><span className="text-lg font-bold text-navy-800">{STATE_LABEL[a.state]}</span><Badge tone={a.has_access ? "green" : "amber"}>{a.has_access ? "Full access" : "Locked"}</Badge></div>
          {a.state === "trial_active" && <p className="mt-1 text-sm">Time left: <b data-testid="countdown">{fmtDuration(left)}</b> (ends {fmtDate(a.trial_expires_at)})</p>}
          {a.state === "paid_active" && !a.is_admin && <p className="mt-1 text-sm">Active until <b>{fmtDate(a.subscription_expires_at)}</b></p>}
          {!a.has_access && <Link className="btn-teal mt-3" to="/subscription">Subscribe · GH₵79.90</Link>}
          {a.has_access && !a.is_admin && <Link className="btn-ghost mt-3" to="/subscription">Manage / renew</Link>}
        </div>
        <div className="card md:col-span-2">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            {[["Topics studied", d.stats.topics_studied], ["Completed", `${d.stats.topics_completed}/${d.stats.topics_total}`], ["Exams taken", d.stats.exams_taken], ["Avg score", d.stats.average_score != null ? `${d.stats.average_score}%` : "—"]].map(([l, v]) => (
              <div key={l as string} className="rounded-xl bg-navy-50 p-3 text-center"><div className="text-xl font-bold text-navy-800">{v}</div><div className="text-xs text-slate-500">{l}</div></div>))}
          </div>
          <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-4">
            <Link className="btn-ghost" to="/calculators">🧮 Calculators</Link><Link className="btn-ghost" to="/interactions">⚠️ Interactions</Link>
            <Link className="btn-ghost" to="/exams">📝 Practice exam</Link><Link className="btn-ghost" to="/drugs">💊 Drug library</Link>
          </div>
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <section className="card"><h2 className="mb-3">Rotation progress</h2>
          <ul className="space-y-3">{d.rotation_progress.map((r: any) => (
            <li key={r.slug}><div className="flex justify-between text-sm"><Link className="font-medium hover:underline" to={`/rotations/${r.slug}`}>{r.name}</Link><span className="text-slate-500">{r.completed}/{r.total}</span></div>
              <div className="mt-1 h-2 rounded-full bg-slate-100" role="progressbar" aria-valuenow={r.completed} aria-valuemax={r.total} aria-label={`${r.name} progress`}><div className="h-2 rounded-full bg-teal-500" style={{ width: `${r.total ? (r.completed / r.total) * 100 : 0}%` }} /></div></li>))}</ul></section>
        <section className="card"><h2 className="mb-3">Recently studied</h2>
          {d.recent_topics.length ? <ul className="divide-y divide-slate-100">{d.recent_topics.map((t: any) => <li key={t.slug} className="flex items-center justify-between py-2 text-sm"><Link className="font-medium hover:underline" to={`/topics/${t.slug}`}>{t.title}</Link>{t.completed && <Badge tone="green">Done</Badge>}</li>)}</ul> : <Empty>Nothing yet: open a topic from <Link className="underline" to="/rotations">Rotations</Link>.</Empty>}</section>
        <section className="card"><h2 className="mb-3">Bookmarks</h2>
          {d.bookmarks.length ? <ul className="divide-y divide-slate-100">{d.bookmarks.map((b: any) => <li key={b.kind + b.id} className="py-2 text-sm">{b.kind === "topic" ? <Link className="hover:underline" to={`/topics/${b.slug}`}>🔖 {b.title}</Link> : <span>❓ {b.title}</span>}</li>)}</ul> : <Empty>No bookmarks yet.</Empty>}</section>
        <section className="card"><h2 className="mb-3">Recent examinations</h2>
          {d.recent_attempts.length ? <ul className="divide-y divide-slate-100">{d.recent_attempts.map((x: any) => <li key={x.id} className="flex justify-between py-2 text-sm"><Link className="hover:underline" to={`/exams/attempt/${x.id}`}>{x.exam.toUpperCase()} · {fmtDate(x.submitted_at)}</Link><b>{Math.round((x.score / x.max_score) * 100)}%</b></li>)}</ul> : <Empty>No exams yet. <Link className="underline" to="/exams">Start one</Link>.</Empty>}</section>
        <section className="card"><h2 className="mb-3">Recently published guidelines</h2>
          <ul className="divide-y divide-slate-100">{d.guidelines.map((g: any) => <li key={g.id} className="py-2 text-sm"><a className="font-medium text-teal-700 hover:underline" href={g.source_url} target="_blank" rel="noopener noreferrer">{g.title}</a><div className="text-xs text-slate-500">{g.organisation} {g.published_on ? `· ${g.published_on}` : ""}</div></li>)}</ul></section>
        <section className="card"><h2 className="mb-3">Latest news</h2>
          {d.news.length ? <ul className="divide-y divide-slate-100">{d.news.map((n: any) => <li key={n.id} className="py-2 text-sm"><a className="font-medium text-teal-700 hover:underline" href={n.url} target="_blank" rel="noopener noreferrer">{n.title}</a><div className="text-xs text-slate-500">{n.source_name} · {fmtDate(n.published_at)}</div></li>)}</ul> : <Empty>No news has been fetched yet. An administrator can configure feeds.</Empty>}</section>
      </div>
    </div>
  );
}
