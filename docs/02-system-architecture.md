# Kiến trúc backend

## Phạm vi

Repository dùng Python 3.12+ với FastAPI và React/TypeScript/Vite. Docker Compose publish host port `9910` cho ứng dụng; frontend build được phục vụ cùng origin bởi FastAPI, còn LiteLLM vẫn là service nội bộ trên port `4000`.

## Sơ đồ runtime

```mermaid
flowchart LR
    Browser[React Studio] --> Static[FastAPI static UI]
    Browser --> Routes[Health and Studio API routes]
    Client[External API client] --> Routes
    Routes --> WorkflowAPI[Workflow API]
    WorkflowAPI --> Pipeline[Pipeline service]
    Routes --> Pipeline
    Pipeline --> Executor[Executor and step registry]
    Executor --> Steps[Eight internal steps<br/>six visible workflow nodes]
    Steps --> Text[Text adapter]
    Steps --> Image[Image adapter]
    Steps --> Research[Research adapter]
    Research --> Search[Exa Search API]
    Research --> Text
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

Docker image build frontend bằng Vite rồi copy build output vào runtime image; FastAPI phục vụ UI tại `/` và assets tĩnh, còn API docs vẫn ở `/docs`. Local development chạy Vite riêng và proxy `/studio` cùng `/health` sang API.

## Thành phần và ranh giới module

- `src/content_pipeline/main.py` tạo FastAPI app, cấu hình lifespan, khởi tạo adapters và persistence, đăng ký các API routers.
- `src/content_pipeline/api/` chứa route handlers cho health, Studio, workflow, artifacts, conversations và image generation; route truy cập services qua dependencies hoặc `app.state`.
- `src/content_pipeline/application/pipeline/` điều phối cấu hình, thực thi run, resume, approval và regeneration; `application/steps/` khai báo step, executor và registry.
- `src/content_pipeline/domain/workflow.py` khai báo sáu node nhìn thấy, thứ tự phụ thuộc và mapping tới step nội bộ; `domain/` còn chứa contracts và models của pipeline, platform, run và artifacts.
- `src/content_pipeline/adapters/research/` chứa client gọi Exa Search API bằng credential phía server; `adapters/` cũng kết nối LiteLLM cho text/image generation và filesystem cho artifact bytes.
- `src/content_pipeline/infrastructure/persistence/` chứa database, SQLAlchemy models và repositories.
- `alembic/versions/` lưu schema migrations. Local mặc định dùng `./data/studio.db`; Compose dùng SQLite trong volume `/data`.

## HTTP API

`main.py` đăng ký các router health, Studio, artifacts, conversations, conversation-image, workflow và image-generation, sau đó phục vụ `web/dist` nếu có. FastAPI cung cấp Swagger UI tại `/docs`; static frontend không thay thế hoặc bắt lỗi API routes.

- Health: `GET /health`, `GET /health/llm`, `POST /health/llm/check`.
- Studio: `GET /studio/platforms`; pipeline/config tại `/studio/pipeline` và `/studio/pipeline/config`; tạo, liệt kê, đọc, resume run; tiến manual step; retry image variant; và step tests dưới `/studio`.
- Workflow: `GET /studio/runs/{run_id}/workflow` trả node status, dependency, attempts và các version; `POST /studio/runs/{run_id}/research/approve` duyệt phiên bản nghiên cứu hiện tại; `POST /studio/runs/{run_id}/nodes/{node_id}/regenerate` chạy lại một node.
- Conversations: list/create tại `/studio/conversations`; messages, events, runs, conversation runs và image requests dưới `/studio/conversations`. `GET /studio/runs` liệt kê runs.
- Media: `GET /studio/artifacts/{artifact_id}`; tạo, liệt kê và đọc image generations dưới `/studio/image-generations`.

Studio gọi các route run, platforms và workflow hiện có; không tạo dữ liệu demo hoặc gọi model-probe khi tải trang. Vite proxy cho phép phát triển cùng origin; CORS backend chỉ cho phép các origin localhost của Vite. `GET /health/llm` kiểm tra kết nối tới proxy mà không gọi model. Image requests nhận multipart upload; ảnh nguồn tối đa 10 MiB.

## Pipeline và vòng đời workflow

`domain/workflow.py` định nghĩa sáu node cố định và dependency:

| Node | Step nội bộ |
| --- | --- |
| Idea | `input` |
| Web research | `research_web` |
| Approval | `approve_research` |
| Analysis | `normalize_brief` → `optimize_input` |
| Post content | `generate_posts` |
| Related image | `generate_image_prompts` → `generate_image` |

Thứ tự được giữ cố định: ảnh liên quan luôn dùng nội dung bài viết đã tạo. `build_default_registry` xác minh executor khớp chính xác tám `STEP_IDS` trong `application/steps/definitions.py`. Cấu hình run được gộp theo thứ tự `defaults < platform profile < run override` rồi lưu snapshot; lỗi một nhánh platform không xóa kết quả các nhánh khác.

Run tự động được nhận ở trạng thái `queued`. Sau `research_web`, run dừng ở `awaiting_approval`; API duyệt chỉ chấp nhận phiên bản nghiên cứu mới nhất đã thành công rồi lên lịch `normalize_brief` và các bước sau. Manual run vẫn tiến từng step qua `/studio/runs/{run_id}/steps/next`, với trạng thái review riêng.

`api/workflows.py` cung cấp ba route workflow. `GET /studio/runs/{run_id}/workflow` gom các attempt theo node và trả `available_versions`, nguồn cùng trạng thái. Backend so sánh `upstream_versions` đã lưu với phiên bản đầu vào hiện tại để xác định `stale`. Regeneration chỉ chạy các step thuộc node được yêu cầu, giữ attempt cũ và khiến kết quả downstream có tham chiếu đầu vào cũ được đánh dấu stale. Đổi upstream không tự gọi provider để regenerate.

Run tự động được điều phối trong process API; manual run bắt đầu ở `ready`. Khi khởi động, run còn `queued` hoặc `running` được đánh dấu `interrupted`, không tự chạy lại. Resume chạy lại nhánh lỗi; retry ảnh nhắm tới một variant lỗi cụ thể.

## Model, cấu hình và lưu trữ

`config/platforms.yaml` chứa platform profile và các thiết lập generation; `prompts/<platform>.md` chứa prompt template. `config/litellm_config.yaml` ánh xạ `content-text` và `content-image` tới model upstream. API gọi proxy bằng `LITELLM_PROXY_URL` và `LITELLM_PROXY_API_KEY`; LiteLLM nhận `XAH_API_KEY` từ môi trường.

`WebSearchClient` gọi official Exa Search API qua HTTPS, gửi `EXA_API_KEY` trong header `x-api-key`, dùng Lite Search với highlights và giới hạn request ở 10 giây. Khóa được đọc từ môi trường và không gửi xuống frontend. Brief được gửi tới Exa dưới dạng truy vấn tìm kiếm; không đưa credentials hoặc dữ liệu nhạy cảm vào brief. Thiếu key, lỗi provider hoặc không có nguồn hợp lệ khiến step nghiên cứu thất bại thay vì trả nội dung không trích dẫn. Client chỉ giữ nguồn có title, URL HTTP(S) và excerpt hợp lệ, rồi lưu timestamp truy xuất. Step nghiên cứu tổng hợp nguồn qua text adapter, kiểm tra source ID cho finding có dẫn nguồn và đánh dấu riêng inference. Tests dùng HTTP mock, không gọi provider thật.

Async SQLAlchemy và SQLite lưu runs, conversations, pipeline config và artifact metadata. Filesystem artifact store giữ bytes artifact. Alembic áp dụng schema migrations. Compose lưu database và artifacts trong volume `studio-data`; local paths được điều khiển bởi `STUDIO_DATABASE_URL`, `STUDIO_ARTIFACT_ROOT` và `STUDIO_PLATFORM_CONFIG_PATH`.
