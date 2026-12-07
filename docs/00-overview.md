# Pipeline nội dung và tạo ảnh

## Trạng thái

Ứng dụng có backend Python/FastAPI và Studio React/Vite. Giao diện workflow canvas lấy trạng thái từ các API run/workflow; nghiệp vụ và điều phối vẫn thuộc backend.

## Mục tiêu

Luồng hiện tại:

```text
brief → nghiên cứu → duyệt → phân tích → tạo nội dung → tạo ảnh
```

Ưu tiên: chính xác, nhanh, ổn định và có thể mở rộng từng bước theo nhu cầu thực tế.

## Stack hiện có

- FastAPI cung cấp API cho Studio và `GET /health`.
- Studio React/Vite tại `/` gọi API cùng origin; Swagger tại `/docs` vẫn có sẵn.
- SQLite mặc định tại `./data/studio.db`; artifact lưu dưới `data/artifacts`.
- Alembic quản lý schema; phải chạy migration trước khi khởi động backend.
- `uv` quản lý môi trường và dependency Python.
- LiteLLM Proxy cung cấp hai alias model: `content-text` và `content-image`. `config/litellm_config.yaml` ánh xạ cả hai tới API XAH tương thích OpenAI bằng `XAH_API_KEY`.

Workflow gồm sáu node hiển thị (idea, research, approval, analysis, content, image) ánh xạ tới các step nội bộ trong backend. Studio cho phép tạo run, theo dõi lịch sử/trạng thái, xem dữ liệu node và duyệt research; các API run và conversation vẫn là nguồn dữ liệu chính.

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
