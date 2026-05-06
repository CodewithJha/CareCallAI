import Link from "next/link";
import { fetchCall } from "@/lib/api";

export const dynamic = "force-dynamic";

export default async function CallDetail({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  let data: Record<string, unknown> | null = null;
  let err: string | null = null;
  try {
    data = await fetchCall(id);
  } catch (e) {
    err = e instanceof Error ? e.message : "error";
  }

  if (err || !data || data.error) {
    return (
      <div>
        <Link href="/">← Back</Link>
        <p>{err || String(data?.error)}</p>
      </div>
    );
  }

  const trace = data.reasoning_trace as unknown;
  return (
    <div>
      <Link href="/">← Calls</Link>
      <h1>Call {String(data.call_sid)}</h1>
      <p style={{ color: "var(--muted)" }}>
        {String(data.direction)} · {String(data.language)}
      </p>
      <div className="card">
        <h3>Reasoning trace</h3>
        <pre style={{ whiteSpace: "pre-wrap" }}>
          <code>{JSON.stringify(trace, null, 2)}</code>
        </pre>
      </div>
    </div>
  );
}
