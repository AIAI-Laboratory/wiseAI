# Mục tiêu và phạm vi

## Mục tiêu

Ứng dụng cung cấp Studio để chạy một workflow cố định: nhận brief, chuẩn hóa và tối ưu nội dung, tạo prompt ảnh, rồi tạo ảnh.

Ưu tiên:

- Đầu ra chính xác.
- Thời gian xử lý nhanh.
- Hành vi ổn định.
- Ranh giới dữ liệu rõ để có thể thay thế hoặc mở rộng từng bước.

## Phạm vi hiện có

- Giao diện React/Vite/TypeScript và API Python/FastAPI.
- Năm step theo thứ tự: `input`, `normalize_brief`, `optimize_input`, `generate_image_prompts`, `generate_image`.
- Tạo run toàn workflow và đọc trạng thái/attempt của run.
- Chạy thử một step, resume run lỗi và đọc artifact.
- Lưu trạng thái run/cấu hình/artifact metadata trong SQLite mặc định `./data/studio.db`; nội dung artifact nằm dưới `data/artifacts`.

API cấu hình pipeline đã có, nhưng mọi step hiện dùng `EmptyConfig`; chưa có tùy chọn per-step có thể chỉnh sửa. Đây là khoảng trống triển khai.

## Ngoài phạm vi hiện có

Chưa được triển khai hoặc chưa được chốt:

- Workflow tùy ý hoặc trình dựng workflow kéo thả.
- Cấu hình thực sự cho từng step.
- QA ảnh, chèn chữ/logo, đăng bài, lịch chạy hoặc phân phối nội dung.
- Hàng đợi bền vững hay tự động khởi động lại run bị gián đoạn khi tiến trình khởi động lại.
- Xác thực/phân quyền và giới hạn sử dụng.
- Hợp đồng brief chi tiết và chính sách lưu trữ artifact dài hạn.

## Tiêu chí

Người dùng có thể gửi brief, chạy workflow hoặc thử một step, theo dõi kết quả và mở artifact đã tạo. Cấu hình hiện tại không được mô tả như có các tùy chọn chỉnh sửa chưa tồn tại.
