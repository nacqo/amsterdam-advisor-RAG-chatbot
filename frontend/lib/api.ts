// Single client for the backend. Calls the FastAPI server directly (CORS enabled),
// so there is no Next.js proxy layer to keep in sync.

const API = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

export interface Source {
  content: string;
  source: string;
  topic: string;
}

export interface ChatResponse {
  message: string;
  sources: Source[];
  tools_used: string[];
  thread_id: string;
  success: boolean;
}

export interface HealthResponse {
  status: string;
  kb_ready: boolean;
  kb_chunks: number;
  voice_enabled: boolean;
}

export async function getHealth(): Promise<HealthResponse> {
  const res = await fetch(`${API}/health`);
  if (!res.ok) throw new Error(`Health check failed: ${res.status}`);
  return res.json();
}

export async function sendChat(message: string, threadId: string): Promise<ChatResponse> {
  const res = await fetch(`${API}/chat`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ message, thread_id: threadId }),
  });
  if (!res.ok) {
    const detail = await res.text();
    throw new Error(`Chat failed (${res.status}): ${detail}`);
  }
  return res.json();
}

export async function transcribe(audio: Blob): Promise<string> {
  const form = new FormData();
  form.append('file', audio, 'recording.webm');
  const res = await fetch(`${API}/transcribe`, { method: 'POST', body: form });
  if (!res.ok) throw new Error(`Transcription failed: ${res.status}`);
  const data = await res.json();
  return data.text as string;
}

export async function speak(text: string): Promise<Blob> {
  const res = await fetch(`${API}/speak`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text }),
  });
  if (!res.ok) throw new Error(`Speech synthesis failed: ${res.status}`);
  return res.blob();
}

export async function uploadDoc(file: File): Promise<{ saved: string; kb_chunks: number | null }> {
  const form = new FormData();
  form.append('file', file);
  const res = await fetch(`${API}/upload`, { method: 'POST', body: form });
  if (!res.ok) {
    const detail = await res.text();
    throw new Error(`Upload failed (${res.status}): ${detail}`);
  }
  return res.json();
}
