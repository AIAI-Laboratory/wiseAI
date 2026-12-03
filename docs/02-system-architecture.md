# Kiến trúc backend

## Phạm vi

Repository hiện chứa backend Python 3.12+ dùng FastAPI. Không có frontend trong checkout này. Docker Compose định nghĩa hai service: `api` và `litellm`; API được publish trên host port `9910`, LiteLLM chỉ mở cổng `4000` trong mạng Compose.

## Sơ đồ runtime

```mermaid
flowchart LR
    Client[API client] --> API[FastAPI]
    API --> Routes[Health, Studio, conversation, image-edit routes]
    Routes --> Pipeline[Pipeline service]
    Pipeline --> Executor[Pipeline executor and step registry]
    Executor --> Steps[Six ordered steps]
    Steps --> Text[Text adapter]
    Steps --> Image[Image adapter]
    Text --> LiteLLM[LiteLLM Proxy]
    Image --> LiteLLM
    LiteLLM --> XAH[XAH OpenAI-compatible API]
    API --> DB[SQLite]
    API --> Files[Filesystem artifact store]
    Pipeline --> DB
    Pipeline --> Files
```

Trong Docker, `api` và `litellm` chạy cùng một network; SQLite và artifacts nằm trong volume `studio-data`, được mount tại `/data`. Khi khởi động, API chạy Alembic migrations trước khi khởi chạy Uvicorn. Xem `README.md` để chạy local, Compose và backup.

## Thành phần và ranh giới module

- `src/content_pipeline/main.py` tạo FastAPI app, cấu hình lifespan, kết nối adapters và persistence, rồi đăng ký routers.
- `src/content_pipeline/api/` chứa route handlers cho health, Studio, artifacts, conversations và image edits. Route gọi các service qua dependencies hoặc `app.state`.
- `src/content_pipeline/application/pipeline/` điều phối cấu hình, thực thi run, resume và retry; `application/steps/` khai báo step, executor và registry.
- `src/content_pipeline/domain/` chứa contracts và models của pipeline, platform, run và artifacts.
- `src/content_pipeline/adapters/` kết nối LiteLLM cho text/image generation và filesystem cho artifact bytes.
- `src/content_pipeline/infrastructure/persistence/` chứa database, SQLAlchemy models và repositories.
- `alembic/versions/` lưu schema migrations. Local mặc định dùng `./data/studio.db`; Compose dùng SQLite trong volume `/data`.

## HTTP API

`main.py` đăng ký các router health, Studio, artifacts, conversations và image edits. FastAPI cung cấp Swagger UI tại `/docs`.

- Health: `GET /health`, `GET /health/llm`, `POST /health/llm/check`.
- Studio: platform profiles, pipeline/config, run create/read/resume, manual-step advance, per-image-variant retry và step tests nằm dưới `/studio`.
- Conversations: create/list conversations, messages, events, runs và image requests nằm dưới `/studio/conversations`.
- Artifacts và image edits nằm dưới `/studio/artifacts` và `/studio/image-edits`.

`GET /health/llm` kiểm tra kết nối tới proxy mà không gọi model. `POST /health/llm/check` gọi thật các alias `content-text` và `content-image`, có thể phát sinh chi phí.

## Pipeline và vòng đời run

Thứ tự step được khai báo trong `application/steps/definitions.py`:

`input` → `normalize_brief` → `optimize_input` → `generate_posts` → `generate_image_prompts` → `generate_image`

`build_default_registry` kiểm tra executor khớp chính xác với các step ID đã khai báo. Cấu hình run được gộp theo thứ tự `defaults < platform profile < run override` rồi lưu snapshot. Pipeline tách nhánh theo platform; lỗi một nhánh không xóa kết quả nhánh khác. Resume chạy lại các nhánh lỗi; endpoint retry ảnh chạy lại một image variant cụ thể.

Run tự động được nhận ở trạng thái `queued` và lên lịch bởi coordinator trong process API. Chế độ manual tiến từng step qua `/studio/runs/{run_id}/steps/next`. Khi khởi động, run còn `queued` hoặc `running` được đánh dấu `interrupted`, không tự động chạy lại. Endpoint cấu hình pipeline hiện có, nhưng cả sáu step vẫn dùng `EmptyConfig`.

## Model, cấu hình và lưu trữ

`config/platforms.yaml` chứa profile theo platform; `prompts/<platform>.md` chứa prompt. `config/litellm_config.yaml` ánh xạ hai alias `content-text` và `content-image` tới model upstream. API gọi proxy bằng `LITELLM_PROXY_URL` và `LITELLM_PROXY_API_KEY`; LiteLLM nhận `XAH_API_KEY` từ môi trường. Không lưu credential thật trong file được commit.

SQLAlchemy async và SQLite lưu run, conversation, cấu hình và metadata artifact. Filesystem store giữ bytes artifact. Alembic áp dụng migration; trong Compose, database và files được lưu ở volume `studio-data`.

## Kiểm tra local

Các lệnh backend trong README:

```sh
uv run pytest -q
uv run ruff check .
uv run ruff format --check .
uv run mypy src
```
