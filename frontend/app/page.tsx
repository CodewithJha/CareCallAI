import Link from "next/link";
import { fetchCalls } from "@/lib/api";

export const dynamic = "force-dynamic";

export default async function Home() {
  let rows: Array<Record<string, unknown>> = [];
  let err: string | null = null;
  try {
    rows = await fetchCalls();
  } catch (e) {
    err = e instanceof Error ? e.message : "Failed to load";
  }

  return (
    <div>
      <h1>Recent calls</h1>
      <p style={{ color: "var(--muted)" }}>
        API: {process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000"}
      </p>
      {err && <p style={{ color: "#f87171" }}>{err}</p>}
      <div className="card">
        <table>
          <thead>
            <tr>
              <th>Call SID</th>
              <th>Dir</th>
              <th>Lang</th>
              <th>Started</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={String(r.id)}>
                <td>
                  <Link href={`/calls/${r.id}`}>{String(r.call_sid)}</Link>
                </td>
                <td>{String(r.direction)}</td>
                <td>{String(r.language)}</td>
                <td>{String(r.started_at ?? "")}</td>
                <td>{r.active ? "active" : "ended"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
