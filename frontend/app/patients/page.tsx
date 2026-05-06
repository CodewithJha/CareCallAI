import { fetchPatients } from "@/lib/api";

export const dynamic = "force-dynamic";

export default async function PatientsPage({
  searchParams,
}: {
  searchParams: Promise<{ q?: string }>;
}) {
  const { q } = await searchParams;
  const rows = await fetchPatients(q).catch(() => []);

  return (
    <div>
      <h1>Patients</h1>
      <form action="/patients" method="get" style={{ marginBottom: "1rem" }}>
        <input name="q" placeholder="phone contains…" defaultValue={q || ""} />
        <button type="submit">Search</button>
      </form>
      <div className="card">
        <table>
          <thead>
            <tr>
              <th>Phone</th>
              <th>Name</th>
              <th>Language</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((p: { id: string; phone: string; name: string | null; preferred_language: string }) => (
              <tr key={p.id}>
                <td>{p.phone}</td>
                <td>{p.name}</td>
                <td>{p.preferred_language}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
