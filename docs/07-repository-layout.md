# Cấu trúc kho mã

Mã ứng dụng WiseAI và bộ công cụ UX/UI dành cho agent cùng nằm ở thư mục gốc. FastAPI phục vụ các API và bộ khung giao diện tại `/`; bộ công cụ chứa tài liệu thiết kế, ví dụ và bước kiểm tra, không phải ứng dụng web riêng.

## Tệp ứng dụng và dự án

| Đường dẫn | Chức năng |
| --- | --- |
| `src/wiseai/` | Gói Python: ghép ứng dụng FastAPI, router tính năng, client nhà cung cấp và cấu hình. |
| `tests/` | Test pytest cho API và gói Python. Lời gọi nhà cung cấp được giả lập. |
| `web/` | Giao diện HTML/CSS/JavaScript và CSS token được FastAPI phục vụ tại `/` và `/static/`. Xem [hợp đồng layout giao diện](08-ui-layout-contract.md) trước khi chỉnh trang. |
| `assets/brand/` | Biểu tượng WiseAI và icon trình duyệt được phục vụ dưới `/brand/`. |
| `docs/` | Tài liệu về phạm vi sản phẩm, kiến trúc, API, quy trình, kho mã và quy tắc chỉnh sửa UI. |
| `scripts/api.sh` | Khởi động, dừng, kiểm tra và xem log tiến trình API cục bộ. |
| `scripts/env.sh` | Tạo `.env` từ `.env.example` nếu chưa có, không ghi đè tệp hiện hữu. |
| `pyproject.toml`, `uv.lock` | Metadata dự án Python, thư viện phụ thuộc và phiên bản đã khóa. |
| `Makefile` | Các lệnh ngắn để thiết lập môi trường và quản lý API cục bộ. |

Router, schema và dịch vụ riêng của từng tính năng nằm dưới `src/wiseai/features/`; adapter cho model/tìm kiếm bên ngoài nằm dưới `src/wiseai/providers/`. `features/intake/` xử lý text, file TXT/MD/PNG/JPEG và chuẩn hóa nguồn bằng LLM; không lưu file hay content run. `api.py` ghép ứng dụng, middleware, route kiểm tra trạng thái và các route tĩnh. Các module tương thích ở cấp cao nhất export lại mã đã chuyển vị trí. API phục vụ giao diện tại `/`, tài nguyên web tại `/static/`, tệp thương hiệu tại `/brand/`, cùng Swagger, ReDoc và OpenAPI lần lượt tại `/docs`, `/redoc` và `/openapi.json`. Các route này cùng chạy trên một máy chủ FastAPI cục bộ. Xem [tài liệu API](05-api.md) và [kiến trúc hệ thống](02-system-architecture.md).

## Bộ công cụ UX/UI cho agent

Các thư mục ở cấp gốc chứa `ux-ui-agent-skills@3.1.1`, bản sao chưa chỉnh sửa của bộ tài liệu tham khảo theo giấy phép MIT. Chúng hỗ trợ thiết kế và kiểm tra, nhưng không cần thiết để chạy API WiseAI. Giấy phép của bộ công cụ nằm trong [`UX_UI_AGENT_SKILLS_LICENSE.txt`](../UX_UI_AGENT_SKILLS_LICENSE.txt); giấy phép WiseAI nằm trong `LICENSE` ở thư mục gốc.

| Đường dẫn | Chức năng |
| --- | --- |
| `.agents/skills/` | Skill cho agent về thiết kế, khả năng tiếp cận, rà soát và viết nội dung. |
| `accessibility/` | Danh sách kiểm tra và mẫu WCAG/ARIA. |
| `components/` | Hướng dẫn và mẫu thành phần giao diện. |
| `content/` | Hướng dẫn viết UX và giọng điệu. |
| `design-systems/` | Tài liệu tham khảo hệ thống thiết kế và khả năng tương tác. |
| `examples/` | Màn hình, mẫu và tài nguyên hình ảnh ví dụ. |
| `frameworks/` | Hướng dẫn framework và adapter tạo kiểu. |
| `scripts/` | Công cụ kiểm tra token thiết kế, khả năng tiếp cận, kết xuất và giao diện; đồng thời có `api.sh` và `env.sh`. |
| `taste/` | Hướng dẫn định hướng hình ảnh và chuyển động. |
| `templates/` | Tệp khởi đầu cho thiết kế sản phẩm. |
| `tokens/` | Token thiết kế dạng JSON. |
| `workflows/` | Hướng dẫn rà soát thiết kế, triển khai và quản trị. |
| `AGENTS.md` | Hướng dẫn agent chính của dự án; `CLAUDE.md` là bề mặt bổ sung tương thích. |

Giữ các thư mục này làm tệp mã nguồn và tài liệu tham khảo. Đây không phải cache hay kết quả sinh tự động; một số script và skill có tham chiếu đến chúng. Không thêm quy tắc ignore rộng cho các thư mục này.

## Tệp cục bộ và tệp sinh tự động

`.gitignore` loại trừ tệp môi trường, cache Python và frontend, đầu ra build, dữ liệu lượt chạy WiseAI cục bộ và trạng thái agent cục bộ. Tệp này cũng loại trừ thư mục gốc `.playwright-mcp/` dùng lưu ảnh chụp từ công cụ trình duyệt. Đây là dữ liệu cục bộ, không phải mã ứng dụng.

Không xóa dữ liệu lượt chạy cục bộ, đầu ra build hoặc trạng thái agent trong lúc dọn mã thông thường. Trước tiên cần xác nhận chủ sở hữu và nội dung. Không đưa `.env` hoặc thông tin xác thực nhà cung cấp vào hệ thống quản lý phiên bản.
