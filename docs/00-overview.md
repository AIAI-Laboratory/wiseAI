# Pipeline nội dung và tạo ảnh

## Trạng thái

Ứng dụng hiện có backend Python/FastAPI, frontend React/Vite/TypeScript và workflow cố định năm bước. Workflow nhận brief, chuẩn hóa và tối ưu nội dung, tạo prompt ảnh rồi tạo ảnh; schema brief và yêu cầu sản phẩm chi tiết vẫn có câu hỏi mở.

## Mục tiêu

Luồng hiện tại:

```text
brief → chuẩn hóa → tối ưu → tạo prompt ảnh → tạo ảnh
```

Ưu tiên: chính xác, nhanh, ổn định và có thể mở rộng từng bước theo nhu cầu thực tế.

## Stack hiện có

- FastAPI cung cấp API cho Studio và `GET /health`.
- React, Vite và TypeScript cung cấp giao diện; Vite proxy `/studio` tới API ở `127.0.0.1:8000`.
- SQLite mặc định tại `./data/studio.db`; artifact lưu dưới `data/artifacts`.
- Alembic quản lý schema; phải chạy migration trước khi khởi động backend.
- `uv` quản lý môi trường và dependency Python.
- LiteLLM Proxy cung cấp hai alias model: `content-text` và `content-image`. `config/litellm_config.yaml` ánh xạ cả hai tới API XAH tương thích OpenAI bằng `XAH_API_KEY`.

Workflow được khai báo theo thứ tự `input`, `normalize_brief`, `optimize_input`, `generate_image_prompts`, `generate_image`. API cho phép lấy pipeline/cấu hình, lưu cấu hình, tạo run, xem run, resume run lỗi, thử từng step và đọc artifact. Cấu hình step hiện đều là `EmptyConfig`, nên chưa có tùy chọn per-step có thể chỉnh sửa.

## Thứ tự đọc

1. [Mục tiêu và phạm vi](01-goals-and-scope.md)
2. [Kiến trúc hệ thống](02-system-architecture.md)
3. [Workflow và hợp đồng dữ liệu](03-workflow-and-data-contracts.md)
4. [Quyết định và câu hỏi còn mở](04-decisions-and-open-questions.md)

## Nguyên tắc chính

- Giữ workflow dễ hiểu, với trách nhiệm và đầu vào/đầu ra theo từng bước.
- Bước tạo ảnh sử dụng artifact được lưu và tham chiếu bởi run.
- Cấu hình các step chỉ khả dụng về mặt API hiện nay; tùy chọn chỉnh sửa chưa được triển khai.
- Mở rộng workflow qua registry và các executor tương ứng, không giả định các thành phần vận hành chưa có.
