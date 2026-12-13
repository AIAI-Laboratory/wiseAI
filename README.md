# WiseAI

[![GitHub stars](https://img.shields.io/github/stars/AIAI-Laboratory/wiseAI?style=flat)](https://github.com/AIAI-Laboratory/wiseAI/stargazers)
[![GitHub forks](https://img.shields.io/github/forks/AIAI-Laboratory/wiseAI?style=flat)](https://github.com/AIAI-Laboratory/wiseAI/forks)
[![GitHub issues](https://img.shields.io/github/issues/AIAI-Laboratory/wiseAI?style=flat)](https://github.com/AIAI-Laboratory/wiseAI/issues)
[![License: PolyForm Strict 1.0.0](https://img.shields.io/badge/license-PolyForm%20Strict%201.0.0-lightgrey)](LICENSE)

WiseAI cung cấp thư viện Python, API FastAPI chạy cục bộ và giao diện để gọi các API hỏi đáp, tìm kiếm web, nghiên cứu, tạo ảnh, tiếp nhận nguồn và chuẩn hóa đầu vào. Quy trình tạo bài đăng đầy đủ chưa có API điều phối hoặc lưu lượt xử lý. Xem [docs/05-api.md](docs/05-api.md) để biết các API đang hoạt động và [docs/06-content-workflow-spec.md](docs/06-content-workflow-spec.md) để xem đặc tả đề xuất.

## Yêu cầu

- Python 3.12 trở lên
- [uv](https://docs.astral.sh/uv/)
- `make`
- `curl`
- `flock` (util-linux on Linux)

## Cài đặt môi trường Python

Cài đặt uv theo [hướng dẫn chính thức](https://docs.astral.sh/uv/getting-started/installation/), sau đó chạy:

```sh
make setup
```

Thêm thư viện khi chạy bằng `uv add <package>` và thư viện phát triển bằng `uv add --dev <package>`. Lưu cả `pyproject.toml` và `uv.lock` để các môi trường dùng cùng phiên bản phụ thuộc.

## Giấy phép

WiseAI sử dụng [giấy phép PolyForm Strict 1.0.0](LICENSE). Đây là giấy phép cho phép xem mã nguồn nhưng không phải giấy phép mã nguồn mở được OSI công nhận. Giấy phép cho phép một số mục đích phi thương mại, gồm sử dụng cá nhân và các tổ chức phi thương mại được quy định, nhưng không cấp quyền phân phối, sửa đổi hoặc tạo tác phẩm phái sinh. Bản dịch này chỉ nhằm hỗ trợ người đọc; văn bản giấy phép gốc mới có giá trị pháp lý. Bản quyền (c) 2026 Ha Trong Nguyen.

## Tài nguyên thương hiệu

Thư mục [`assets/brand/`](assets/brand/) chứa các tệp thương hiệu WiseAI có thể dùng lại:

- `wiseai-mark.svg`: biểu tượng chữ N độc lập.
- `favicon.svg` và `favicon.ico`: biểu tượng trình duyệt.

## Đóng góp

Xem [CONTRIBUTING.md](CONTRIBUTING.md) để biết cách cài đặt, chạy kiểm tra và đề xuất thay đổi. Báo lỗi hoặc gửi yêu cầu tính năng qua [GitHub Issues](https://github.com/AIAI-Laboratory/wiseAI/issues).

## Tài liệu dự án

- [`AGENTS.md`](AGENTS.md): hướng dẫn dành cho tác nhân AI khi làm việc với mã nguồn.
- [`RULE.md`](RULE.md): quy tắc của dự án.
- [`docs/00-overview.md`](docs/00-overview.md): tổng quan sản phẩm và liên kết đến tài liệu thiết kế.
- [`docs/07-repository-layout.md`](docs/07-repository-layout.md): cấu trúc mã nguồn, tài liệu, bộ công cụ UX/UI và dữ liệu cục bộ.
- [`docs/08-ui-layout-contract.md`](docs/08-ui-layout-contract.md): layout dùng chung và vùng được phép chỉnh sửa giao diện.

## SDK cho mô hình ngôn ngữ, tìm kiếm và tạo ảnh

Dự án cung cấp ứng dụng FastAPI chạy cục bộ với tài liệu Swagger tương tác và các client Python bất đồng bộ. Hỏi đáp văn bản và tổng hợp nghiên cứu gọi trực tiếp LiteLLM Python SDK, không dùng LiteLLM Proxy. Tìm kiếm web dùng Tavily; tạo ảnh có cấu hình model và endpoint riêng. Xem [tài liệu API](docs/05-api.md) để biết cấu trúc request/response, kiểm tra dữ liệu, lỗi, ghi log và cấu hình nhà cung cấp.

### Cấu hình nhà cung cấp

Chạy `make env` để tạo `.env` từ `.env.example` nếu tệp này chưa có; lệnh không ghi đè `.env` hiện hữu. Sau đó cấu hình `LLM_API_KEY` và `SEARCH_API_KEY`. Mặc định, tác vụ văn bản và tạo ảnh dùng endpoint tương thích OpenAI của XAH tại `https://api.xah.io/v1`, với các model `deepseek-v4.1-flash` và `daongocson12022004/gpt-image-2`. Tiền tố `openai/` trong `LLM_MODEL` và `IMAGE_MODEL` là cú pháp định tuyến của LiteLLM; LiteLLM chuyển tên này thành mã model gửi tới XAH. Cả hai tác vụ dùng `LLM_API_KEY`; chỉ đặt `IMAGE_API_KEY` nếu cần khóa riêng cho tạo ảnh. `SEARCH_API_KEY` là khóa Tavily.

`Settings.from_env()` đọc biến môi trường của tiến trình. Để dùng tệp `.env` cục bộ, chạy lệnh theo dạng `uv run --env-file .env ...`. Không đưa `.env` hoặc thông tin xác thực thật vào Git hay `.env.example`.

### Chạy API và mở Swagger

```sh
make env
# Thêm khóa nhà cung cấp vào .env rồi khởi động máy chủ cục bộ.
make start
```

Mở <http://127.0.0.1:8000/> để dùng giao diện hoặc <http://127.0.0.1:8000/docs> để gửi request qua Swagger UI. Giao diện gọi trực tiếp các API tính năng; thao tác lập kế hoạch, tạo bài đăng hoàn chỉnh và quản lý lượt xử lý chưa có API. Dùng `make status` để kiểm tra máy chủ, `make logs` để xem log, `make restart` để khởi động lại và `make stop` để dừng. Nhấn `Ctrl+C` để thoát trình xem log mà không dừng API. Log được lưu trong thư mục `.wiseai/` đã loại khỏi Git. API cũng phục vụ `/openapi.json` và `/redoc`. Log request có route, trạng thái, thời lượng và mã request; lỗi nhà cung cấp có tên thao tác và loại lỗi. Prompt, nội dung request và thông báo lỗi từ nhà cung cấp không được ghi log. Dùng `X-Request-ID` trong response để tìm dòng log tương ứng.

| Endpoint | Chức năng |
| --- | --- |
| `GET /health` | Kiểm tra tiến trình API |
| `POST /api/v1/qa` | Hỏi đáp bằng mô hình văn bản |
| `POST /api/v1/search` | Tìm kiếm web |
| `POST /api/v1/research` | Tìm kiếm và tổng hợp theo nguồn; trích dẫn chưa được xác minh |
| `POST /api/v1/images` | Tạo ảnh |

API thử nghiệm này không có xác thực hoặc giới hạn tần suất và không bật truy cập khác nguồn. Giữ API tại `127.0.0.1`, không đưa ra mạng công khai. Các lần gọi nhà cung cấp có thể phát sinh phí.

### Dùng các Python client

```python
import asyncio

from wiseai import ImageGenerator, LLMClient, ResearchService, Settings, WebSearchClient


async def main() -> None:
    settings = Settings.from_env()
    llm = LLMClient(settings)

    answer = await llm.ask("Hãy giải thích sự khác nhau giữa thời tiết và khí hậu.")
    print(answer)

    research = ResearchService(WebSearchClient(settings), llm)
    report = await research.research("Những tiến bộ gần đây trong tái chế pin")
    print(report.answer)
    for source in report.sources:
        print(source.title, source.url)

    image = await ImageGenerator(settings).generate("Cáo đỏ trong khu rừng phủ tuyết")
    print(image.url or "Ảnh được trả về dưới dạng dữ liệu base64")


asyncio.run(main())
```

Khi tổng hợp câu trả lời, trích đoạn tìm kiếm được xem là dữ liệu tham khảo chưa đáng tin cậy. Image client trả URL hoặc dữ liệu base64 từ nhà cung cấp, không tải xuống hay lưu tệp ảnh. Các phương thức này gửi prompt hoặc truy vấn tới nhà cung cấp đã cấu hình và có thể phát sinh phí.

### Kiểm tra

```sh
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run pyright .
uv build
```

Pyright và Ruff quét toàn bộ kho mã, bao gồm các script trong bộ công cụ UX/UI tham khảo. Các bài kiểm thử giả lập lời gọi nhà cung cấp; chúng không xác minh thông tin xác thực, tình trạng model, khả năng tương thích của nhà cung cấp hoặc chi phí thực tế.
