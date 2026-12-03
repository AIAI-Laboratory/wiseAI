# Quyết định và câu hỏi còn mở

## Quyết định đã chốt

### D-001: Python modular monolith

Backend là package Python dạng `src/`, chia module theo trách nhiệm. Frontend React/Vite/TypeScript nằm trong `web/`.

### D-002: FastAPI làm HTTP entry point

FastAPI đăng ký health route và API Studio để đọc pipeline/config, tạo/xem/resume run, thử step và đọc artifact. Vite proxy `/studio` tới backend ở `127.0.0.1:8000`.

### D-003: Pipeline cố định năm bước

Thứ tự là `input`, `normalize_brief`, `optimize_input`, `generate_image_prompts`, `generate_image`. Developer thêm/đổi step trong `src/content_pipeline/application/steps/definitions.py` và `implementations.py`, bảo đảm registry nhận đúng executor map.

### D-004: SQLite và filesystem artifacts

SQLite mặc định `./data/studio.db`; artifact root mặc định `data/artifacts`. Alembic migrations phải chạy trước khi khởi động backend. `STUDIO_DATABASE_URL` có thể đặt URL database khác.

### D-005: uv quản lý backend Python

`uv` quản lý dependency, môi trường và các lệnh quality backend.

### D-006: Cấu hình per-step chưa có

Các endpoint đọc/lưu config pipeline đã được triển khai, nhưng mọi step khai báo `EmptyConfig`. Không có editable per-step options; đây là khoảng trống triển khai.

### D-007: LiteLLM Proxy quản lý định tuyến model

Backend gọi hai alias `content-text` và `content-image` qua tiến trình LiteLLM Proxy riêng. `config/litellm_config.yaml` quản lý các model ID; `LITELLM_PROXY_URL` và `LITELLM_PROXY_API_KEY` cấu hình kết nối ứng dụng–proxy, còn `XAH_API_KEY` là credential dùng chung cho upstream.

## Run lifecycle

Run mới được trả về trạng thái `queued` và xử lý bất đồng bộ trong tiến trình. Run lỗi có thể resume từ step lỗi đầu tiên. Khi app khởi động, run còn `queued` hoặc `running` được đánh dấu `interrupted`, không tự động resume.

## Câu hỏi còn mở

1. Brief cần chuẩn hóa thành những trường nào và xử lý trường thiếu/sai ra sao?
2. Cần những tùy chọn per-step nào và loại cấu hình nào sẽ thay thế `EmptyConfig`?
3. Định dạng, metadata và thời hạn lưu artifact là gì?
4. Có cần authentication, phân quyền hay rate limiting cho API không?
5. Có cần queue bền vững, timeout, hủy tác vụ hoặc tự động phục hồi run bị gián đoạn không?
6. Quy trình vận hành/deploy của ứng dụng và provider cần đáp ứng yêu cầu nào?

## Nguyên tắc

Chỉ chốt các lựa chọn còn mở khi có yêu cầu sử dụng hoặc bằng chứng vận hành. Không mô tả tính năng chưa triển khai như quyết định hay hành vi hiện có.
