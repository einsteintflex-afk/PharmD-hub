import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError, downloadFile, get, openPdfPreview, put, del } from "../lib/api";
import { useAuth } from "../lib/auth";
import { enqueue, readOffline, saveTopicOffline } from "../lib/offline";
import TopicContent, { SECTION_LABELS } from "../components/TopicContent";
import { Badge, ErrorBox, Spinner, useQuery } from "../components/ui";

export default function TopicPage() {
  const { slug } = useParams(); const { user, reload } = useAuth();
  const [fromOffline, setFromOffline] = useState(false);
  const { data: t, error, loading, reload: refetch, setData } = useQuery<any>(async () => {
    try { const d = await get<any>(`/api/topics/${slug}`); setFromOffline(false); return d; }
    catch (e) {
      if (e instanceof ApiError && e.status === 0 && user) { // offline: fall back to the downloaded copy if its licence is valid
        const it = await readOffline(user.id, "topic", slug!);
        if (it) { setFromOffline(true); return it.data; }
      }
      throw e;
    }
  }, [slug]);
  const [msg, setMsg] = useState("");
  useEffect(() => { setMsg(""); }, [slug]);
  if (loading) return <Spinner />;
  if (error) return <ErrorBox error={error} onRetry={refetch} />;
  if (!t) return null;
  const empty = t.content_level === "outline";
  const toggleBm = async () => {
    const next = !t.bookmarked; setData({ ...t, bookmarked: next });
    try { next ? await put("/api/bookmarks", { kind: "topic", ref_id: t.id }) : await del(`/api/bookmarks?kind=topic&ref_id=${t.id}`); }
    catch (e) { if (e instanceof ApiError && e.status === 0) await enqueue({ type: next ? "bookmark_add" : "bookmark_remove", kind: "topic", ref_id: t.id }); else { setData(t); setMsg((e as Error).message); } }
  };
  const complete = async () => {
    const next = !t.completed; setData({ ...t, completed: next });
    try { await put(`/api/topics/${slug}/progress`, { completed: next }); }
    catch (e) { if (e instanceof ApiError && e.status === 0) { await enqueue({ type: "progress", topic_slug: slug, completed: next }); setMsg("Saved offline: will sync when you reconnect."); } else setMsg((e as Error).message); }
  };
  const save = async () => { try { await saveTopicOffline(user!.id, slug!, user!.subscription.access_ends_at, true); setMsg("Saved for offline reading (licence is limited to 7 days or your access period)."); } catch (e) { setMsg((e as Error).message); } };
  const onRead = (k: string) => { if (!fromOffline) void put(`/api/topics/${slug}/progress`, { sections_read: [k] }).catch(() => enqueue({ type: "progress", topic_slug: slug, sections_read: [k] })); };
  const pdfName = `${slug}.pdf`;

  return (
    <article>
      <nav aria-label="Breadcrumb" className="mb-2 text-sm text-slate-500"><Link className="hover:underline" to="/rotations">Rotations</Link> / <Link className="hover:underline" to={`/rotations/${t.rotation.slug}`}>{t.rotation.name}</Link></nav>
      <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div><h1>{t.title}</h1><div className="mt-1 flex flex-wrap gap-2"><Badge tone="navy">{t.specialty}</Badge><Badge tone={empty ? "slate" : "teal"}>{empty ? "In preparation" : `v${t.version}`}</Badge>{fromOffline && <Badge tone="amber">Offline copy</Badge>}</div></div>
        <div className="flex flex-wrap gap-2">
          <button className="btn-ghost" onClick={toggleBm} aria-pressed={t.bookmarked}>{t.bookmarked ? "🔖 Bookmarked" : "🔖 Bookmark"}</button>
          <button className="btn-ghost" onClick={complete} aria-pressed={t.completed}>{t.completed ? "✅ Completed" : "Mark complete"}</button>
        </div>
      </div>
      {msg && <div role="status" className="mb-3 rounded-lg bg-teal-50 p-2 text-sm text-teal-800">{msg}</div>}
      {t.summary && <p className="card mb-4 text-slate-700">{t.summary}</p>}
      {!empty && !fromOffline && (
        <div className="mb-4 flex flex-wrap gap-2" aria-label="PDF notes">
          <button className="btn-primary" onClick={() => downloadFile(`/api/topics/${slug}/pdf`, pdfName).catch((e) => setMsg(e.message))}>⬇ Download PDF notes</button>
          <button className="btn-ghost" onClick={() => openPdfPreview(`/api/topics/${slug}/pdf?preview=true`).catch((e) => setMsg(e.message))}>👁 Preview PDF</button>
          <button className="btn-ghost" onClick={save}>📲 Save for offline</button>
        </div>)}
      {empty ? (
        <div className="card">
          <h2>Notes for this topic are in preparation</h2>
          <p className="mt-1 text-sm text-slate-600">This topic is in the catalogue but its notes have not been authored yet. No content is fabricated: administrators add reviewed notes through the content editor or import workflow. Every topic follows the 28-part learning format:</p>
          <ol className="mt-3 grid list-decimal gap-x-6 pl-5 text-sm text-slate-600 sm:grid-cols-2">{Object.values(SECTION_LABELS).map((l) => <li key={l}>{l}</li>)}</ol>
        </div>
      ) : <TopicContent content={t.content} order={t.section_order ?? Object.keys(SECTION_LABELS)} onRead={onRead} />}
      <p className="mt-6 text-xs text-slate-500">Educational use only. Verify doses and protocols against current national guidelines and product labelling before clinical use. All patient cases are fictional.</p>
    </article>
  );
}
