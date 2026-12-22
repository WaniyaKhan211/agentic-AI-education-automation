// Thin client for the FastAPI backend.
export const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

async function parseError(res, fallback) {
  try {
    const data = await res.json();
    if (Array.isArray(data.detail)) {
      // FastAPI validation errors (422)
      return data.detail.map((d) => `${d.loc?.slice(-1)[0]}: ${d.msg}`).join("; ");
    }
    return data.detail || fallback;
  } catch {
    return fallback;
  }
}

export async function getHealth() {
  const res = await fetch(`${API_BASE}/health`);
  if (!res.ok) throw new Error("Backend unhealthy");
  return res.json();
}

/**
 * POST a JSON body and consume a Server-Sent Events response.
 * Calls onEvent(evt) for every `data:` message; resolves when the stream ends.
 */
export async function streamPost(path, body, onEvent) {
  const res = await fetch(`${API_BASE}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(await parseError(res, "Request failed."));

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const parts = buffer.split("\n\n");
    buffer = parts.pop();
    for (const part of parts) {
      const line = part.split("\n").find((l) => l.startsWith("data: "));
      if (line) onEvent(JSON.parse(line.slice(6)));
    }
  }
}

export async function uploadNotes(file, topic) {
  const form = new FormData();
  form.append("file", file);
  form.append("topic", topic || "general");
  const res = await fetch(`${API_BASE}/api/upload-notes`, { method: "POST", body: form });
  if (!res.ok) throw new Error(await parseError(res, "Failed to upload notes."));
  return res.json();
}

export async function downloadPlanPdf(plan, focusTopics = []) {
  const res = await fetch(`${API_BASE}/api/plan-pdf`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ plan, focus_topics: focusTopics }),
  });
  if (!res.ok) throw new Error(await parseError(res, "Failed to create the PDF."));
  return res.blob();
}

export async function getHistory() {
  const res = await fetch(`${API_BASE}/api/history`);
  if (!res.ok) throw new Error(await parseError(res, "Failed to load progress."));
  return res.json();
}

export function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}
