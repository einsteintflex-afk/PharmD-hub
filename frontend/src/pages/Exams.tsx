import { useCallback, useEffect, useRef, useState } from "react";
import { Link, Route, Routes, useNavigate, useParams } from "react-router-dom";
import { ApiError, del, get, post, put } from "../lib/api";
import { Badge, Empty, ErrorBox, Field, fmtDate, fmtDuration, PageHeader, Spinner, useCountdown, useQuery } from "../components/ui";

const EXAMS = { pasco: "PASCO", gppqe: "GPPQE" } as const;

function Home() {
  const nav = useNavigate();
  const [exam, setExam] = useState<"pasco" | "gppqe">("pasco");
  const [f, setF] = useState<any>({ count: 10, mode: "timed" });
  const [busy, setBusy] = useState(false); const [err, setErr] = useState("");
  const filt = useQuery(() => get<any>(`/api/exams/filters?exam=${exam}`), [exam]);
  const an = useQuery(() => get<any>("/api/exams/analytics"), []);
  const hist = useQuery(() => get<any[]>("/api/exams/attempts"), []);
  const set = (k: string, v: any) => setF((o: any) => ({ ...o, [k]: v === "" ? undefined : v }));
  const start = async () => {
    setBusy(true); setErr("");
    try { const body = { ...f, exam, count: Number(f.count), year: f.year ? Number(f.year) : undefined, time_limit_minutes: f.time_limit_minutes ? Number(f.time_limit_minutes) : undefined }; const a = await post<any>("/api/exams/start", body); nav(`/exams/take/${a.id}`); }
    catch (e) { setErr((e as Error).message); setBusy(false); }
  };
  return (
    <div className="space-y-5">
      <PageHeader title="Exam centre" subtitle="Practise PASCO and GPPQE style questions. Questions marked “original” were written for this platform." actions={<><Link className="btn-ghost" to="/exams/browse">Question bank</Link><Link className="btn-ghost" to="/exams/analytics">Analytics</Link></>} />
      <section className="card max-w-3xl space-y-3">
        <div role="tablist" aria-label="Examination" className="flex gap-2">{(["pasco", "gppqe"] as const).map((x) => <button key={x} role="tab" aria-selected={exam === x} className={exam === x ? "btn-primary" : "btn-ghost"} onClick={() => setExam(x)}>{EXAMS[x]}</button>)}</div>
        {filt.loading ? <Spinner /> : filt.error ? <ErrorBox error={filt.error} onRetry={filt.reload} /> : <>
          <p className="text-sm text-slate-600">{filt.data.count} questions available.</p>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            <Field label="Mode"><select className="input" value={f.mode} onChange={(e) => set("mode", e.target.value)}><option value="timed">Timed exam</option><option value="practice">Untimed practice</option></select></Field>
            <Field label="Questions"><input className="input" type="number" min={1} max={200} value={f.count} onChange={(e) => set("count", e.target.value)} /></Field>
            {f.mode === "timed" && <Field label="Time limit (min)" hint="Blank = 90 s per question"><input className="input" type="number" min={1} max={300} value={f.time_limit_minutes ?? ""} onChange={(e) => set("time_limit_minutes", e.target.value)} /></Field>}
            <Field label="Category"><select className="input" value={f.category ?? ""} onChange={(e) => set("category", e.target.value)}><option value="">All</option>{filt.data.categories.map((c: string) => <option key={c}>{c}</option>)}</select></Field>
            <Field label="Difficulty"><select className="input" value={f.difficulty ?? ""} onChange={(e) => set("difficulty", e.target.value)}><option value="">All</option>{filt.data.difficulties.map((c: string) => <option key={c}>{c}</option>)}</select></Field>
            <Field label="Year"><select className="input" value={f.year ?? ""} onChange={(e) => set("year", e.target.value)}><option value="">All</option>{filt.data.years.map((y: number) => <option key={y}>{y}</option>)}</select></Field>
            <Field label="Question type"><select className="input" value={f.qtypes?.[0] ?? ""} onChange={(e) => set("qtypes", e.target.value ? [e.target.value] : "")}><option value="">All</option><option value="mcq">MCQ</option><option value="structured">Structured</option><option value="case">Case</option></select></Field>
            <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={!!f.bookmarked_only} onChange={(e) => set("bookmarked_only", e.target.checked || "")} />Bookmarked only</label>
          </div>
          <button className="btn-teal" disabled={busy || !filt.data.count} onClick={start}>{busy ? "Starting…" : "Start"}</button>
          {err && <p role="alert" className="text-sm text-red-700">{err}</p>}</>}
      </section>
      <section className="card"><h2 className="mb-2">Previous attempts</h2>
        {hist.loading ? <Spinner /> : !hist.data?.length ? <Empty>No attempts yet.</Empty> :
          <div className="table-wrap"><table className="tbl"><thead><tr><th>Date</th><th>Exam</th><th>Mode</th><th>Score</th><th /></tr></thead><tbody>{hist.data.map((a) => <tr key={a.id}><td>{fmtDate(a.started_at)}</td><td>{a.exam.toUpperCase()}</td><td>{a.mode}</td><td>{a.submitted_at ? `${Math.round((a.score / a.max_score) * 100)}%` : <Badge tone="amber">In progress</Badge>}</td><td><Link className="underline" to={a.submitted_at ? `/exams/attempt/${a.id}` : `/exams/take/${a.id}`}>{a.submitted_at ? "Review" : "Resume"}</Link></td></tr>)}</tbody></table></div>}
        {an.data?.average_percent != null && <p className="mt-2 text-sm text-slate-600">Average {an.data.average_percent}% across {an.data.attempts} submitted attempts.</p>}
      </section>
    </div>
  );
}

function Take() {
  const { id } = useParams(); const nav = useNavigate();
  const { data: att, error, loading, reload } = useQuery(() => get<any>(`/api/exams/attempts/${id}`), [id]);
  const [answers, setAnswers] = useState<Record<string, any>>({}); const [idx, setIdx] = useState(0);
  const [submitting, setSubmitting] = useState(false); const [msg, setMsg] = useState("");
  const dirty = useRef(false); const left = useCountdown(att?.seconds_remaining ?? null);
  useEffect(() => { if (att) { if (att.submitted) nav(`/exams/attempt/${id}`, { replace: true }); else setAnswers(att.answers ?? {}); } }, [att, id, nav]);
  const submit = useCallback(async () => {
    setSubmitting(true);
    try { await post(`/api/exams/attempts/${id}/submit`, { answers }); nav(`/exams/attempt/${id}`, { replace: true }); }
    catch (e) { setMsg((e as Error).message); setSubmitting(false); }
  }, [answers, id, nav]);
  // autosave (debounced) and auto-submit at zero: the server is the authority on time
  useEffect(() => { if (!dirty.current) return; const t = setTimeout(() => { put(`/api/exams/attempts/${id}/answers`, { answers }).then(() => setMsg("")).catch((e: ApiError) => { if (e.status === 409) nav(`/exams/attempt/${id}`, { replace: true }); else setMsg("Offline or save failed: your answers are kept on screen; they will be saved on the next change or on submit."); }); dirty.current = false; }, 600); return () => clearTimeout(t); }, [answers, id, nav]);
  useEffect(() => { if (att?.seconds_remaining != null && left <= 0 && !submitting) void submit(); }, [left]); // eslint-disable-line
  if (loading) return <Spinner />;
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  if (!att || att.submitted) return null;
  const q = att.questions[idx]; const a = answers[q.id];
  const pick = (i: number) => { dirty.current = true; setAnswers((o) => { if (q.multi) { const cur: number[] = Array.isArray(o[q.id]) ? o[q.id] : []; return { ...o, [q.id]: cur.includes(i) ? cur.filter((x) => x !== i) : [...cur, i] }; } return { ...o, [q.id]: [i] }; }); };
  const answered = att.questions.filter((x: any) => answers[x.id] != null && (!Array.isArray(answers[x.id]) || answers[x.id].length)).length;
  const bm = async () => { try { await put("/api/bookmarks", { kind: "question", ref_id: q.id }); setMsg("Question bookmarked."); } catch (e) { setMsg((e as Error).message); } };
  return (
    <div>
      <div className="sticky top-0 z-10 -mx-4 mb-3 flex items-center justify-between border-b border-slate-200 bg-white/95 px-4 py-2 backdrop-blur md:-mx-0 md:rounded-xl md:border">
        <div className="text-sm"><b>{EXAMS[att.exam as "pasco"]}</b> · Question {idx + 1}/{att.questions.length} · {answered} answered</div>
        {att.seconds_remaining != null && <div role="timer" aria-live="off" data-testid="exam-timer" className={`font-mono text-lg font-bold ${left < 60 ? "text-red-600" : "text-navy-800"}`}>{fmtDuration(Math.max(0, left))}</div>}
      </div>
      <article className="card" aria-labelledby="stem">
        <div className="mb-2 flex flex-wrap gap-2"><Badge tone="navy">{q.category}</Badge><Badge>{q.difficulty}</Badge>{q.year && <Badge>{q.year}</Badge>}{q.is_original && <Badge tone="teal">Original practice question</Badge>}</div>
        <p id="stem" className="whitespace-pre-line text-base font-medium">{q.stem}</p>
        {q.qtype === "mcq" ? (
          <fieldset className="mt-3 space-y-2"><legend className="text-xs text-slate-500">{q.multi ? "Select all that apply" : "Select one answer"}</legend>
            {q.options.map((o: string, i: number) => { const on = Array.isArray(a) && a.includes(i); return (
              <label key={i} className={`flex min-h-[44px] cursor-pointer items-start gap-3 rounded-xl border p-3 text-sm ${on ? "border-teal-500 bg-teal-50" : "border-slate-200 hover:bg-slate-50"}`}>
                <input className="mt-0.5" type={q.multi ? "checkbox" : "radio"} name={q.id} checked={on} onChange={() => pick(i)} /><span><b>{String.fromCharCode(65 + i)}.</b> {o}</span></label>); })}</fieldset>
        ) : (
          <div className="mt-3 rounded-xl bg-slate-50 p-3 text-sm"><p>Write your answer on paper or mentally, then submit. After submission you will see the model answer and mark yourself against each marking point.</p>
            <p className="mt-1 text-slate-500">Structured and case questions are self-marked after review.</p></div>)}
      </article>
      {msg && <p role="status" className="mt-2 text-sm text-slate-600">{msg}</p>}
      <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex gap-2"><button className="btn-ghost" disabled={idx === 0} onClick={() => setIdx(idx - 1)}>← Previous</button><button className="btn-ghost" disabled={idx === att.questions.length - 1} onClick={() => setIdx(idx + 1)}>Next →</button><button className="btn-ghost" onClick={bm}>🔖</button></div>
        <button className="btn-teal" disabled={submitting} onClick={() => { if (answered === att.questions.length || confirm(`${att.questions.length - answered} unanswered. Submit anyway?`)) void submit(); }}>{submitting ? "Submitting…" : "Submit"}</button>
      </div>
      <nav aria-label="Question navigator" className="mt-4 flex flex-wrap gap-1">{att.questions.map((x: any, i: number) => { const done = answers[x.id] != null && (!Array.isArray(answers[x.id]) || answers[x.id].length); return <button key={x.id} aria-label={`Question ${i + 1}${done ? ", answered" : ""}`} aria-current={i === idx} onClick={() => setIdx(i)} className={`h-9 w-9 rounded-lg text-xs font-semibold ${i === idx ? "bg-navy-800 text-white" : done ? "bg-teal-100 text-teal-800" : "bg-slate-100"}`}>{i + 1}</button>; })}</nav>
    </div>
  );
}

function Result() {
  const { id } = useParams();
  const { data: att, error, loading, reload } = useQuery(() => get<any>(`/api/exams/attempts/${id}`), [id]);
  const [marks, setMarks] = useState<Record<string, number>>({}); const [saved, setSaved] = useState(false);
  if (loading) return <Spinner />;
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  if (!att.submitted) return <Take />;
  const pct = att.max_score ? Math.round((att.score / att.max_score) * 100) : 0;
  return (
    <div className="space-y-4">
      <PageHeader title={`${att.exam.toUpperCase()} result`} actions={<Link className="btn-ghost" to="/exams">Back to exam centre</Link>} />
      <div className="card flex flex-wrap items-center gap-6">
        <div className="text-center"><div className="text-4xl font-extrabold text-navy-800" data-testid="score">{pct}%</div><div className="text-xs text-slate-500">{att.score} / {att.max_score} {att.expired && "· time expired"}</div></div>
        <div className="min-w-[200px] flex-1 space-y-2">{Object.entries(att.breakdown ?? {}).map(([k, v]: any) => <div key={k}><div className="flex justify-between text-xs"><span>{k}</span><span>{v.percent}%</span></div><div className="h-2 rounded-full bg-slate-100"><div className="h-2 rounded-full bg-teal-500" style={{ width: `${v.percent}%` }} /></div></div>)}</div>
      </div>
      <p className="text-xs text-slate-500">Structured/case items are scored from your self-marking in the last submit; scores for those items show 0 until you mark them below and re-open this review.</p>
      <ol className="space-y-3">{att.questions.map((q: any, i: number) => {
        const mcq = q.qtype === "mcq"; const yours: number[] = Array.isArray(q.your_answer) ? q.your_answer : [];
        const order: number[] = q.shown_order ?? q.options.map((_: any, k: number) => k); const picked = yours.map((p) => order[p]);
        const ok = mcq && picked.length && [...picked].sort().join() === [...q.correct].sort().join();
        return (
          <li key={q.id} className="card"><div className="flex items-start justify-between gap-2"><p className="font-medium">{i + 1}. {q.stem}</p>{mcq && (ok ? <Badge tone="green">Correct</Badge> : <Badge tone="red">{picked.length ? "Incorrect" : "Unanswered"}</Badge>)}</div>
            {mcq ? <ul className="mt-2 space-y-1 text-sm">{q.options.map((o: string, j: number) => { const orig = order[j]; const isC = q.correct.includes(orig); const isP = picked.includes(orig); return <li key={j} className={`rounded-lg px-2 py-1 ${isC ? "bg-green-50 text-green-800" : isP ? "bg-red-50 text-red-800" : ""}`}>{String.fromCharCode(65 + j)}. {o} {isC && "✓"} {isP && !isC && "✗ (your answer)"}</li>; })}</ul> :
              <div className="mt-2 rounded-lg bg-slate-50 p-3 text-sm"><b>Model answer</b><p className="whitespace-pre-line">{q.model_answer}</p>{q.marking_points?.length > 0 && <><b className="mt-2 block">Marking points ({q.marking_points.length})</b><ul className="list-disc pl-5">{q.marking_points.map((m: string, k: number) => <li key={k}>{m}</li>)}</ul></>}</div>}
            {q.explanation && <p className="mt-2 rounded-lg bg-teal-50 p-2 text-sm"><b>Explanation:</b> {q.explanation}</p>}
            {q.references?.length > 0 && <p className="mt-1 text-xs text-slate-500">Refs: {q.references.join("; ")}</p>}
          </li>); })}</ol>
    </div>
  );
}

function Browse() {
  const [f, setF] = useState<any>({ exam: "pasco" });
  const filt = useQuery(() => get<any>(`/api/exams/filters?exam=${f.exam}`), [f.exam]);
  const qs = useQuery(() => get<any[]>(`/api/exams/questions?${new URLSearchParams(Object.entries(f).filter(([, v]) => v) as any)}`), [JSON.stringify(f)]);
  const [open, setOpen] = useState<Record<string, any>>({}); const [sel, setSel] = useState<Record<string, number[]>>({});
  const set = (k: string, v: any) => setF((o: any) => ({ ...o, [k]: v || undefined }));
  const check = async (q: any) => { try { setOpen({ ...open, [q.id]: await post(`/api/exams/questions/${q.id}/check`, { answer: sel[q.id] ?? [] }) }); } catch (e) { alert((e as Error).message); } };
  const bm = (q: any) => put("/api/bookmarks", { kind: "question", ref_id: q.id }).catch((e) => alert(e.message));
  return (
    <div>
      <PageHeader title="Question bank" subtitle="Browse, bookmark and check answers one at a time." actions={<Link className="btn-ghost" to="/exams">Exam centre</Link>} />
      <div className="mb-4 grid gap-2 sm:grid-cols-4">
        <select aria-label="Exam" className="input" value={f.exam} onChange={(e) => set("exam", e.target.value)}><option value="pasco">PASCO</option><option value="gppqe">GPPQE</option></select>
        <select aria-label="Category" className="input" value={f.category ?? ""} onChange={(e) => set("category", e.target.value)}><option value="">All categories</option>{filt.data?.categories.map((c: string) => <option key={c}>{c}</option>)}</select>
        <select aria-label="Year" className="input" value={f.year ?? ""} onChange={(e) => set("year", e.target.value)}><option value="">All years</option>{filt.data?.years.map((y: number) => <option key={y}>{y}</option>)}</select>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={!!f.bookmarked} onChange={(e) => set("bookmarked", e.target.checked ? "true" : "")} />Bookmarked</label>
      </div>
      {qs.loading ? <Spinner /> : qs.error ? <ErrorBox error={qs.error} onRetry={qs.reload} /> : !qs.data!.length ? <Empty>No questions match.</Empty> :
        <ol className="space-y-3">{qs.data!.map((q, i) => { const r = open[q.id]; return (
          <li key={q.id} className="card"><div className="mb-1 flex flex-wrap gap-2"><Badge tone="navy">{q.category}</Badge><Badge>{q.qtype}</Badge>{q.year && <Badge>{q.year}</Badge>}{q.is_original && <Badge tone="teal">Original</Badge>}</div>
            <p className="font-medium">{i + 1}. {q.stem}</p>
            {q.qtype === "mcq" && <div className="mt-2 space-y-1">{q.options.map((o: string, j: number) => <label key={j} className="flex items-start gap-2 text-sm"><input type={q.multi ? "checkbox" : "radio"} name={q.id} onChange={(e) => setSel((s) => ({ ...s, [q.id]: q.multi ? (e.target.checked ? [...(s[q.id] ?? []), j] : (s[q.id] ?? []).filter((x) => x !== j)) : [j] }))} />{String.fromCharCode(65 + j)}. {o}</label>)}</div>}
            <div className="mt-2 flex gap-2"><button className="btn-ghost !min-h-[36px] !py-1" onClick={() => check(q)}>Check answer</button><button className="btn-ghost !min-h-[36px] !py-1" onClick={() => bm(q)}>🔖 Bookmark</button></div>
            {r && <div className="mt-2 rounded-lg bg-teal-50 p-2 text-sm">{r.is_correct != null && <b>{r.is_correct ? "Correct. " : "Not quite. "}</b>}{q.qtype === "mcq" ? `Answer: ${r.correct.map((c: number) => String.fromCharCode(65 + c)).join(", ")}. ` : r.model_answer} {r.explanation}</div>}
          </li>); })}</ol>}
    </div>
  );
}

function Analytics() {
  const { data, error, loading, reload } = useQuery(() => get<any>("/api/exams/analytics"), []);
  if (loading) return <Spinner />;
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  const t = data.trend.slice(-20); const W = 600, H = 160;
  return (
    <div className="space-y-4"><PageHeader title="Exam analytics" actions={<Link className="btn-ghost" to="/exams">Exam centre</Link>} />
      {!data.attempts ? <Empty>Submit an exam to see analytics. Nothing is shown until you have real results.</Empty> : <>
        <div className="grid grid-cols-3 gap-3">{[["Attempts", data.attempts], ["Average", `${data.average_percent}%`], ["Best", `${data.best_percent}%`]].map(([l, v]) => <div key={l as string} className="card text-center"><div className="text-2xl font-bold text-navy-800">{v}</div><div className="text-xs text-slate-500">{l}</div></div>)}</div>
        <section className="card"><h2 className="mb-2">Score trend</h2>
          <svg role="img" aria-label="Score trend chart" viewBox={`0 0 ${W} ${H}`} className="w-full"><line x1="30" y1="10" x2="30" y2={H - 20} stroke="#cbd5e1" /><line x1="30" y1={H - 20} x2={W - 10} y2={H - 20} stroke="#cbd5e1" />
            {[0, 50, 100].map((v) => <text key={v} x="2" y={H - 20 - (v / 100) * (H - 30) + 4} fontSize="10" fill="#64748b">{v}</text>)}
            <polyline fill="none" stroke="#0E9AA7" strokeWidth="2" points={t.map((p: any, i: number) => `${30 + (t.length === 1 ? 0.5 : i / (t.length - 1)) * (W - 50)},${H - 20 - (p.percent / 100) * (H - 30)}`).join(" ")} />
            {t.map((p: any, i: number) => <circle key={p.id} cx={30 + (t.length === 1 ? 0.5 : i / (t.length - 1)) * (W - 50)} cy={H - 20 - (p.percent / 100) * (H - 30)} r="3.5" fill="#0B2447" />)}</svg></section>
        <section className="card"><h2 className="mb-2">By category (weakest first)</h2><ul className="space-y-2">{data.by_category.map((c: any) => <li key={c.category}><div className="flex justify-between text-sm"><span>{c.category}</span><span>{c.percent}%</span></div><div className="h-2 rounded-full bg-slate-100"><div className={`h-2 rounded-full ${c.percent < 50 ? "bg-red-400" : "bg-teal-500"}`} style={{ width: `${c.percent}%` }} /></div></li>)}</ul></section></>}
    </div>
  );
}

export default function Exams() {
  return <Routes><Route index element={<Home />} /><Route path="take/:id" element={<Take />} /><Route path="attempt/:id" element={<Result />} /><Route path="browse" element={<Browse />} /><Route path="analytics" element={<Analytics />} /></Routes>;
}
