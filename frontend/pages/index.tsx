// Main chat page: message list, text input, voice record/playback, and file upload.
// Holds all conversation state and orchestrates calls to the backend via lib/api.
// Conversations are organised as named chats persisted to localStorage, so the
// sidebar can list and reopen previous chats. Retrieval sources are hidden by
// default and revealed as a filename dropdown via a per-message "Sources" button.
import { useState, useRef, useEffect } from 'react';
import ChatMessage from '../components/ChatMessage';
import ToolBadge from '../components/ToolBadge';
import {
  sendChat,
  transcribe,
  speak,
  uploadDoc,
  getHealth,
  Source,
} from '../lib/api';

interface Message {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  tools?: string[];
  sources?: Source[];
  timestamp: Date;
}

interface ChatSession {
  id: string; // also used as the backend thread_id
  title: string;
  messages: Message[];
}

const STORAGE_KEY = 'aa_chats';

function welcomeMessage(): Message {
  return {
    id: '0',
    role: 'assistant',
    content:
      "Hoi! I'm your Amsterdam local. Ask me about the 30% ruling, finding an apartment, what life costs, getting around by bike — anything an expat needs. You can also use the mic, or upload a PDF (e.g. a rental contract) to add it to my knowledge.",
    timestamp: new Date(),
  };
}

function newChat(): ChatSession {
  return { id: `thread_${Date.now()}`, title: 'New chat', messages: [welcomeMessage()] };
}

// Stable initial chat so the first (pre-hydration) render is deterministic.
const INITIAL_CHAT = newChat();

function loadChats(): ChatSession[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return [INITIAL_CHAT];
    const parsed = JSON.parse(raw) as ChatSession[];
    if (!Array.isArray(parsed) || parsed.length === 0) return [INITIAL_CHAT];
    // Revive timestamps (JSON turns Date into string).
    return parsed.map((c) => ({
      ...c,
      messages: c.messages.map((m) => ({ ...m, timestamp: new Date(m.timestamp) })),
    }));
  } catch {
    return [INITIAL_CHAT];
  }
}

export default function Home() {
  const [chats, setChats] = useState<ChatSession[]>([INITIAL_CHAT]);
  const [activeId, setActiveId] = useState<string>(INITIAL_CHAT.id);
  const [hydrated, setHydrated] = useState(false);

  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [recording, setRecording] = useState(false);
  const [voiceEnabled, setVoiceEnabled] = useState(false);
  const [status, setStatus] = useState('connecting…');
  const [openSourcesId, setOpenSourcesId] = useState<string | null>(null);

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const activeChat = chats.find((c) => c.id === activeId) ?? chats[0];
  const messages = activeChat.messages;
  const threadId = activeChat.id;

  // Load persisted chats once, on the client (avoids SSR/localStorage mismatch).
  useEffect(() => {
    const loaded = loadChats();
    setChats(loaded);
    setActiveId(loaded[0].id);
    setHydrated(true);
  }, []);

  // Persist chats whenever they change (after initial hydration).
  useEffect(() => {
    if (!hydrated) return;
    localStorage.setItem(STORAGE_KEY, JSON.stringify(chats));
  }, [chats, hydrated]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  useEffect(() => {
    getHealth()
      .then((h) => {
        setVoiceEnabled(h.voice_enabled);
        setStatus(h.kb_ready ? `ready · ${h.kb_chunks} chunks` : 'KB empty — run ingest.py');
      })
      .catch(() => setStatus('backend offline'));
  }, []);

  // Append a message to the active chat; derive its title from the first user line.
  function pushMessage(m: Message) {
    setChats((prev) =>
      prev.map((c) => {
        if (c.id !== activeId) return c;
        const msgs = [...c.messages, m];
        const firstUser = msgs.find((x) => x.role === 'user');
        const title = firstUser ? firstUser.content.slice(0, 40) : c.title;
        return { ...c, messages: msgs, title };
      })
    );
  }

  function startNewChat() {
    const c = newChat();
    setChats((prev) => [c, ...prev]);
    setActiveId(c.id);
    setOpenSourcesId(null);
    setInput('');
  }

  function switchChat(id: string) {
    setActiveId(id);
    setOpenSourcesId(null);
  }

  async function ask(text: string) {
    if (!text.trim() || loading) return;
    pushMessage({
      id: `u_${Date.now()}`,
      role: 'user',
      content: text,
      timestamp: new Date(),
    });
    setInput('');
    setLoading(true);
    try {
      const data = await sendChat(text, threadId);
      pushMessage({
        id: `a_${Date.now()}`,
        role: 'assistant',
        content: data.message,
        tools: data.tools_used,
        sources: data.sources,
        timestamp: new Date(),
      });
    } catch (err) {
      pushMessage({
        id: `e_${Date.now()}`,
        role: 'assistant',
        content: `Error: ${err instanceof Error ? err.message : 'request failed'}. Is the backend running on :8000?`,
        timestamp: new Date(),
      });
    } finally {
      setLoading(false);
    }
  }

  async function toggleRecording() {
    if (recording) {
      recorderRef.current?.stop();
      setRecording(false);
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const recorder = new MediaRecorder(stream);
      chunksRef.current = [];
      recorder.ondataavailable = (e) => chunksRef.current.push(e.data);
      recorder.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        const blob = new Blob(chunksRef.current, { type: 'audio/webm' });
        setLoading(true);
        try {
          const text = await transcribe(blob);
          await ask(text);
        } catch (err) {
          pushMessage({
            id: `e_${Date.now()}`,
            role: 'assistant',
            content: `Voice error: ${err instanceof Error ? err.message : 'failed'}`,
            timestamp: new Date(),
          });
          setLoading(false);
        }
      };
      recorder.start();
      recorderRef.current = recorder;
      setRecording(true);
    } catch {
      alert('Microphone access denied.');
    }
  }

  async function playAnswer(text: string) {
    try {
      const blob = await speak(text);
      new Audio(URL.createObjectURL(blob)).play();
    } catch (err) {
      alert(`Could not play audio: ${err instanceof Error ? err.message : 'failed'}`);
    }
  }

  async function handleUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    pushMessage({
      id: `u_${Date.now()}`,
      role: 'assistant',
      content: `Uploading ${file.name} and re-indexing…`,
      timestamp: new Date(),
    });
    try {
      const res = await uploadDoc(file);
      setStatus(res.kb_chunks ? `ready · ${res.kb_chunks} chunks` : 'ready');
      pushMessage({
        id: `a_${Date.now()}`,
        role: 'assistant',
        content: `Added ${res.saved} to my knowledge base. Ask me about it.`,
        timestamp: new Date(),
      });
    } catch (err) {
      pushMessage({
        id: `e_${Date.now()}`,
        role: 'assistant',
        content: `Upload failed: ${err instanceof Error ? err.message : 'error'}`,
        timestamp: new Date(),
      });
    } finally {
      if (fileInputRef.current) fileInputRef.current.value = '';
    }
  }

  const topics = [
    ['💶', 'I earn €60k — what is my net pay with the 30% ruling?'],
    ['🏘️', 'Which neighbourhood suits someone who wants nightlife?'],
    ['🏠', 'On €3000 net, how much rent can I afford?'],
    ['📊', 'What does a comfortable month cost with €1500 rent?'],
    ['🚲', 'How should I get around Amsterdam?'],
  ];

  return (
    <div className="flex h-screen bg-gray-50">
      {/* Sidebar */}
      <aside className="w-72 bg-white border-r border-gray-200 flex flex-col">
        <div className="nl-flag-strip" />
        <div className="p-4 flex flex-col flex-1 min-h-0">
          <h1 className="text-xl font-bold text-gray-900">🇳🇱 Amsterdam Advisor</h1>
          <p className="text-sm text-gray-600 mb-5">Legal &amp; lifestyle guide for expats</p>

          {/* Suggested questions */}
          <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2">
            Try asking
          </h3>
          <div className="space-y-1 mb-5">
            {topics.map(([emoji, q]) => (
              <button
                key={q}
                onClick={() => setInput(q)}
                className="w-full text-left text-sm p-2 rounded-lg text-gray-700 hover:bg-oranje-light hover:text-oranje-dark transition-colors cursor-pointer"
              >
                {emoji} {q}
              </button>
            ))}
          </div>

          {/* Previous chats */}
          <div className="flex items-center justify-between mb-2">
            <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wide">
              Previous chats
            </h3>
            <button
              onClick={startNewChat}
              className="text-xs font-medium text-oranje hover:text-oranje-dark transition-colors cursor-pointer"
            >
              + New
            </button>
          </div>
          <div className="space-y-1 flex-1 overflow-y-auto min-h-0">
            {chats.map((c) => {
              const isActive = c.id === activeId;
              return (
                <button
                  key={c.id}
                  onClick={() => switchChat(c.id)}
                  className={`w-full text-left text-sm p-2 rounded-lg truncate transition-colors cursor-pointer ${
                    isActive
                      ? 'bg-oranje-light text-oranje-dark font-medium'
                      : 'text-gray-700 hover:bg-gray-100'
                  }`}
                  title={c.title}
                >
                  💬 {c.title || 'New chat'}
                </button>
              );
            })}
          </div>

          {/* Footer: upload + status */}
          <div className="border-t pt-3 mt-3 space-y-2">
            <button
              onClick={() => fileInputRef.current?.click()}
              className="w-full text-sm bg-gray-100 hover:bg-gray-200 rounded-lg p-2 text-gray-700 transition-colors cursor-pointer"
            >
              📎 Upload PDF / Markdown
            </button>
            <input
              ref={fileInputRef}
              type="file"
              accept=".pdf,.md"
              onChange={handleUpload}
              className="hidden"
            />
            <p className="text-xs text-gray-500">
              Backend: <span className="font-medium">{status}</span>
            </p>
            <p className="text-xs text-gray-500">
              Voice: {voiceEnabled ? '🎙️ on' : 'off (set OPENAI_API_KEY)'}
            </p>
          </div>
        </div>
      </aside>

      {/* Chat */}
      <main className="flex-1 flex flex-col">
        <header className="bg-white border-b border-gray-200 px-6 py-4">
          <h2 className="text-lg font-semibold text-gray-900">Chat with an Amsterdam local</h2>
          <p className="text-sm text-gray-600">Grounded in a curated knowledge base.</p>
        </header>

        <div className="flex-1 overflow-y-auto p-6 space-y-4">
          {messages.map((m) => {
            const files = m.sources
              ? Array.from(new Set(m.sources.map((s) => s.source)))
              : [];
            const showActions =
              m.role === 'assistant' && (m.tools?.length || files.length || voiceEnabled);
            return (
              <div key={m.id}>
                <ChatMessage message={m} />
                {showActions ? (
                  <div className="mt-2 ml-2 flex items-center gap-2 flex-wrap">
                    {m.tools?.map((t) => (
                      <ToolBadge key={t} tool={t} />
                    ))}
                    {voiceEnabled && (
                      <button
                        onClick={() => playAnswer(m.content)}
                        className="text-xs text-gray-500 hover:text-oranje transition-colors cursor-pointer"
                        aria-label="Play answer aloud"
                      >
                        🔊 Play
                      </button>
                    )}
                    {files.length > 0 && (
                      <div className="relative">
                        <button
                          onClick={() =>
                            setOpenSourcesId(openSourcesId === m.id ? null : m.id)
                          }
                          aria-expanded={openSourcesId === m.id}
                          className="text-xs text-gray-500 hover:text-nl-blue transition-colors cursor-pointer"
                        >
                          📄 Sources ({files.length}) {openSourcesId === m.id ? '▴' : '▾'}
                        </button>
                        {openSourcesId === m.id && (
                          <div className="absolute z-20 mt-1 w-64 bg-white border border-gray-200 rounded-lg shadow-lg p-2">
                            <p className="text-xs font-semibold text-gray-500 uppercase px-2 pb-1">
                              Knowledge sources
                            </p>
                            <ul>
                              {files.map((f) => (
                                <li
                                  key={f}
                                  className="text-sm text-gray-700 px-2 py-1 rounded hover:bg-oranje-light flex items-center gap-2"
                                >
                                  <span>📄</span>
                                  <span className="font-mono truncate">{f}</span>
                                </li>
                              ))}
                            </ul>
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                ) : null}
              </div>
            );
          })}

          {loading && (
            <div className="bg-gray-100 rounded-lg p-4 w-20 flex space-x-1">
              <span className="w-2 h-2 bg-gray-400 rounded-full animate-bounce" />
              <span className="w-2 h-2 bg-gray-400 rounded-full animate-bounce" style={{ animationDelay: '0.2s' }} />
              <span className="w-2 h-2 bg-gray-400 rounded-full animate-bounce" style={{ animationDelay: '0.4s' }} />
            </div>
          )}
          <div ref={messagesEndRef} />
        </div>

        <footer className="bg-white border-t border-gray-200 p-4">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              ask(input);
            }}
            className="flex gap-3"
          >
            {voiceEnabled && (
              <button
                type="button"
                onClick={toggleRecording}
                aria-label={recording ? 'Stop recording' : 'Start voice recording'}
                className={`px-4 rounded-lg font-medium transition-colors cursor-pointer ${
                  recording ? 'bg-nl-red text-white animate-pulse' : 'bg-gray-100 hover:bg-gray-200'
                }`}
              >
                {recording ? '⏹' : '🎙️'}
              </button>
            )}
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask about housing, taxes, lifestyle…"
              disabled={loading}
              className="flex-1 px-4 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-oranje disabled:bg-gray-100"
            />
            <button
              type="submit"
              disabled={loading || !input.trim()}
              className="bg-oranje hover:bg-oranje-dark disabled:bg-gray-400 text-white px-6 py-2 rounded-lg font-medium transition-colors cursor-pointer"
            >
              {loading ? '…' : 'Send'}
            </button>
          </form>
        </footer>
      </main>
    </div>
  );
}
