import { fetchCampaigns } from "@/lib/api";

export const dynamic = "force-dynamic";

export default async function CampaignsPage() {
  let rows: Array<Record<string, unknown>> = [];
  try {
    rows = await fetchCampaigns();
  } catch {
    rows = [];
  }

  return (
    <div>
      <h1>Campaigns</h1>
      <p style={{ color: "var(--muted)" }}>
        Create campaigns via <code>POST /api/campaigns</code> (patient id, kind, scheduled_for).
      </p>
      <div className="card">
        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th>Kind</th>
              <th>When</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((c) => (
              <tr key={String(c.id)}>
                <td>{String(c.id)}</td>
                <td>{String(c.kind)}</td>
                <td>{String(c.scheduled_for)}</td>
                <td>{String(c.status)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
