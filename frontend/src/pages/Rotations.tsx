import { Link } from "react-router-dom";
import { get } from "../lib/api";
import { ErrorBox, PageHeader, Spinner, useQuery } from "../components/ui";

const ICON: Record<string, string> = { "heart-pulse": "🫀", baby: "🤰", child: "🧒", siren: "🚑", scalpel: "🔪", clipboard: "📋", brain: "🧠" };

export default function Rotations() {
  const { data, error, loading, reload } = useQuery(() => get<any[]>("/api/rotations"), []);
  if (loading) return <Spinner />;
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  return (
    <div>
      <PageHeader title="Clinical rotations" subtitle="Seven rotations with a full topic catalogue. Topics marked “in preparation” are catalogued and ready for content." />
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {data!.map((r) => (
          <Link key={r.id} to={`/rotations/${r.slug}`} className="card transition hover:-translate-y-0.5 hover:shadow-lg">
            <div className="flex items-center gap-3"><span className="flex h-12 w-12 items-center justify-center rounded-2xl bg-teal-50 text-2xl" aria-hidden>{ICON[r.icon] ?? "🩺"}</span><h2>{r.name}</h2></div>
            <p className="mt-2 text-sm text-slate-600">{r.description}</p>
            <div className="mt-3 flex justify-between text-xs text-slate-500"><span>{r.topic_count} topics · {r.complete_topics} complete</span><span>{r.completed_by_me} done</span></div>
          </Link>))}
      </div>
    </div>
  );
}
