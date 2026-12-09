export const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type Health = { ok: boolean; message: string };

export async function checkBackendHealth(): Promise<Health> {
  try {
    const response = await fetch(`${API_BASE_URL}/health`, { cache: "no-store" });
    if (!response.ok) {
      return { ok: false, message: `HTTP ${response.status}` };
    }
    const data = await response.json();
    return { ok: true, message: `${data.service} is ${data.status}` };
  } catch {
    // In a browser, a blocked (CORS) call and a server that is down both look like this.
    return { ok: false, message: "the request failed. Is the backend running, and is CORS set up?" };
  }
}