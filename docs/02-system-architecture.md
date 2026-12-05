# Kiến trúc backend

## Phạm vi

Repository dùng Python 3.12+ và FastAPI; frontend React/TypeScript/Vite được build thành static assets trong cùng image API. Docker Compose chỉ publish host port `9910` cho `api`; LiteLLM vẫn là service nội bộ trên port `4000`.

## Sơ đồ runtime

```mermaid
flowchart LR
    Browser[Browser] --> API[FastAPI]
    API --> Studio[Static Studio preview]
    API --> Routes[Health and Studio API routes]
    Routes --> Pipeline[Pipeline service]
    Pipeline --> Executor[Executor and step registry]
    Executor --> Steps[Six ordered steps]
    Steps --> Text[Text adapter]
    Steps --> Image[Image adapter]
    Text --> LiteLLM[LiteLLM Proxy]
    Image --> LiteLLM
    LiteLLM --> XAH[XAH API]
    API --> DB[SQLite]
    API --> Files[Filesystem artifact store]
    Pipeline --> DB
    Pipeline --> Files
    Chat[Conversation service] --> Text
```

Compose mounts the named `studio-data` volume at `/data`; the SQLite database and artifacts live there. The API waits for LiteLLM's health check. Its container command applies Alembic migrations before starting Uvicorn. Local defaults use `./data/studio.db` and `data/artifacts`; see `README.md` for setup and volume handling.

Docker build frontend bằng Node trong stage riêng, sau đó copy `web/dist` vào image FastAPI. `GET /` phục vụ Studio UI và `/assets/*` phục vụ bundle; cả hai dùng cùng origin/port với API. Studio gọi các route conversation, run, image và artifact hiện có; các thao tác có side effect chỉ chạy sau submit rõ ràng. Compose không có frontend service hoặc public port thứ hai.

## Thành phần và ranh giới module

- `src/content_pipeline/main.py` tạo FastAPI app, cấu hình lifespan, khởi tạo adapters và persistence, đăng ký API routers rồi mới đăng ký static frontend routes.
- `web/` chứa prototype React/TypeScript/Vite; Docker build app này và đóng gói assets vào image API hiện có.
- `src/content_pipeline/api/` chứa route handlers cho health, Studio, artifacts, conversations và image edits; route truy cập services qua dependencies hoặc `app.state`.
- `src/content_pipeline/application/pipeline/` điều phối cấu hình, thực thi run, resume và retry; `application/steps/` khai báo step, executor và registry.
- `src/content_pipeline/application/artifacts/` xử lý artifact qua service layer.
- `src/content_pipeline/domain/` chứa contracts và models của pipeline, platform, run và artifacts.
- `src/content_pipeline/adapters/` kết nối LiteLLM cho text/image generation và filesystem cho artifact bytes.
- `src/content_pipeline/infrastructure/persistence/` chứa database, SQLAlchemy models và repositories.
- `alembic/versions/` lưu schema migrations. Local mặc định dùng `./data/studio.db`; Compose dùng SQLite trong volume `/data`.

## HTTP API

`main.py` đăng ký các router health, Studio, artifacts, conversations, conversation-image và image-edit trước static UI routes. FastAPI cung cấp Swagger UI tại `/docs`; Studio UI ở `/`.

- Health: `GET /health`, `GET /health/llm`, `POST /health/llm/check`.
- Studio: `GET /studio/platforms`; pipeline/config tại `/studio/pipeline` và `/studio/pipeline/config`; tạo, liệt kê, đọc, resume run; tiến manual step; retry image variant; và step tests dưới `/studio`.
- Conversations: list/create tại `/studio/conversations`; messages, events, runs, conversation runs và image requests dưới `/studio/conversations`. `GET /studio/runs` liệt kê runs.
- Media: `GET /studio/artifacts/{artifact_id}`; tạo, liệt kê và đọc image edits dưới `/studio/image-edits`.

Studio không gọi `POST /health/llm/check` khi tải trang. `GET /health/llm` kiểm tra kết nối tới proxy mà không gọi model. Image request và image edit nhận multipart upload; ảnh nguồn tối đa 10 MiB.


## Pipeline và vòng đời run

Thứ tự step được khai báo trong `application/steps/definitions.py`:

`input` → `normalize_brief` → `optimize_input` → `generate_posts` → `generate_image_prompts` → `generate_image`

`build_default_registry` kiểm tra executor khớp chính xác với các step ID đã khai báo. Cấu hình run được gộp theo thứ tự `defaults < platform profile < run override` rồi lưu snapshot. Pipeline tách nhánh theo platform; lỗi một nhánh không xóa kết quả nhánh khác. Resume chạy lại các nhánh lỗi; endpoint retry ảnh chạy lại một image variant cụ thể.

Run tự động được nhận ở trạng thái `queued` và lên lịch bởi coordinator trong process API. Manual run bắt đầu ở trạng thái `ready` và tiến từng step qua `/studio/runs/{run_id}/steps/next`. Khi khởi động, run còn `queued` hoặc `running` được đánh dấu `interrupted`, không tự động chạy lại. Endpoint cấu hình pipeline hiện có, nhưng cả sáu step vẫn dùng `EmptyConfig`.

## Model, cấu hình và lưu trữ

`config/platforms.yaml` chứa platform profile và các thiết lập generation mặc định; `prompts/<platform>.md` chứa prompt template. `config/litellm_config.yaml` ánh xạ `content-text` và `content-image` tới model upstream. API gọi proxy bằng `LITELLM_PROXY_URL` và `LITELLM_PROXY_API_KEY`; LiteLLM nhận `XAH_API_KEY` từ môi trường. `.env.example` chỉ chứa placeholder; giữ credential thật trong `.env`.

Async SQLAlchemy và SQLite lưu runs, conversations, pipeline config và artifact metadata. Filesystem artifact store giữ bytes artifact. Alembic áp dụng schema migrations. Compose lưu database và artifacts trong volume `studio-data`; local paths được điều khiển bởi `STUDIO_DATABASE_URL`, `STUDIO_ARTIFACT_ROOT` và `STUDIO_PLATFORM_CONFIG_PATH`.
