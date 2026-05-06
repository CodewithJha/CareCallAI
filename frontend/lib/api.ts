const base =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "http://localhost:8000";

export async function fetchCalls() {
  const r = await fetch(`${base}/api/calls`, { cache: "no-store" });
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

export async function fetchCall(id: string) {
  const r = await fetch(`${base}/api/calls/${id}`, { cache: "no-store" });
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

export async function fetchPatients(q?: string) {
  const url = q ? `${base}/api/patients?q=${encodeURIComponent(q)}` : `${base}/api/patients`;
  const r = await fetch(url, { cache: "no-store" });
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

export async function fetchCampaigns() {
  const r = await fetch(`${base}/api/campaigns`, { cache: "no-store" });
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}
