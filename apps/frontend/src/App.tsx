import React, { useEffect, useRef, useState } from 'react';
import { MessageContent } from './components/MessageContent';
import { ReservationCard, extractReservationCard } from './components/ReservationCard';
import { TracePanel } from './components/TracePanel';
import { ChatMessage, Conversation, ExecutionTrace, TraceStep } from './types';

const QUICK_PROMPTS = [
  'Tối thứ 7 lúc 7h đặt bàn 4 người khu yên tĩnh, đặt trước 1 lẩu thái không cay. Quán có chỗ đậu ô tô không?',
  'Đoàn 10 người đặt phòng VIP có cần đặt cọc không?',
  'Gỏi cuốn có chứa đậu phộng không? Tôi bị dị ứng.',
  'Nhà hàng có món lẩu chay nào không?',
  'Viết cho tôi code Python sort mảng',
];

export const App: React.FC = () => {
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeConvId, setActiveConvId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selectedMsgId, setSelectedMsgId] = useState<string | null>(null);
  const [selectedTrace, setSelectedTrace] = useState<ExecutionTrace | null>(null);
  const [liveSteps, setLiveSteps] = useState<TraceStep[]>([]);
  const endRef = useRef<HTMLDivElement | null>(null);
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
    loadConversations();
  }, []);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, loading]);

  const selectConversation = async (convId: string) => {
    setError(null);
    setActiveConvId(convId);
    try {
      const res = await fetch(`/api/v1/conversations/${convId}/messages`);
      if (!res.ok) throw new Error('Không tải được lịch sử hội thoại');
      const data = await res.json();
      const msgs: ChatMessage[] = data.messages ?? [];
      setMessages(msgs);
      const lastAssistant = [...msgs].reverse().find((m) => m.role === 'assistant' && m.trace);
      setSelectedMsgId(lastAssistant?.id ?? null);
      setSelectedTrace(lastAssistant?.trace ?? null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Lỗi tải lịch sử');
    }
  };

  const handleNewChat = () => {
    setActiveConvId(null);
    setMessages([]);
    setSelectedMsgId(null);
    setSelectedTrace(null);
    setError(null);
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
    setSelectedTrace(null);
    setSelectedMsgId(null);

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
            setMessages((prev) => [
              ...prev.filter((m) => m.id !== optimisticUser.id),
              payload.user_message,
              payload.assistant_message,
            ]);
            setSelectedMsgId(payload.assistant_message.id);
            setSelectedTrace(payload.trace);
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

  return (
    <div className="app-shell">
      <main className="chat-pane">
        <header className="chat-header">
          <div className="brand">
            <span className="brand-dot" />
            <div>
              <h1>Đặt Bàn Nhà Hàng</h1>
              <p>Đặt chỗ, chọn món trước &amp; theo dõi execution trace (70 / 30)</p>
            </div>
          </div>

          <div className="header-actions">
            {conversations.length > 0 && (
              <select
                className="history-select"
                value={activeConvId ?? ''}
                onChange={(e) => {
                  if (e.target.value) void selectConversation(e.target.value);
                }}
                aria-label="Lịch sử hội thoại"
              >
                <option value="">Lịch sử ({conversations.length})</option>
                {conversations.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.title}
                  </option>
                ))}
              </select>
            )}
            <button className="new-chat-btn" onClick={handleNewChat}>
              + Chat mới
            </button>
          </div>
        </header>

        <section className="chat-messages">
          {messages.length === 0 ? (
            <div className="empty-state">
              <h2>Bạn muốn đặt bàn hay xem thực đơn?</h2>
              <p>
                Hỏi thông tin quán (bãi đậu ô tô, khu yên tĩnh, đặt cọc đoàn đông), thực đơn
                (thành phần, dị ứng) hoặc đặt bàn + món trước. Log agent/skill/MCP tool sẽ hiện bên phải.
              </p>
              <div className="quick-grid">
                {QUICK_PROMPTS.map((prompt) => (
                  <button
                    key={prompt}
                    className="quick-btn"
                    onClick={() => void sendMessage(prompt)}
                  >
                    {prompt}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((msg, idx) => {
              const isSelected = msg.id === selectedMsgId;
              const isLatest = idx === messages.length - 1;
              const card = msg.role === 'assistant' ? extractReservationCard(msg.trace) : null;
              return (
                <div key={msg.id} className={`msg-row ${msg.role}`}>
                  <div
                    className={`msg-bubble ${msg.role} ${isSelected ? 'selected-trace' : ''}`}
                    onClick={() => {
                      if (msg.role === 'assistant' && msg.trace) {
                        setSelectedMsgId(msg.id);
                        setSelectedTrace(msg.trace);
                      }
                    }}
                  >
                    <div className="msg-meta">
                      <span>{msg.role === 'user' ? 'Bạn' : 'Nhà hàng Bot'}</span>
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
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ví dụ: Tối thứ 7 lúc 7h đặt bàn 4 người khu yên tĩnh, đặt trước 1 lẩu thái không cay..."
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
        trace={selectedTrace}
        liveSteps={liveSteps}
        isStreaming={loading}
        selectedMessageId={selectedMsgId}
      />
    </div>
  );
};

export default App;
