# Hướng dẫn đọc thành phần, món chay & dị ứng

- Luôn đối chiếu trực tiếp `ingredients` và `options` từ kết quả `search_menu`; không dùng trường cũ `allergens`.
- Khi khách hỏi về món chay: kiểm tra kỹ không có hải sản, thịt, nước dùng xương.
- Khi khách chủ động báo dị ứng: liệt kê rõ món có chứa thành phần cần tránh, loại bỏ món xung đột và gợi ý tùy chọn bỏ/đổi nguyên liệu nếu có.
- Không chủ động hỏi khách có dị ứng không.
- Giữ nguyên tên món chính xác (`item_name`) và `price_vnd` khi bàn giao sang đặt bàn.
