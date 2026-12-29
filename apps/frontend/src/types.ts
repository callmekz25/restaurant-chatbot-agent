export type StepType = 'agent' | 'skill' | 'tool' | 'guardrail' | 'hook' | 'rag' | 'llm' | 'db' | 'plan' | 'context';
export type StepStatus = 'running' | 'ok' | 'blocked' | 'error';

export interface TokenUsage {
  prompt_tokens?: number;
  completion_tokens?: number;
  total_tokens?: number;
}

export interface CostInfo {
  estimated_cost_usd: number;
  price_per_1m_input_usd?: number;
  price_per_1m_output_usd?: number;
}

export interface TraceStep {
  step_id: string;
  parent_id?: string | null;
  turn?: number | null;
  trace_id?: string | null;
  type: StepType;
  name: string;
  status: StepStatus;
  duration_ms: number;
  usage?: TokenUsage | null;
  input?: unknown;
  output?: unknown;
  timestamp: string;
}

export interface ExecutionTrace {
  trace_id?: string | null;
  conversation_id?: string | null;
  turn_count?: number | null;
  stop_reason: string;
  model?: string;
  total_duration_ms: number;
  total_tokens?: number | null;
  usage?: TokenUsage | null;
  cost?: CostInfo | null;
  step_count: number;
  error_code?: string | null;
  steps: TraceStep[];
}

export interface ReservationPreorder {
  item_name: string;
  quantity: number;
  unit_price_vnd?: number;
  subtotal_vnd?: number;
  note?: string;
}

export interface ReservationCardData {
  kind: 'pending_booking' | 'booking' | 'reservation' | 'cancel';
  status: 'need_confirm' | 'confirmed' | 'cancelled' | string;
  needs_confirmation?: boolean;
  reservation_id?: string | null;
  table_id?: string | null;
  customer_name?: string | null;
  phone_number?: string | null;
  date_time?: string | null;
  party_size?: number | null;
  area?: string | null;
  preorders?: ReservationPreorder[];
  food_subtotal_vnd?: number;
  vip_surcharge_vnd?: number;
  estimated_total_vnd?: number;
  deposit_required?: boolean;
  deposit_amount_vnd?: number;
}

export interface ChatMessage {
  id: string;
  conversation_id: string;
  role: 'user' | 'assistant';
  content: string;
  trace: ExecutionTrace | null;
  created_at: string;
}

export interface Conversation {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}
