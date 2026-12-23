---
name: searching-policies
description: >-
  Tra cứu thông tin và chính sách nhà hàng gồm giới thiệu quán, thực đơn tổng quan,
  bãi đậu xe, khu vực ngồi, giờ mở cửa, địa chỉ, hotline, đặt cọc đoàn đông,
  hủy hoặc đổi bàn, giữ bàn và chính sách đặt món trước.
allowed-tools: search_restaurant_info
---

## Khi nào dùng
Khách hỏi quán bán gì, có dịch vụ gì, bãi xe, khu yên tĩnh, sân vườn, phòng VIP, giờ mở cửa, địa chỉ, cọc, hủy hoặc đổi bàn, thời gian giữ bàn hoặc chính sách đặt món trước.

## Quy trình
1. Gọi `search_restaurant_info(query, top_k=3)` với truy vấn ngắn theo chủ đề như `bãi đậu ô tô`, `đặt cọc đoàn đông`, `giờ mở cửa`, `nhà hàng bán gì`.
2. Hỏi nhiều chủ đề thì gọi song song, mỗi lần một chủ đề.
3. Trả lời đúng con số trong kết quả về sức chứa, giờ phục vụ, phần trăm cọc, thời hạn hủy. Không suy đoán.
4. Gặp `NOT_FOUND`: thử từ khóa khác theo `recovery_hint`; vẫn không có thì mời khách gọi hotline.

## Ví dụ tình huống
- "Quán có chỗ đậu ô tô không?" → bãi miễn phí phía sau 15 xe 4–7 chỗ, bảo vệ 24/7, xe 16 chỗ báo trước 2 tiếng.
- "Đoàn 10 người có phải cọc không?" → cọc 30%, tối thiểu 500.000đ.
- "Hủy bàn có mất cọc không?" → hoàn hoặc bảo lưu 100% nếu báo trước 4 tiếng.
