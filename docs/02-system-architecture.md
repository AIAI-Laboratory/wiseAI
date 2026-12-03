# Kiến trúc hệ thống

## Sơ đồ mức cao

```mermaid
flowchart LR
    User[Người dùng] --> Web[React / Vite / TypeScript]
    Web -->|/studio proxy| API[FastAPI]
    API --> Pipeline[Pipeline service / executor]
    Pipeline --> Steps["input → normalize_brief → optimize_input → generate_image_prompts → generate_image"]
    Steps --> TextAdapter["Adapter văn bản: content-text"]
    Steps --> ImageAdapter["Adapter ảnh: content-image"]
    TextAdapter --> Gateway[LiteLLM Proxy]
    ImageAdapter --> Gateway
    Gateway --> Provider["API XAH tương thích OpenAI"]
    API --> DB[(SQLite)]
    Pipeline --> Artifacts[Filesystem artifact store]
    API --> Artifacts
```

Ứng dụng là modular monolith Python với frontend riêng trong `web/`. Migrations dùng Alembic và phải được áp dụng trước khi chạy backend. Mặc định database là `./data/studio.db`, artifact root là `data/artifacts`.

Compose cung cấp ba service: web phục vụ React và proxy `/studio` tới API, API chạy migration rồi khởi động FastAPI, và LiteLLM Proxy định tuyến model. Web chỉ mở trên localhost; SQLite và artifact dùng Docker volume riêng, không dùng chung `./data` trên host. Xem README để khởi động và backup.

## Thành phần

### Frontend và HTTP API

Frontend React/Vite/TypeScript chạy qua Vite; `web/vite.config.ts` proxy `/studio` tới `http://127.0.0.1:8000`. Backend đăng ký `GET /health` và các route Studio:

- `GET /studio/pipeline`
- `GET /studio/pipeline/config`, `PUT /studio/pipeline/config`
- `POST /studio/runs`, `GET /studio/runs/{run_id}`
- `POST /studio/runs/{run_id}/resume`
- `POST /studio/step-tests`
- `GET /studio/artifacts/{artifact_id}`

### Pipeline và step registry

`src/content_pipeline/application/steps/definitions.py` khai báo năm step theo thứ tự cùng input/output và field metadata. `build_default_registry` kiểm tra executor map phải có đúng các ID đã khai báo. `StepImplementations` cung cấp các executor tương ứng.

Để đăng ký step mới, cập nhật ID và definition/thứ tự trong `definitions.py`, thêm executor trong `implementations.py`, rồi bảo đảm mapping executor đưa vào default registry có đúng ID.

Tất cả step hiện dùng `EmptyConfig`; endpoint cấu hình có thể đọc/lưu cấu hình nhưng chưa cung cấp tùy chọn chỉnh sửa per-step.

### Định tuyến model

Các adapter văn bản và ảnh gọi LiteLLM Proxy cục bộ qua hai alias `content-text` và `content-image`. `config/litellm_config.yaml` ánh xạ alias tới ID model XAH; ứng dụng dùng `LITELLM_PROXY_API_KEY` để xác thực với proxy, còn proxy đọc `XAH_API_KEY` làm thông tin xác thực upstream. Proxy chạy thành tiến trình riêng tại `LITELLM_PROXY_URL`.

### Persistence và artifacts

SQLAlchemy async sử dụng SQLite mặc định `sqlite+aiosqlite:///./data/studio.db`. Alembic dùng `STUDIO_DATABASE_URL` nếu được đặt, nếu không dùng URL trong `alembic.ini`. Artifact bytes lưu qua filesystem store dưới `data/artifacts`, còn metadata liên kết với run được lưu trong database.

### Run lifecycle

API tạo run trả `202` với trạng thái `queued` và coordinator thực thi bất đồng bộ trong tiến trình. Step có thể ở trạng thái `running`, `succeeded`, `failed`, `skipped` hoặc `interrupted`. Resume chỉ chấp nhận run `failed` có step lỗi và bắt đầu lại từ step lỗi đó. Khi app khởi động, run còn `queued` hoặc `running` được đánh dấu `interrupted`; không tự động resume.

## Kiểm tra cục bộ

Backend dùng `uv run pytest -q`, `uv run ruff check .`, `uv run ruff format --check .` và `uv run mypy src`. Frontend dùng `npm test -- --run`, `npm run typecheck`, `npm run lint` và `npm run build` trong thư mục `web/`.
