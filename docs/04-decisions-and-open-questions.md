# Quyết định và câu hỏi còn mở

## Các quyết định hiện tại

### D-001: Gói Python và ứng dụng FastAPI

SDK và HTTP API nằm trong gói `src/wiseai/`. API cục bộ dùng FastAPI và Uvicorn.

### D-002: Dùng LiteLLM dưới dạng thư viện

Các request văn bản và tạo ảnh gọi trực tiếp LiteLLM Python SDK. WiseAI không chạy LiteLLM Proxy.

### D-003: Mặc định dùng endpoint tương thích XAH

URL mặc định cho văn bản và ảnh là `https://api.xah.io/v1`. Mã model mặc định được khai báo trong `Settings` và có thể ghi đè bằng biến môi trường. Khả năng tương thích, tình trạng hoạt động và chi phí phụ thuộc vào tài khoản cùng model đã cấu hình.

### D-004: Tách thông tin xác thực tìm kiếm

Tavily xử lý tìm kiếm web và dùng `SEARCH_API_KEY`. Request văn bản dùng `LLM_API_KEY`. Request tạo ảnh dùng `IMAGE_API_KEY` nếu có; nếu không thì dùng `LLM_API_KEY`.

### D-005: API thử nghiệm cục bộ

Lệnh Make gắn Uvicorn với `127.0.0.1`. API chưa có xác thực hoặc giới hạn tần suất, không được đưa nguyên trạng ra mạng công khai.

### D-007: Ghi log request đã lược bỏ dữ liệu nhạy cảm

Log HTTP có mã request, phương thức, mẫu route, trạng thái và thời lượng. Log lỗi nhà cung cấp có tên thao tác và loại exception. Prompt, nội dung request và thông báo lỗi từ nhà cung cấp không được ghi log.

### D-008: Giao diện gọi API tính năng

FastAPI phục vụ giao diện tại `/` và tài nguyên giao diện dưới `/static/`. Thanh bên có thể thu gọn; giao diện gọi trực tiếp các API tính năng. API không có xác thực và chỉ nên chạy trên loopback. Lời gọi nhà cung cấp có thể phát sinh phí.

### D-009: Lập kế hoạch và soạn bài theo từng request

`POST /api/v1/content/plan` và `POST /api/v1/content/draft` gọi model văn bản theo yêu cầu riêng, trả dữ liệu có cấu trúc và không lưu kết quả. Giao diện yêu cầu người dùng duyệt kế hoạch trước khi gọi soạn bài, nhưng trạng thái duyệt nằm trong trình duyệt; API không xác thực thao tác duyệt. Các route hỗ trợ một nền tảng trong mỗi request.

## Câu hỏi còn mở

1. Bốn nền tảng hiện hỗ trợ là Instagram, Facebook, TikTok và LinkedIn. Có cần thêm nền tảng nào không; có cần giới hạn giá trị ngôn ngữ ngoài chuỗi tự do hiện tại không?
2. Người dùng có cần sửa trực tiếp kế hoạch sáng tạo trước khi duyệt không?
3. Nguồn nào đủ độ tin cậy để hỗ trợ claim và cần xác minh dữ kiện bằng cách nào?
4. Cần giới hạn chi phí mỗi lượt chạy và danh sách cho phép provider/model ra sao?
5. Lượt chạy lỗi có cần hỗ trợ thử lại từng bước hoặc tiếp tục sau khi khởi động lại không?
6. Cần xác thực, kiểm tra quyền sở hữu và giới hạn tần suất nào trước khi triển khai dùng chung?
7. Folder được phép chứa định dạng tài liệu và ảnh nào; giới hạn từng tệp, toàn folder và thời gian xử lý là bao nhiêu?
8. Ảnh sản phẩm tải lên chỉ dùng để phân tích hay phiên bản sau cần chỉnh sửa/ghép ảnh?
9. Có được gửi brief, tài liệu và ảnh tới nhà cung cấp AI bên ngoài không; cần quy định lưu giữ và xóa dữ liệu thế nào?

API hiện tại là dịch vụ thử nghiệm cục bộ, không phải dịch vụ công khai. Giữ API trên loopback cho đến khi biện pháp kiểm soát truy cập được triển khai và rà soát.
