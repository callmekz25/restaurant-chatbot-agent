import React, { useEffect, useMemo, useRef, useState } from 'react';
import { ExecutionTrace, StepType, TokenUsage, TraceStep } from '../types';

interface Props {
  trace: ExecutionTrace | null;
  liveSteps: TraceStep[];
  isStreaming: boolean;
  conversationId: string | null;
}

type LogTab = 'timeline' | 'json';

const ALLOWED_TYPES: StepType[] = ['agent', 'llm', 'skill', 'tool', 'guardrail', 'hook', 'rag', 'db'];

const TYPE_LABELS: Record<string, string> = {
  agent: 'AGENT',
  llm: 'LLM',
  skill: 'SKILL',
  tool: 'TOOL',
  guardrail: 'GUARD',
  hook: 'HOOK',
  rag: 'RAG',
  db: 'DB',
};

function formatStepName(name: string): string {
  const llmWithAgent = name.match(/^llm:([^:]+):turn_(\d+)$/);
  if (llmWithAgent) return `${llmWithAgent[1]} · lượt ${llmWithAgent[2]}`;
  const llmOrch = name.match(/^llm:turn_(\d+)$/);
  if (llmOrch) return `orchestrator · lượt ${llmOrch[1]}`;
  return name.replace(/^(?:llm|mcp|gate):/, '');
}

function formatArgs(inp: Record<string, unknown> | null | undefined): string {
  if (!inp || typeof inp !== 'object') return '';
  return Object.entries(inp)
    .filter(([k]) => k !== 'conversation_id')
    .slice(0, 3)
    .map(([k, v]) => `${k}=${JSON.stringify(v)}`)
    .join(', ');
}

function getStepSubtitle(step: TraceStep, byId: Map<string, TraceStep>): string | null {
  const inp = step.input as Record<string, unknown> | null | undefined;
  const out = step.output as Record<string, unknown> | null | undefined;
  const parentName = step.parent_id ? byId.get(step.parent_id)?.name : null;

  if (step.type === 'llm') {
    const parts: string[] = [];
    if (parentName) parts.push(`Agent: ${parentName}`);
    if (typeof inp?.reasoning_effort === 'string' && inp.reasoning_effort) {
      parts.push(`effort: ${inp.reasoning_effort}`);
    }
    const calls = Array.isArray(out?.tool_calls)
      ? (out.tool_calls as Array<{ name?: string }>).map((c) => `${c.name}()`).filter(Boolean)
      : [];
    if (calls.length > 0) {
      parts.push(`gọi ${calls.join(', ')}`);
    } else if (typeof out?.finish_reason === 'string' && out.finish_reason) {
      parts.push(out.finish_reason);
    }
    return parts.length > 0 ? parts.join(' · ') : null;
  }

  if (step.type === 'skill') {
    const who = parentName ? `${parentName} · ` : '';
    return `${who}gọi load_skill("${step.name}")`;
  }

  if (step.type === 'tool') {
    const fnName = step.name.replace(/^(?:mcp|gate):/, '');
    const who = parentName ? `${parentName} · ` : '';
    if (out?.is_error && typeof out.error_code === 'string') {
      return `${who}gọi ${fnName}() → lỗi: ${out.error_code}`;
    }
    const argStr = formatArgs(inp);
    return `${who}gọi ${fnName}(${argStr})`.slice(0, 100);
  }

  if (step.type === 'agent') {
    if (step.name === 'orchestrator') {
      return typeof out?.validation === 'string' ? out.validation : null;
    }
    return `orchestrator · gọi delegate_agent("${step.name}")`;
  }

  return null;
}

function formatDuration(ms: number): string {
  if (!ms || ms <= 0) return '0.0s';
  if (ms < 1000) return `${ms.toFixed(0)} ms`;
  return `${(ms / 1000).toFixed(1)}s`;
}

function readUsage(raw: unknown): TokenUsage | null {
  if (!raw || typeof raw !== 'object') return null;
  const obj = raw as Record<string, unknown>;
  const prompt = Number(obj.prompt_tokens ?? 0);
  const completion = Number(obj.completion_tokens ?? 0);
  const total = Number(obj.total_tokens ?? prompt + completion);
  if (!Number.isFinite(total) || total <= 0) return null;
  return {
    prompt_tokens: Number.isFinite(prompt) ? prompt : 0,
    completion_tokens: Number.isFinite(completion) ? completion : 0,
    total_tokens: total,
  };
}

function getStepUsage(step: TraceStep): TokenUsage | null {
  const direct = readUsage(step.usage);
  if (direct) return direct;
  if (step.output && typeof step.output === 'object') {
    const out = step.output as Record<string, unknown>;
    return readUsage(out.usage);
  }
  return null;
}

function sumLlmUsage(rawSteps: TraceStep[]): TokenUsage | null {
  let prompt = 0;
  let completion = 0;
  let total = 0;
  let found = false;
  for (const s of rawSteps) {
    if (s.type !== 'llm') continue;
    const u = getStepUsage(s);
    if (!u) continue;
    found = true;
    prompt += u.prompt_tokens ?? 0;
    completion += u.completion_tokens ?? 0;
    total += u.total_tokens ?? 0;
  }
  if (!found || total <= 0) return null;
  return { prompt_tokens: prompt, completion_tokens: completion, total_tokens: total };
}

function formatTokens(usage: TokenUsage): string {
  const total = usage.total_tokens ?? 0;
  return `${total.toLocaleString('en-US')} tok`;
}

function usageTooltip(usage: TokenUsage): string {
  const p = (usage.prompt_tokens ?? 0).toLocaleString('en-US');
  const c = (usage.completion_tokens ?? 0).toLocaleString('en-US');
  const t = (usage.total_tokens ?? 0).toLocaleString('en-US');
  return `Prompt: ${p} · Completion: ${c} · Total: ${t}`;
}

const JSON_TOKEN_REGEX =
  /("(?:\\u[a-zA-Z0-9]{4}|\\[^u]|[^\\"])*"(?:\s*:)?|\b(?:true|false|null)\b|-?\d+(?:\.\d*)?(?:[eE][+-]?\d+)?|[{}[\],])/g;

function renderHighlightedJson(json: string): React.ReactNode[] {
  const nodes: React.ReactNode[] = [];
  let lastIndex = 0;
  let match: RegExpExecArray | null;
  let key = 0;

  JSON_TOKEN_REGEX.lastIndex = 0;
  while ((match = JSON_TOKEN_REGEX.exec(json)) !== null) {
    if (match.index > lastIndex) {
      nodes.push(json.slice(lastIndex, match.index));
    }

    const token = match[0];
    let className = 'json-punct';

    if (token.startsWith('"')) {
      if (token.endsWith(':')) {
        const colonIdx = token.lastIndexOf(':');
        nodes.push(
          <span key={key++} className="json-key">
            {token.slice(0, colonIdx)}
          </span>
        );
        nodes.push(
          <span key={key++} className="json-punct">
            :
          </span>
        );
        lastIndex = match.index + token.length;
        continue;
      }
      className = 'json-string';
    } else if (token === 'true' || token === 'false') {
      className = 'json-boolean';
    } else if (token === 'null') {
      className = 'json-null';
    } else if (/^[{}[\],]$/.test(token)) {
      className = 'json-punct';
    } else {
      className = 'json-number';
    }

    nodes.push(
      <span key={key++} className={className}>
        {token}
      </span>
    );
    lastIndex = match.index + token.length;
  }

  if (lastIndex < json.length) {
    nodes.push(json.slice(lastIndex));
  }

  return nodes;
}

export const TracePanel: React.FC<Props> = ({
  trace,
  liveSteps,
  isStreaming,
  conversationId,
}) => {
  const [activeTab, setActiveTab] = useState<LogTab>('timeline');
  const [copied, setCopied] = useState(false);
  const prevConvIdRef = useRef<string | null>(conversationId);

  useEffect(() => {
    const prev = prevConvIdRef.current;
    prevConvIdRef.current = conversationId;
    if (conversationId === null || (prev !== null && prev !== conversationId)) {
      setActiveTab('timeline');
    }
  }, [conversationId]);

  const rawSteps = useMemo(() => {
    const base = trace?.steps ?? [];
    if (!isStreaming || liveSteps.length === 0) return base;
    const nextTurn = (trace?.turn_count ?? 0) + 1;
    const liveNamespaced = liveSteps.map((s) => ({
      ...s,
      step_id: `live:${s.step_id}`,
      parent_id: s.parent_id ? `live:${s.parent_id}` : null,
      turn: nextTurn,
    }));
    return [...base, ...liveNamespaced];
  }, [trace, isStreaming, liveSteps]);

  const steps = useMemo(
    () => rawSteps.filter((s) => ALLOWED_TYPES.includes(s.type)),
    [rawSteps]
  );

  const stepMap = useMemo(() => {
    const m = new Map<string, TraceStep>();
    for (const s of rawSteps) m.set(s.step_id, s);
    return m;
  }, [rawSteps]);

  const totalUsage = useMemo(
    () => sumLlmUsage(rawSteps) ?? readUsage(trace?.usage),
    [trace, rawSteps]
  );

  const turnCount = trace?.turn_count ?? (rawSteps.length > 0 ? 1 : 0);

  const jsonData = useMemo(() => {
    if (isStreaming) {
      return {
        status: 'streaming',
        conversation_id: conversationId,
        turn_count: turnCount + (liveSteps.length > 0 ? 1 : 0),
        step_count: rawSteps.length,
        steps: rawSteps,
      };
    }
    return trace ?? null;
  }, [isStreaming, conversationId, turnCount, liveSteps.length, rawSteps, trace]);

  const jsonText = useMemo(
    () => (jsonData ? JSON.stringify(jsonData, null, 2) : ''),
    [jsonData]
  );

  const jsonLineCount = useMemo(
    () => (jsonText ? jsonText.split('\n').length : 0),
    [jsonText]
  );

  const highlightedJson = useMemo(
    () => (jsonText ? renderHighlightedJson(jsonText) : null),
    [jsonText]
  );

  const handleCopyJson = async () => {
    if (!jsonText) return;
    try {
      await navigator.clipboard.writeText(jsonText);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      setCopied(false);
    }
  };

  return (
    <aside className="trace-pane">
      <div className="trace-header">
        <div>
          <span className="trace-subtitle">
            {isStreaming ? (
              <span className="trace-summary-inline">
                <span className="live-dot" title="Đang chạy" />
                <span>Đang chạy... ({steps.length} steps)</span>
                {totalUsage && (
                  <span className="summary-token">{formatTokens(totalUsage)}</span>
                )}
              </span>
            ) : trace && steps.length > 0 ? (
              <span className="trace-summary-inline">
                {turnCount > 0 && (
                  <>
                    <span className="summary-steps">{turnCount} lượt</span>
                    <span className="summary-dot">·</span>
                  </>
                )}
                <span className="summary-steps">{steps.length} steps</span>
                <span className="summary-dot">·</span>
                <span className="summary-duration">
                  {formatDuration(trace.total_duration_ms)}
                </span>
                {totalUsage && (
                  <>
                    <span className="summary-dot">·</span>
                    <span
                      className="summary-token"
                      title={usageTooltip(totalUsage)}
                    >
                      {formatTokens(totalUsage)}
                    </span>
                  </>
                )}
              </span>
            ) : (
              'Quá trình xử lý'
            )}
          </span>
        </div>

        <div className="tab-group" role="tablist" aria-label="Trace view tabs">
          <button
            role="tab"
            aria-selected={activeTab === 'timeline'}
            className={`tab-btn ${activeTab === 'timeline' ? 'active' : ''}`}
            onClick={() => setActiveTab('timeline')}
          >
            Timeline
          </button>
          <button
            role="tab"
            aria-selected={activeTab === 'json'}
            className={`tab-btn ${activeTab === 'json' ? 'active' : ''}`}
            onClick={() => setActiveTab('json')}
          >
            JSON
          </button>
        </div>
      </div>

      {steps.length === 0 ? (
        <div className="trace-empty">
          <p>Quá trình xử lý sẽ hiển thị tại đây khi bạn gửi câu hỏi.</p>
        </div>
      ) : activeTab === 'timeline' ? (
        <div className="trace-content">
          <div className="step-list">
            {steps.map((step, idx) => {
              const label = TYPE_LABELS[step.type] ?? step.type.toUpperCase();
              const isRootAgent = step.type === 'agent' && step.name === 'orchestrator';
              const stepUsage = getStepUsage(step) ?? (isRootAgent ? readUsage(step.usage) : null);
              const subtitle = getStepSubtitle(step, stepMap);
              const showTurnDivider =
                step.turn != null && (idx === 0 || steps[idx - 1].turn !== step.turn);

              return (
                <React.Fragment key={step.step_id}>
                  {showTurnDivider && (
                    <div
                      style={{
                        fontSize: '13px',
                        fontWeight: 600,
                        color: '#64748b',
                        padding: idx === 0 ? '2px 2px 6px' : '12px 2px 6px',
                        borderTop: idx === 0 ? 'none' : '1px solid #e2e8f0',
                        marginTop: idx === 0 ? 0 : '6px',
                      }}
                    >
                      Lượt {step.turn}
                    </div>
                  )}
                  <div className="step-row">
                  <div className="step-main" style={{ flexDirection: 'column', alignItems: 'flex-start', gap: '2px' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '6px', width: '100%' }}>
                      <span className="type-pill">{label}</span>
                      <span className="step-name" title={step.name}>
                        {formatStepName(step.name)}
                      </span>
                    </div>
                    {subtitle && (
                      <span
                        className="step-clock"
                        style={{ paddingLeft: '2px', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis', maxWidth: '100%' }}
                        title={subtitle}
                      >
                        {subtitle}
                      </span>
                    )}
                  </div>
                  <div className="step-right">
                    {step.status === 'running' ? (
                      <span className="step-spinner" aria-label="Đang chạy" />
                    ) : (
                      <>
                        <div
                          className="step-metrics"
                          style={{
                            fontSize: '13px',
                            display: 'flex',
                            flexDirection: 'column',
                            alignItems: 'flex-end',
                            gap: '2px',
                            lineHeight: 1.3,
                            fontWeight: 600,
                          }}
                        >
                          <span
                            style={{ color: '#16a34a' }}
                            title={`Thời gian thực thi: ${formatDuration(step.duration_ms)}`}
                          >
                            {formatDuration(step.duration_ms)}
                          </span>
                          {stepUsage && (
                            <span
                              style={{ color: '#d97706' }}
                              title={usageTooltip(stepUsage)}
                            >
                              {formatTokens(stepUsage)}
                            </span>
                          )}
                        </div>
                      </>
                    )}
                  </div>
                </div>
                </React.Fragment>
              );
            })}
          </div>
        </div>
      ) : (
        <div className="json-view">
          <div className="json-toolbar">
            <div className="json-file-meta">
              <span className="json-filename mono">trace.json</span>
              <span className="json-stats mono">
                {jsonLineCount} lines · {jsonText.length} chars
              </span>
            </div>
            <button className="copy-btn" onClick={handleCopyJson}>
              {copied ? 'Đã copy!' : 'Copy JSON'}
            </button>
          </div>
          <div className="json-body">
            <div className="json-gutter mono" aria-hidden="true">
              {Array.from({ length: jsonLineCount }, (_, i) => (
                <div key={i}>{i + 1}</div>
              ))}
            </div>
            <pre className="json-pre">{highlightedJson}</pre>
          </div>
        </div>
      )}
    </aside>
  );
};
