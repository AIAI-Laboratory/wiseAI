# Tài liệu tham khảo API

## Truy cập cục bộ

Khởi động API bằng `make start`. Mặc định, API lắng nghe tại `127.0.0.1:8000`. Mở <http://127.0.0.1:8000/docs> để dùng Swagger UI, <http://127.0.0.1:8000/redoc> để dùng ReDoc hoặc <http://127.0.0.1:8000/openapi.json> để xem schema OpenAPI.

Trang chủ `/` hiển thị bộ khung giao diện WiseAI. Giao diện và CSS token được phục vụ cùng máy chủ dưới `/static/`; thanh bên có thể thu gọn trên màn hình lớn hoặc mở/đóng trên điện thoại. Các thao tác giao diện chưa gọi API tính năng.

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
| `POST /api/v1/intake/text` | `Tiếp nhận đầu vào` | Dùng model văn bản trích xuất thông tin từ text thô. |
| `POST /api/v1/intake/files` | `Tiếp nhận đầu vào` | Trích xuất text/Markdown và phân tích ảnh từ file tải lên. |
| `POST /api/v1/intake/normalize` | `Tiếp nhận đầu vào` | Chuẩn hóa các nguồn đã trích xuất thành input có cấu trúc. |

`/health` chỉ kiểm tra tiến trình API, không gọi API nhà cung cấp. Tìm kiếm dùng Tavily; Nghiên cứu kết hợp tìm kiếm Tavily với phần tổng hợp bằng model văn bản.

## Trang gốc và tài nguyên tĩnh

FastAPI cũng phục vụ trang gốc và tệp thương hiệu. Các route này không có trong schema OpenAPI.

| Phương thức và đường dẫn | Chức năng |
| --- | --- |
| `GET /` | Trả bộ khung giao diện WiseAI. |
| `GET /brand/{path}` | Phục vụ tệp thương hiệu từ `assets/brand/`. |

Các route tiếp nhận đầu vào là những bước độc lập, không tạo hoặc lưu một content run. Pipeline tương lai có thể gọi chúng theo thứ tự và truyền các nguồn đã trích xuất sang bước chuẩn hóa. Quy trình nội dung đầy đủ chưa được triển khai. Trang `/` không gửi request tới API.

## Cấu trúc request và response

Body của request dùng JSON, ngoại trừ `/api/v1/intake/files` dùng `multipart/form-data`. API JSON từ chối các trường không được khai báo cho thao tác đó. Giá trị chuỗi được cắt khoảng trắng ở đầu/cuối trước khi kiểm tra.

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

### `POST /api/v1/intake/text`

Request:

```json
{
  "source_name": "product-notes",
  "text": "Ghi chú sản phẩm, nội dung copy và bản nháp chưa định dạng..."
}
```

`source_name` tùy chọn, mặc định là `pasted-text`, tối đa 200 ký tự. `text` bắt buộc, tối đa 50.000 ký tự. Model trích xuất nội dung có trong nguồn, không xác nhận tính đúng của claim.

Response:

```json
{
  "source_id": "ID do máy chủ tạo",
  "source_name": "product-notes",
  "source_type": "text",
  "content": "Thông tin và nội dung trích xuất...",
  "status": "completed",
  "error": null
}
```

### `POST /api/v1/intake/files`

Gửi nhiều trường `files` trong `multipart/form-data`. Phiên bản hiện tại nhận `.txt`, `.md`, `.png`, `.jpg` và `.jpeg`; tối đa 10 file, 10 MiB mỗi file và 25 MiB tổng dung lượng file. Tệp text phải là UTF-8 và không vượt 50.000 ký tự. Ảnh được kiểm tra theo định dạng thực và giới hạn 25 megapixel trước khi gửi cho model. Sau bước kiểm tra, các file được xử lý đồng thời, tối đa 10 lời gọi LLM cùng lúc trong một tiến trình API. Kết quả giữ nguyên thứ tự upload; lỗi của một file không làm hỏng kết quả file khác.

Ví dụ gửi nhiều file:

```sh
curl http://127.0.0.1:8000/api/v1/intake/files \
  -F 'files=@product-notes.txt' \
  -F 'files=@product-photo.jpg'
```

Response chứa một mục cho mỗi file. `status` là `completed`, `rejected` hoặc `failed`. Nội dung file text và ảnh được gửi tới dịch vụ LLM đã cấu hình; phân tích ảnh cần model/endpoint hỗ trợ vision. File không được lưu trên máy chủ. Mỗi ảnh hiện có một request LLM riêng để giữ trạng thái và lỗi riêng; API chưa gửi cả nhóm ảnh trong cùng một request để so sánh chúng với nhau.

### `POST /api/v1/intake/normalize`

Nhận danh sách `sources` từ bước tiếp nhận text/file. Mỗi nguồn gồm `source_id`, `source_name` và `content`; response file đã hoàn tất có thể chuyển tiếp trực tiếp trong danh sách này. Tối đa 20 nguồn, mỗi nội dung tối đa 50.000 ký tự, tổng nội dung không quá 200.000 ký tự. Nguồn có trạng thái `failed` hoặc `rejected` không được chuẩn hóa; `source_id` phải duy nhất.

Ví dụ request:

```json
{
  "sources": [
    {
      "source_id": "ID nhận từ API tiếp nhận",
      "source_name": "product-notes.txt",
      "source_type": "text",
      "content": "Nội dung trích xuất đã được người dùng xem lại.",
      "status": "completed",
      "error": null
    }
  ]
}
```

Response gom thông tin thành tên/mô tả sản phẩm, đối tượng, ngôn ngữ, key points, bản nháp, claim cần kiểm tra, claim cần tránh, CTA, thông tin thiếu và mâu thuẫn. Các key points, bản nháp và claim cần kiểm tra mang theo `source_ids`. Hệ thống kiểm tra các ID đó có thuộc request hay không. Model không thay thế bước người dùng xác nhận.

Các API này không tạo content run, không lưu lịch sử và không tự gọi tìm kiếm web. Request xử lý bằng LLM có thể phát sinh phí; nội dung gửi tới nhà cung cấp đã cấu hình.

## Lỗi và mã request

Response có header `X-Request-ID` do máy chủ tạo. Mã này cũng xuất hiện trong log API; dùng nó để tìm dòng log tương ứng với response.

| Mã trạng thái | Ý nghĩa |
| --- | --- |
| `422` | Body request không đạt kiểm tra, gồm trường rỗng/quá dài hoặc trường không được hỗ trợ. |
| `400` | Multipart không hợp lệ hoặc vượt giới hạn số file. |
| `413` | Upload vượt giới hạn dung lượng file hoặc tổng dung lượng. |
| `502` | Lời gọi nhà cung cấp thất bại. Response dùng thông báo chung, không trả nội dung lỗi từ nhà cung cấp. |
| `503` | Chưa cấu hình khóa của nhà cung cấp cần thiết. |
| `500` | Lỗi ứng dụng ngoài dự kiến. Response có `{"detail":"Internal server error."}`. |

Nếu model trả cấu trúc chuẩn hóa không hợp lệ hoặc tham chiếu source ID không có trong request, API trả `502`, không trả kết quả sai cấu trúc. Log ghi mã request, phương thức HTTP, mẫu route, trạng thái và thời lượng. Log lỗi nhà cung cấp có thêm tên thao tác và loại exception. Log không chứa prompt, body request hoặc thông báo lỗi từ nhà cung cấp.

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
