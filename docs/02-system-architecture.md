# Kiến trúc hệ thống

## Khi chạy

```mermaid
flowchart LR
    Browser[Trình duyệt cục bộ] -->|GET /| API[Ứng dụng FastAPI]
    API --> Page[Khung giao diện web]
    Browser -->|Gọi API trực tiếp nếu cần| API
    API --> LLM[LLMClient]
    API --> Search[WebSearchClient]
    API --> Research[ResearchService]
    API --> Content[ContentWorkflowService]
    API --> Images[ImageGenerator]
    LLM --> LiteLLM[LiteLLM Python SDK]
    Images --> LiteLLM
    LiteLLM --> XAH[Endpoint tương thích XAH]
    Search --> Tavily[API Tavily]
    Research --> Search
    Research --> LLM
    Content --> LLM
```

`create_app()` tạo client nhà cung cấp từ `Settings`, truyền chúng vào các router tính năng đã đăng ký và đăng ký route kiểm tra trạng thái. Hàm này cũng cài middleware, phục vụ giao diện tại `/`, tài nguyên web dưới `/static/` và tệp thương hiệu dưới `/brand/`.

## Các module

- `src/wiseai/api.py` ghép ứng dụng FastAPI, middleware, route kiểm tra trạng thái, các router tính năng và đường dẫn tệp thương hiệu.
- `src/wiseai/settings.py` đọc URL nhà cung cấp, model, khóa API, kích thước ảnh và thời gian chờ từ biến môi trường.
- `src/wiseai/providers/llm.py` gọi `litellm.acompletion` để nhận phản hồi văn bản không streaming; `providers/search.py` gọi Tavily và lọc URL nguồn sai định dạng hoặc không dùng HTTP(S); `providers/images.py` gọi `litellm.aimage_generation`.
- `src/wiseai/features/qa/`, `search/`, `research/`, `images/` và `content_workflow/` chứa schema riêng cho từng tính năng và hàm tạo APIRouter được truyền dependency. `features/research/service.py` kết hợp kết quả tìm kiếm với phần tổng hợp bằng model văn bản. `features/content_workflow/service.py` lập kế hoạch và soạn bản nháp bằng model văn bản, không lưu kết quả.
- `src/wiseai/features/intake/` nhận text/file, gửi nguồn tới model để trích xuất và kiểm tra đầu ra chuẩn hóa. Các file trong một batch chạy đồng thời với semaphore tối đa 10 lời gọi LLM cho mỗi tiến trình API. File không được lưu; mỗi nguồn mang ID để bước kế tiếp tham chiếu.
- Các module tương thích cũ ở cấp cao nhất như `llm.py`, `search.py`, `images.py` và `research.py` export lại mã ở vị trí mới để giữ các import cũ hoạt động.
- `web/index.html` là khung giao diện tại `/`; `web/main.jsx` dựng trang bằng React và Mantine, gọi các API tính năng riêng lẻ; `web/app.css` định kiểu giao diện. `npm run build:web` dùng esbuild tạo `web/dist/main.js`, được phục vụ dưới `/static/dist/`. `web/tokens.css` được sinh từ `tokens/*.json`.

LiteLLM được dùng dưới dạng thư viện Python; dự án không chạy LiteLLM Proxy. Request văn bản và ảnh dùng model cùng URL đã cấu hình. Nếu `IMAGE_API_KEY` để trống, tác vụ ảnh dùng `LLM_API_KEY`. Tìm kiếm dùng khóa riêng `SEARCH_API_KEY`.

## Chạy cục bộ

`make start` dựng giao diện web rồi chạy Uvicorn tại `127.0.0.1:8000`; `make stop`, `make restart`, `make status` và `make logs` dùng để quản lý hoặc kiểm tra tiến trình đó. Makefile cần `uv`, `npm`, `curl` và `flock`. `make setup` chạy `uv sync`, `npm ci` và dựng giao diện; `make env` chỉ sao chép `.env.example` khi chưa có `.env`.

API phục vụ giao diện tại `/`, tài nguyên web dưới `/static/` và tệp thương hiệu dưới `/brand/`. API cũng phục vụ Swagger UI tại `/docs`, ReDoc tại `/redoc` và schema OpenAPI tại `/openapi.json`. Cấu hình nhà cung cấp và danh sách route nằm trong [tài liệu API](05-api.md).

## Trạng thái quy trình nội dung

Giao diện nối các API theo từng giai đoạn: tiếp nhận, chuẩn hóa, nghiên cứu tùy chọn, lập kế hoạch, soạn bản nháp và tạo ảnh tùy chọn. Lập kế hoạch và soạn bài là các request độc lập; dữ liệu và trạng thái duyệt không được lưu hoặc xác thực phía máy chủ. Chưa có content run, API điều phối bền vững hoặc API đăng bài. API tạo ảnh chỉ nhận mô tả bằng văn bản; API tiếp nhận ảnh gửi ảnh tới model đã cấu hình và cần model đó hỗ trợ xử lý ảnh. Xem [đặc tả quy trình nội dung](06-content-workflow-spec.md).
