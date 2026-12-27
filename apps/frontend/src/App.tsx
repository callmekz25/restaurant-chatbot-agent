import React, { useEffect, useRef, useState } from 'react';
import { MessageContent } from './components/MessageContent';
import { ReservationCard, extractReservationCard } from './components/ReservationCard';
import { TracePanel } from './components/TracePanel';
import { ChatMessage, Conversation, ExecutionTrace, TraceStep } from './types';

const getConvIdFromUrl = (): string | null => {
  const match = /^\/c\/([a-zA-Z0-9_-]{4,64})\/?$/.exec(window.location.pathname);
  return match ? match[1] : null;
};

const syncConvUrl = (convId: string | null, replace = false) => {
  const target = convId ? `/c/${convId}` : '/';
  if (window.location.pathname === target) return;
  if (replace) {
    window.history.replaceState(null, '', target);
  } else {
    window.history.pushState(null, '', target);
  }
};

export const App: React.FC = () => {
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeConvId, setActiveConvId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [conversationTrace, setConversationTrace] = useState<ExecutionTrace | null>(null);
  const [liveSteps, setLiveSteps] = useState<TraceStep[]>([]);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const endRef = useRef<HTMLDivElement | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const loadConversations = async () => {
    try {
      const res = await fetch('/api/v1/conversations');
      if (!res.ok) return;
      const data = await res.json();
      setConversations(data.conversations ?? []);
    } catch {
      // Backend may still be starting
    }
  };

  useEffect(() => {
    void loadConversations();
    const initialConvId = getConvIdFromUrl();
    if (initialConvId) {
      void selectConversation(initialConvId, { updateUrl: false, silentNotFound: true });
    }
    const handlePopState = () => {
      const nextConvId = getConvIdFromUrl();
      if (nextConvId) {
        void selectConversation(nextConvId, { updateUrl: false, silentNotFound: true });
      } else {
        resetChatState();
      }
    };
    window.addEventListener('popstate', handlePopState);
    return () => window.removeEventListener('popstate', handlePopState);
  }, []);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, loading]);

  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
  }, [input]);

  const resetChatState = () => {
    setActiveConvId(null);
    setMessages([]);
    setConversationTrace(null);
    setLiveSteps([]);
    setError(null);
  };

  const selectConversation = async (
    convId: string,
    options?: { updateUrl?: boolean; silentNotFound?: boolean },
  ) => {
    const updateUrl = options?.updateUrl ?? true;
    setError(null);
    setActiveConvId(convId);
    if (updateUrl) syncConvUrl(convId);
    try {
      const res = await fetch(`/api/v1/conversations/${convId}/messages`);
      if (res.status === 404 && options?.silentNotFound) {
        resetChatState();
        syncConvUrl(null, true);
        return;
      }
      if (!res.ok) throw new Error('Không tải được lịch sử hội thoại');
      const data = await res.json();
      const msgs: ChatMessage[] = data.messages ?? [];
      setMessages(msgs);
      setConversationTrace(data.conversation_trace ?? null);
      setLiveSteps([]);
      if (window.innerWidth <= 900) setSidebarOpen(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Lỗi tải lịch sử');
    }
  };

  const handleNewChat = () => {
    resetChatState();
    syncConvUrl(null);
    if (window.innerWidth <= 900) setSidebarOpen(false);
  };

  const handleStop = () => {
    abortRef.current?.abort();
  };

  const sendMessage = async (text: string) => {
    const trimmed = text.trim();
    if (!trimmed || loading) return;

    const controller = new AbortController();
    abortRef.current = controller;

    setLoading(true);
    setError(null);
    setInput('');
    setLiveSteps([]);

    const optimisticUser: ChatMessage = {
      id: `tmp_${Date.now()}`,
      conversation_id: activeConvId ?? 'pending',
      role: 'user',
      content: trimmed,
      trace: null,
      created_at: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, optimisticUser]);

    try {
      const res = await fetch('/api/v1/chat/stream', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          conversation_id: activeConvId,
          message: trimmed,
        }),
        signal: controller.signal,
      });
      if (!res.ok || !res.body) {
        const body = await res.text();
        throw new Error(`API lỗi (${res.status}): ${body}`);
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });

        const frames = buffer.split('\n\n');
        buffer = frames.pop() ?? '';

        for (const frame of frames) {
          let eventName = 'message';
          let dataRaw = '';
          for (const line of frame.split('\n')) {
            if (line.startsWith('event: ')) eventName = line.slice(7).trim();
            if (line.startsWith('data: ')) dataRaw += line.slice(6);
          }
          if (!dataRaw) continue;
          const payload = JSON.parse(dataRaw);

          if (eventName === 'start') {
            setActiveConvId(payload.conversation_id);
            syncConvUrl(payload.conversation_id, true);
          } else if (eventName === 'step') {
            const incoming = payload as TraceStep;
            setLiveSteps((prev) => {
              const idx = prev.findIndex((s) => s.step_id === incoming.step_id);
              if (idx >= 0) {
                const next = [...prev];
                next[idx] = incoming;
                return next;
              }
              return [...prev, incoming];
            });
          } else if (eventName === 'done') {
            setActiveConvId(payload.conversation_id);
            syncConvUrl(payload.conversation_id, true);
            setMessages((prev) => [
              ...prev.filter((m) => m.id !== optimisticUser.id),
              payload.user_message,
              payload.assistant_message,
            ]);
            setConversationTrace(payload.conversation_trace ?? payload.trace ?? null);
            setLiveSteps([]);
            await loadConversations();
          } else if (eventName === 'error') {
            throw new Error(payload.message || 'Lỗi streaming từ backend.');
          }
        }
      }
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') {
        const stoppedMsg: ChatMessage = {
          id: `stopped_${Date.now()}`,
          conversation_id: activeConvId ?? 'stopped',
          role: 'assistant',
          content: '*Đã dừng phản hồi theo yêu cầu của bạn.*',
          trace: null,
          created_at: new Date().toISOString(),
        };
        setMessages((prev) => [...prev, stoppedMsg]);
      } else {
        setError(err instanceof Error ? err.message : 'Không kết nối được backend FastAPI.');
        setMessages((prev) => prev.filter((m) => m.id !== optimisticUser.id));
      }
    } finally {
      if (abortRef.current === controller) {
        abortRef.current = null;
      }
      setLoading(false);
    }
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    void sendMessage(input);
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      void sendMessage(input);
    }
  };

  return (
    <div className={`app-shell ${sidebarOpen ? 'sidebar-open' : ''}`}>
      {sidebarOpen && (
        <div
          className="sidebar-backdrop"
          onClick={() => setSidebarOpen(false)}
          aria-hidden="true"
        />
      )}

      <aside
        className={`history-sidebar ${sidebarOpen ? 'open' : ''}`}
        aria-label="Lịch sử trò chuyện"
        aria-hidden={!sidebarOpen}
      >
        <div className="sidebar-header">
          <span className="sidebar-title">Lịch sử</span>
          <button
            type="button"
            className="icon-btn"
            onClick={() => setSidebarOpen(false)}
            aria-label="Đóng lịch sử"
            title="Đóng"
          >
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <line x1="18" y1="6" x2="6" y2="18" />
              <line x1="6" y1="6" x2="18" y2="18" />
            </svg>
          </button>
        </div>

        <button type="button" className="sidebar-new-btn" onClick={handleNewChat}>
          <span>+</span>
          <span>Cuộc trò chuyện mới</span>
        </button>

        <div className="sidebar-list">
          {conversations.length === 0 ? (
            <div className="sidebar-empty">Chưa có cuộc trò chuyện nào</div>
          ) : (
            conversations.map((c) => {
              const isActive = c.id === activeConvId;
              return (
                <button
                  key={c.id}
                  type="button"
                  className={`sidebar-item ${isActive ? 'active' : ''}`}
                  onClick={() => void selectConversation(c.id)}
                  title={c.title}
                >
                  <svg className="sidebar-item-icon" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
                    <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
                  </svg>
                  <span className="sidebar-item-title">{c.title}</span>
                </button>
              );
            })
          )}
        </div>
      </aside>

      <main className="chat-pane">
        <header className="chat-header">
          <div className="brand">
            <button
              type="button"
              className="icon-btn burger-btn"
              onClick={() => setSidebarOpen((prev) => !prev)}
              aria-label={sidebarOpen ? 'Đóng lịch sử trò chuyện' : 'Mở lịch sử trò chuyện'}
              aria-expanded={sidebarOpen}
              title="Lịch sử trò chuyện"
            >
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <line x1="3" y1="6" x2="21" y2="6" />
                <line x1="3" y1="12" x2="21" y2="12" />
                <line x1="3" y1="18" x2="21" y2="18" />
              </svg>
            </button>
            <span className="brand-dot" />
            <div>
              <h1>Trợ lý Nhà Hàng</h1>
              <p>Hỗ trợ thông tin quán, thực đơn và đặt bàn</p>
            </div>
          </div>

          <div className="header-actions">
            {!sidebarOpen && (
              <button className="new-chat-btn" onClick={handleNewChat}>
                + Chat mới
              </button>
            )}
          </div>
        </header>

        <section className="chat-messages">
          {messages.length === 0 ? (
            <div className="empty-state">
              <h2>Xin chào! Tôi có thể giúp gì cho bạn?</h2>
              <p>
                Hỏi về thông tin nhà hàng, thực đơn hoặc đặt bàn và chọn món trước.
              </p>
            </div>
          ) : (
            messages.map((msg, idx) => {
              const isLatest = idx === messages.length - 1;
              const card = msg.role === 'assistant' ? extractReservationCard(msg.trace) : null;
              return (
                <div key={msg.id} className={`msg-row ${msg.role}`}>
                  <div className={`msg-bubble ${msg.role}`}>
                    <div className="msg-meta">
                      <span>{msg.role === 'user' ? 'Bạn' : 'Trợ lý Nhà Hàng'}</span>
                    </div>
                    {msg.role === 'assistant' ? (
                      <>
                        <MessageContent content={msg.content} />
                        {card && (
                          <ReservationCard
                            card={card}
                            isLatest={isLatest}
                            disabled={loading}
                            onQuickReply={(text) => void sendMessage(text)}
                          />
                        )}
                      </>
                    ) : (
                      <p className="user-text">{msg.content}</p>
                    )}
                  </div>
                </div>
              );
            })
          )}

          {loading && (
            <div className="msg-row assistant">
              <div
                className="msg-bubble assistant loading-bubble"
                role="status"
                aria-label="Đang tải"
              >
                <span className="typing-dots" aria-hidden="true">
                  <span />
                  <span />
                  <span />
                </span>
              </div>
            </div>
          )}

          {error && <div className="error-banner">{error}</div>}
          <div ref={endRef} />
        </section>

        <form className="chat-composer" onSubmit={handleSubmit}>
          <textarea
            ref={textareaRef}
            rows={1}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Nhập câu hỏi về thực đơn, thông tin quán hoặc đặt bàn... (Shift+Enter để xuống dòng)"
            disabled={loading}
          />
          {loading ? (
            <button type="button" className="stop-btn" onClick={handleStop}>
              ■ Dừng
            </button>
          ) : (
            <button type="submit" disabled={!input.trim()}>
              Gửi
            </button>
          )}
        </form>
      </main>

      <TracePanel
        trace={conversationTrace}
        liveSteps={liveSteps}
        isStreaming={loading}
        conversationId={activeConvId}
      />
    </div>
  );
};

export default App;
