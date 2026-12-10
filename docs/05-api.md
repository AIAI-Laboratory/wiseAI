# Tài liệu tham khảo API

## Truy cập cục bộ

Khởi động API bằng `make start`. Mặc định, API lắng nghe tại `127.0.0.1:8000`. Mở <http://127.0.0.1:8000/docs> để dùng Swagger UI, <http://127.0.0.1:8000/redoc> để dùng ReDoc hoặc <http://127.0.0.1:8000/openapi.json> để xem schema OpenAPI.

Trước khi khởi động, chạy `make env` nếu chưa có `.env`, thêm khóa nhà cung cấp vào tệp này, rồi chạy `make setup` nếu cần đồng bộ thư viện. `make env` không ghi đè `.env` hiện hữu.

API dùng để thử nghiệm cục bộ. API chưa có xác thực hoặc giới hạn tần suất. Chỉ chạy trên loopback; lời gọi nhà cung cấp có thể phát sinh phí.

## Các route API

| Phương thức và đường dẫn | Nhãn Swagger | Chức năng |
| --- | --- | --- |
| `GET /health` | `Trạng thái API` | Kiểm tra tiến trình API có phản hồi. |
| `POST /api/v1/qa` | `Hỏi đáp` | Gửi câu hỏi tới model văn bản. |
| `POST /api/v1/search` | `Tìm kiếm web` | Trả về kết quả tìm kiếm web. |
| `POST /api/v1/research` | `Nghiên cứu` | Tìm trên web rồi trả lời tổng hợp kèm nguồn. |
| `POST /api/v1/images` | `Tạo ảnh` | Tạo một ảnh. |

`/health` chỉ kiểm tra tiến trình API, không gọi API nhà cung cấp. Tìm kiếm dùng Tavily; Nghiên cứu kết hợp tìm kiếm Tavily với phần tổng hợp bằng model văn bản.

## Các route giao diện Workbench

FastAPI cũng phục vụ các route cùng nguồn dưới đây. Các route này không có trong schema OpenAPI vì chúng phục vụ giao diện trình duyệt và tệp tĩnh.

| Phương thức và đường dẫn | Chức năng |
| --- | --- |
| `GET /` | Phục vụ giao diện Studio/Workbench cục bộ. Biểu mẫu quy trình chưa kết nối với route backend đã đăng ký. |
| `GET /assets/{path}` | Phục vụ CSS, JavaScript và các tệp khác từ `web/assets/`. |
| `GET /brand/{path}` | Phục vụ tệp thương hiệu từ `assets/brand/`. |

Tìm kiếm, Nghiên cứu và Tạo ảnh được cung cấp dưới dạng các công cụ API riêng. Router quy trình nội dung có trong mã nguồn nhưng ứng dụng đang chạy chưa đăng ký router này. Request từ quy trình Studio hiện trả `404`; các route đó không thuộc hợp đồng API hoặc schema OpenAPI.

## Cấu trúc request và response

Body của request dùng JSON. API từ chối các trường không được khai báo cho thao tác đó. Giá trị chuỗi được cắt khoảng trắng ở đầu/cuối trước khi kiểm tra.

### `GET /health`

Response thành công:

```json
{"status":"ok"}
```

### `POST /api/v1/qa`

Nội dung gửi lên (request):

```json
{"question":"Hãy giải thích sự khác nhau giữa thời tiết và khí hậu."}
```

Sau khi cắt khoảng trắng, `question` phải dài từ 1 đến 20.000 ký tự.

Kết quả trả về (response):

```json
{"answer":"Thời tiết mô tả điều kiện trong thời gian ngắn; khí hậu mô tả các quy luật trong thời gian dài."}
```

Endpoint gửi câu hỏi tới model văn bản đã cấu hình. Endpoint không tìm kiếm web hoặc lưu lịch sử hội thoại.

### `POST /api/v1/search`

Nội dung gửi lên (request):

```json
{"query":"Những tiến bộ gần đây trong tái chế pin","max_results":5}
```

Sau khi cắt khoảng trắng, `query` phải dài từ 1 đến 1.000 ký tự. `max_results` là trường tùy chọn, mặc định bằng `5`, và phải nằm trong khoảng từ `1` đến `10`.

Kết quả trả về (response):

```json
{
  "results": [
    {
      "title": "Nguồn ví dụ",
      "url": "https://example.com/article",
      "content": "Trích đoạn từ kết quả tìm kiếm."
    }
  ]
}
```

Tìm kiếm dùng chế độ basic của Tavily. Kết quả có URL không hợp lệ hoặc URL chứa thông tin xác thực sẽ bị loại. Độ dài tiêu đề và trích đoạn lần lượt bị giới hạn ở 500 và 4.000 ký tự. Endpoint trả trích đoạn, không tải toàn bộ trang.

### `POST /api/v1/research`

Nội dung gửi lên (request):

```json
{"query":"Có gì mới trong các phương pháp tái chế pin gần đây?","max_results":5}
```

Giới hạn của `query` và `max_results` giống với `/api/v1/search`.

Kết quả trả về (response):

```json
{
  "answer": "Các nguồn mô tả một số thay đổi gần đây [1].",
  "sources": [
    {
      "title": "Nguồn ví dụ",
      "url": "https://example.com/article",
      "content": "Trích đoạn từ kết quả tìm kiếm."
    }
  ]
}
```

Nghiên cứu tìm kiếm một lần rồi gửi câu hỏi cùng trích đoạn kết quả tới model văn bản. Model được yêu cầu xem trích đoạn là dữ liệu tham khảo chưa đáng tin cậy và gắn số nguồn cho các nhận định thực tế. API không kiểm tra trích dẫn trong câu trả lời có trỏ tới nguồn hợp lệ hay không. Nếu không có nguồn dùng được, response có `answer` là `No relevant sources were found.` và `sources` là danh sách rỗng; trong trường hợp này API không gọi model văn bản.

### `POST /api/v1/images`

Nội dung gửi lên (request):

```json
{"prompt":"Cáo đỏ trong khu rừng phủ tuyết"}
```

Sau khi cắt khoảng trắng, `prompt` phải dài từ 1 đến 4.000 ký tự.

Các trường response:

```json
{
  "image_url": "https://images.example/generated.png",
  "image_base64": null,
  "revised_prompt": "Cáo đỏ trong khu rừng phủ tuyết, ..."
}
```

Mỗi trường response có thể nhận giá trị null. Nhà cung cấp có thể trả URL, dữ liệu base64 hoặc cả hai. API chuyển tiếp kết quả mà không tải xuống hay lưu ảnh. Response base64 có thể rất lớn.

## Lỗi và mã request

Response có header `X-Request-ID` do máy chủ tạo. Mã này cũng xuất hiện trong log API; dùng nó để tìm dòng log tương ứng với response.

| Mã trạng thái | Ý nghĩa |
| --- | --- |
| `422` | Body request không đạt kiểm tra, gồm trường rỗng/quá dài hoặc trường không được hỗ trợ. |
| `502` | Lời gọi nhà cung cấp thất bại. Response dùng thông báo chung, không trả nội dung lỗi từ nhà cung cấp. |
| `503` | Chưa cấu hình khóa của nhà cung cấp cần thiết. |
| `500` | Lỗi ứng dụng ngoài dự kiến. Response có `{"detail":"Internal server error."}`. |

Log ghi mã request, phương thức HTTP, mẫu route, trạng thái và thời lượng. Log lỗi nhà cung cấp có thêm tên thao tác và loại exception. Log không chứa prompt, body request hoặc thông báo lỗi từ nhà cung cấp.

## Cấu hình nhà cung cấp

Đặt các biến sau trong `.env`. Giá trị mặc định dưới đây khớp với `.env.example`.

| Biến | Mặc định | Dùng cho |
| --- | --- | --- |
| `LLM_URL_BASE` | `https://api.xah.io/v1` | Endpoint model văn bản. |
| `LLM_API_KEY` | Để trống | Bắt buộc cho Hỏi đáp và tổng hợp nghiên cứu; khóa dự phòng cho tạo ảnh. |
| `LLM_MODEL` | `openai/deepseek-v4.1-flash` | Model văn bản được định tuyến qua LiteLLM. |
| `LLM_TIMEOUT_SECONDS` | `45` | Thời gian chờ request văn bản. |
| `IMAGE_URL_BASE` | Giá trị của `LLM_URL_BASE` | Endpoint model ảnh. |
| `IMAGE_API_KEY` | Dùng `LLM_API_KEY` nếu để trống | Khóa riêng tùy chọn cho tạo ảnh. |
| `IMAGE_MODEL` | `openai/daongocson12022004/gpt-image-2` | Model ảnh được định tuyến qua LiteLLM. |
| `IMAGE_SIZE` | `1024x1024` | Kích thước ảnh yêu cầu. |
| `IMAGE_TIMEOUT_SECONDS` | `120` | Thời gian chờ request tạo ảnh. |
| `SEARCH_API_KEY` | Để trống | Bắt buộc cho Tìm kiếm và Nghiên cứu. |
| `SEARCH_TIMEOUT_SECONDS` | `20` | Thời gian chờ request Tavily. |

Tiền tố `openai/` là cú pháp định tuyến của LiteLLM; LiteLLM phân giải tên model trước khi gửi tới endpoint đã cấu hình. Có thể cấu hình khóa văn bản và tạo ảnh riêng. Tìm kiếm cần khóa Tavily; khóa XAH không thay thế được khóa này. `LLM_URL_BASE` và `IMAGE_URL_BASE` phải là URL HTTPS tuyệt đối; chỉ cho phép HTTP với `localhost`, `127.0.0.1` hoặc `::1`. Mọi thời gian chờ cấu hình phải lớn hơn 0.

Test giả lập không xác nhận được khả năng tương thích hoặc chi phí của nhà cung cấp. Không ghi khóa thật vào `.env.example` hoặc commit `.env`.
