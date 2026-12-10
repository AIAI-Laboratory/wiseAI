# Kiến trúc hệ thống

## Khi chạy

```mermaid
flowchart LR
    Browser[Trình duyệt cục bộ] -->|GET / và tệp tĩnh| API[Ứng dụng FastAPI]
    Browser -->|Gọi API cùng nguồn| API
    API --> Workbench[Giao diện Studio/Workbench]
    API --> LLM[LLMClient]
    API --> Search[WebSearchClient]
    API --> Research[ResearchService]
    API --> Images[ImageGenerator]
    LLM --> LiteLLM[LiteLLM Python SDK]
    Images --> LiteLLM
    LiteLLM --> XAH[Endpoint tương thích XAH]
    Search --> Tavily[API Tavily]
    Research --> Search
    Research --> LLM
```

`create_app()` tạo client nhà cung cấp từ `Settings`, truyền chúng vào các router tính năng đã đăng ký và đăng ký route kiểm tra trạng thái. Hàm này cũng cài middleware và phục vụ Workbench cùng các tệp tĩnh. Hàm không khởi tạo kho lượt chạy nội dung hoặc đăng ký router của quy trình đó. Module lượt chạy nội dung có mã lưu dữ liệu trên hệ thống tệp, nhưng ứng dụng này không cung cấp quyền truy cập vào quy trình đó.

## Các module

- `src/wiseai/api.py` ghép ứng dụng FastAPI, middleware, route kiểm tra trạng thái, các router tính năng và điểm mount tệp tĩnh.
- `src/wiseai/settings.py` đọc URL nhà cung cấp, model, khóa API, kích thước ảnh và thời gian chờ từ biến môi trường.
- `src/wiseai/providers/llm.py` gọi `litellm.acompletion` để nhận phản hồi văn bản không streaming; `providers/search.py` gọi Tavily và lọc URL nguồn sai định dạng hoặc không dùng HTTP(S); `providers/images.py` gọi `litellm.aimage_generation`.
- `src/wiseai/features/qa/`, `search/`, `research/` và `images/` chứa schema riêng cho từng tính năng và hàm tạo APIRouter được truyền dependency. `features/research/service.py` kết hợp kết quả tìm kiếm với phần tổng hợp bằng model văn bản.
- `src/wiseai/features/content_runs/` chứa router lượt chạy nội dung chưa được mount, schema, kho dữ liệu trên hệ thống tệp và prompt/parser cho phần lập kế hoạch, viết nội dung. Các route này không thuộc API đang chạy hoặc OpenAPI được sinh ra.
- Các module tương thích cũ ở cấp cao nhất như `llm.py`, `search.py`, `images.py`, `research.py`, `content_runs.py` và `content_workflow.py` export lại mã ở vị trí mới để giữ các import cũ hoạt động.
- `web/index.html` và `web/assets/` chứa HTML, CSS và JavaScript thuần cho Studio/Workbench cục bộ. Giao diện dùng API cùng nguồn, không chạy máy chủ frontend riêng. Biểu mẫu quy trình nội dung gọi các route chưa được đăng ký.

LiteLLM được dùng dưới dạng thư viện Python; dự án không chạy LiteLLM Proxy. Request văn bản và ảnh dùng model cùng URL đã cấu hình. Nếu `IMAGE_API_KEY` để trống, tác vụ ảnh dùng `LLM_API_KEY`. Tìm kiếm dùng khóa riêng `SEARCH_API_KEY`.

## Chạy cục bộ

`make start` chạy Uvicorn tại `127.0.0.1:8000`; `make stop`, `make restart`, `make status` và `make logs` dùng để quản lý hoặc kiểm tra tiến trình đó. Makefile cần `uv`, `curl` và `flock`. `make setup` chạy `uv sync`; `make env` chỉ sao chép `.env.example` khi chưa có `.env`.

API phục vụ Studio/Workbench tại `/`, các tệp giao diện dưới `/assets/` và tệp thương hiệu dưới `/brand/`. API cũng phục vụ Swagger UI tại `/docs`, ReDoc tại `/redoc` và schema OpenAPI tại `/openapi.json`. Cấu hình nhà cung cấp và danh sách route nằm trong [tài liệu API](05-api.md).

## Trạng thái quy trình nội dung

Kho mã có prototype cho các bước tiếp nhận, nghiên cứu, lập kế hoạch sáng tạo và tạo nội dung/ảnh, cùng giao diện Studio. Ứng dụng chưa đăng ký router của quy trình nên các route đó không dùng được khi chạy. Mã hiện tại không đọc tài liệu trong folder tải lên hoặc gửi ảnh tham chiếu tới model phân tích ảnh. API tạo ảnh độc lập chỉ tạo ảnh từ prompt văn bản. Xem [đặc tả quy trình nội dung](06-content-workflow-spec.md) để biết chi tiết và yêu cầu dự kiến.
