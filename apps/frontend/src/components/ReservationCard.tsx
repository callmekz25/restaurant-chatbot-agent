import React, { useState } from 'react';
import { ExecutionTrace, ReservationCardData } from '../types';

const AREA_LABELS: Record<string, string> = {
  quiet: 'Khu yên tĩnh',
  garden: 'Sân vườn',
  vip: 'Phòng VIP',
};

const STATUS_LABELS: Record<string, string> = {
  need_confirm: 'Chờ xác nhận',
  confirmed: 'Đã xác nhận',
  cancelled: 'Đã hủy',
};

function formatVnd(amount: number): string {
  return `${new Intl.NumberFormat('vi-VN').format(Math.round(amount))}đ`;
}

function formatDateTimeVi(value: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2}) (\d{2}:\d{2})$/.exec(value.trim());
  if (!match) return value;
  const [, year, month, day, time] = match;
  return `${time} · ${day}/${month}/${year}`;
}

export function extractReservationCard(
  trace: ExecutionTrace | null | undefined,
): ReservationCardData | null {
  if (!trace || !Array.isArray(trace.steps)) return null;
  const root = trace.steps.find((s) => s.type === 'agent' && s.name === 'orchestrator');
  const output = root?.output as Record<string, unknown> | null | undefined;
  const artifacts = output?.artifacts as Record<string, unknown> | null | undefined;
  const card = artifacts?.reservation_card;
  if (!card || typeof card !== 'object' || Array.isArray(card)) return null;
  return card as ReservationCardData;
}

interface Props {
  card: ReservationCardData;
  isLatest: boolean;
  disabled: boolean;
  onQuickReply: (text: string) => void;
}

export const ReservationCard: React.FC<Props> = ({ card, isLatest, disabled, onQuickReply }) => {
  const [copiedId, setCopiedId] = useState(false);

  const handleCopy = async (e: React.MouseEvent, id: string) => {
    e.stopPropagation();
    try {
      await navigator.clipboard.writeText(id);
      setCopiedId(true);
      setTimeout(() => setCopiedId(false), 1500);
    } catch {
      setCopiedId(false);
    }
  };

  const handleQuick = (e: React.MouseEvent, text: string) => {
    e.stopPropagation();
    if (!disabled) onQuickReply(text);
  };

  const preorders = Array.isArray(card.preorders) ? card.preorders : [];
  const isPendingCancel = card.kind === 'reservation' && card.status === 'confirmed' && card.needs_confirmation;
  const isPendingBooking = card.kind === 'pending_booking' && card.needs_confirmation;
  const isIncompletePending =
    card.kind === 'pending_booking' &&
    (!card.customer_name ||
      !card.phone_number ||
      !card.date_time ||
      !card.party_size ||
      !card.area ||
      !(card.area in AREA_LABELS));
  if (isIncompletePending) {
    return null;
  }
  const hasTotals =
    (typeof card.estimated_total_vnd === 'number' && card.estimated_total_vnd > 0) ||
    typeof card.deposit_required === 'boolean';

  return (
    <div className="output-extras" onClick={(e) => e.stopPropagation()}>
      <div className="booking-card">
        <div className="booking-card-title" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <span>{card.kind === 'cancel' ? 'Đơn đặt bàn đã hủy' : 'Thông tin đặt bàn'}</span>
          <span className="chip-code">{STATUS_LABELS[card.status] ?? card.status}</span>
        </div>

        <div className="booking-grid">
          {card.reservation_id && (
            <div className="booking-field booking-field-wide">
              <span className="booking-label">Mã đơn</span>
              <span className="booking-value booking-code-value">
                <span className="chip-code">{card.reservation_id}</span>
                <button
                  type="button"
                  className="chip-copy-btn"
                  onClick={(e) => void handleCopy(e, card.reservation_id!)}
                >
                  {copiedId ? 'Đã copy' : 'Copy'}
                </button>
              </span>
            </div>
          )}
          {card.customer_name && (
            <div className="booking-field">
              <span className="booking-label">Khách hàng</span>
              <span className="booking-value">{card.customer_name}</span>
            </div>
          )}
          {card.phone_number && (
            <div className="booking-field">
              <span className="booking-label">Số điện thoại</span>
              <span className="booking-value">{card.phone_number}</span>
            </div>
          )}
          {card.date_time && (
            <div className="booking-field booking-field-wide">
              <span className="booking-label">Thời gian</span>
              <span className="booking-value">{formatDateTimeVi(card.date_time)}</span>
            </div>
          )}
          {typeof card.party_size === 'number' && card.party_size > 0 && (
            <div className="booking-field">
              <span className="booking-label">Số khách</span>
              <span className="booking-value">{card.party_size} người</span>
            </div>
          )}
          {card.area && (
            <div className="booking-field">
              <span className="booking-label">Khu vực</span>
              <span className="booking-value">{AREA_LABELS[card.area] ?? card.area}</span>
            </div>
          )}
          {card.table_id && (
            <div className="booking-field">
              <span className="booking-label">Mã bàn</span>
              <span className="booking-value">
                <span className="chip-code">{card.table_id}</span>
              </span>
            </div>
          )}
        </div>

        {preorders.length > 0 && (
          <div className="booking-preorders">
            <span className="booking-label">Món đặt trước</span>
            <ul className="preorder-list">
              {preorders.map((item, idx) => (
                <li key={`${item.item_name}-${idx}`} className="preorder-item">
                  <div className="preorder-name">
                    <strong>{item.quantity}×</strong> {item.item_name}
                    {item.note ? <span className="preorder-note"> ({item.note})</span> : null}
                  </div>
                  {typeof item.subtotal_vnd === 'number' && item.subtotal_vnd > 0 && (
                    <span className="preorder-price">{formatVnd(item.subtotal_vnd)}</span>
                  )}
                </li>
              ))}
            </ul>
          </div>
        )}

        {hasTotals && (
          <div className="booking-totals">
            {typeof card.food_subtotal_vnd === 'number' && card.food_subtotal_vnd > 0 && (
              <div className="total-row">
                <span>Tạm tính món</span>
                <span>{formatVnd(card.food_subtotal_vnd)}</span>
              </div>
            )}
            {typeof card.vip_surcharge_vnd === 'number' && card.area === 'vip' && (
              <div className="total-row">
                <span>Phụ thu phòng VIP</span>
                <span>
                  {card.vip_surcharge_vnd > 0
                    ? formatVnd(card.vip_surcharge_vnd)
                    : 'Miễn phí (từ 3.000.000đ)'}
                </span>
              </div>
            )}
            {typeof card.estimated_total_vnd === 'number' && card.estimated_total_vnd > 0 && (
              <div className="total-row total-row-strong">
                <span>Tổng tạm tính</span>
                <span>{formatVnd(card.estimated_total_vnd)}</span>
              </div>
            )}
            {card.deposit_required === true && (
              <div className="total-row total-row-deposit">
                <span>Đặt cọc (30%)</span>
                <span>
                  {typeof card.deposit_amount_vnd === 'number' && card.deposit_amount_vnd > 0
                    ? formatVnd(card.deposit_amount_vnd)
                    : '30% (tối thiểu 500.000đ)'}
                </span>
              </div>
            )}
            {card.deposit_required === false && (
              <div className="total-row total-row-no-deposit">
                <span>Đặt cọc</span>
                <span>Không cần cọc</span>
              </div>
            )}
          </div>
        )}
      </div>

      {isLatest && (isPendingBooking || isPendingCancel) && (
        <div className="output-notice confirm-notice">
          <span className="notice-text">
            {isPendingCancel
              ? `Vui lòng xác nhận nếu anh/chị muốn hủy đơn ${card.reservation_id ?? ''}.`
              : card.deposit_required
                ? 'Vui lòng xác nhận thông tin đặt bàn và đồng ý đặt cọc để tạo đơn.'
                : 'Vui lòng xác nhận thông tin đặt bàn trước khi tạo đơn.'}
          </span>
          <div className="notice-actions">
            {isPendingBooking ? (
              <>
                <button
                  type="button"
                  className="quick-action-btn primary"
                  disabled={disabled}
                  onClick={(e) =>
                    handleQuick(
                      e,
                      card.deposit_required
                        ? 'Tôi xác nhận thông tin đặt bàn và đồng ý đặt cọc, vui lòng tạo đơn giúp tôi.'
                        : 'Tôi xác nhận thông tin đặt bàn, vui lòng tạo đơn giúp tôi.',
                    )
                  }
                >
                  {card.deposit_required ? 'Xác nhận đặt cọc & đặt bàn' : 'Xác nhận đặt bàn'}
                </button>
                <button
                  type="button"
                  className="quick-action-btn secondary"
                  disabled={disabled}
                  onClick={(e) => handleQuick(e, 'Tôi muốn chỉnh sửa lại thông tin trước khi chốt đặt bàn.')}
                >
                  Chỉnh sửa
                </button>
              </>
            ) : (
              <>
                <button
                  type="button"
                  className="quick-action-btn primary"
                  disabled={disabled}
                  onClick={(e) =>
                    handleQuick(e, `Tôi xác nhận hủy đơn ${card.reservation_id ?? ''}.`)
                  }
                >
                  Xác nhận hủy đơn
                </button>
                <button
                  type="button"
                  className="quick-action-btn secondary"
                  disabled={disabled}
                  onClick={(e) => handleQuick(e, 'Không hủy nữa, giữ nguyên đơn giúp tôi.')}
                >
                  Giữ nguyên
                </button>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
