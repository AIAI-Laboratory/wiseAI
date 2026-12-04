# Kiến trúc backend

## Phạm vi

Repository hiện chứa backend Python 3.12+ dùng FastAPI, không có frontend trong checkout này. Docker Compose định nghĩa `api` và `litellm`; API publish host port `9910` (container port `8000`), LiteLLM chỉ truy cập trong mạng Compose trên port `4000`.

## Sơ đồ runtime

```mermaid
flowchart LR
    Client[API client] --> API[FastAPI]
    API --> Routes[Health, Studio, conversations, media]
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
## Thành phần và ranh giới module

- `src/content_pipeline/main.py` tạo FastAPI app, cấu hình lifespan, khởi tạo adapters và persistence, rồi đăng ký routers.
- `src/content_pipeline/api/` chứa route handlers cho health, Studio, artifacts, conversations và image edits; route truy cập services qua dependencies hoặc `app.state`.
- `src/content_pipeline/application/pipeline/` điều phối cấu hình, thực thi run, resume và retry; `application/steps/` khai báo step, executor và registry.
- `src/content_pipeline/application/artifacts/` xử lý artifact qua service layer.
- `src/content_pipeline/domain/` chứa contracts và models của pipeline, platform, run và artifacts.
- `src/content_pipeline/adapters/` kết nối LiteLLM cho text/image generation và filesystem cho artifact bytes.
- `src/content_pipeline/infrastructure/persistence/` chứa database, SQLAlchemy models và repositories.
- `alembic/versions/` lưu schema migrations. Local mặc định dùng `./data/studio.db`; Compose dùng SQLite trong volume `/data`.

## HTTP API

`main.py` đăng ký các router health, Studio, artifacts, conversations, conversation-image và image-edit. FastAPI cung cấp Swagger UI tại `/docs`.

- Health: `GET /health`, `GET /health/llm`, `POST /health/llm/check`.
- Studio: `GET /studio/platforms`; pipeline/config tại `/studio/pipeline` và `/studio/pipeline/config`; tạo, liệt kê, đọc, resume run; tiến manual step; retry image variant; và step tests dưới `/studio`.
- Conversations: list/create tại `/studio/conversations`; messages, events, runs, conversation runs và image requests dưới `/studio/conversations`. `GET /studio/runs` liệt kê runs.
- Media: `GET /studio/artifacts/{artifact_id}`; tạo, liệt kê và đọc image edits dưới `/studio/image-edits`.

`GET /health/llm` kiểm tra kết nối tới proxy mà không gọi model. `POST /health/llm/check` probe các model alias được chọn (mặc định text và image) bằng provider request thật, có thể phát sinh chi phí. Image request và image edit nhận multipart upload; ảnh nguồn tối đa 10 MiB.

## Pipeline và vòng đời run

Thứ tự step được khai báo trong `application/steps/definitions.py`:

`input` → `normalize_brief` → `optimize_input` → `generate_posts` → `generate_image_prompts` → `generate_image`

`build_default_registry` kiểm tra executor khớp chính xác với các step ID đã khai báo. Cấu hình run được gộp theo thứ tự `defaults < platform profile < run override` rồi lưu snapshot. Pipeline tách nhánh theo platform; lỗi một nhánh không xóa kết quả nhánh khác. Resume chạy lại các nhánh lỗi; endpoint retry ảnh chạy lại một image variant cụ thể.

Run tự động được nhận ở trạng thái `queued` và lên lịch bởi coordinator trong process API. Manual run bắt đầu ở trạng thái `ready` và tiến từng step qua `/studio/runs/{run_id}/steps/next`. Khi khởi động, run còn `queued` hoặc `running` được đánh dấu `interrupted`, không tự động chạy lại. Endpoint cấu hình pipeline hiện có, nhưng cả sáu step vẫn dùng `EmptyConfig`.

## Model, cấu hình và lưu trữ

`config/platforms.yaml` chứa platform profile và các thiết lập generation mặc định; `prompts/<platform>.md` chứa prompt template. `config/litellm_config.yaml` ánh xạ `content-text` và `content-image` tới model upstream. API gọi proxy bằng `LITELLM_PROXY_URL` và `LITELLM_PROXY_API_KEY`; LiteLLM nhận `XAH_API_KEY` từ môi trường. `.env.example` chỉ chứa placeholder; giữ credential thật trong `.env`.

Async SQLAlchemy và SQLite lưu runs, conversations, pipeline config và artifact metadata. Filesystem artifact store giữ bytes artifact. Alembic áp dụng schema migrations. Compose lưu database và artifacts trong volume `studio-data`; local paths được điều khiển bởi `STUDIO_DATABASE_URL`, `STUDIO_ARTIFACT_ROOT` và `STUDIO_PLATFORM_CONFIG_PATH`.
