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

### D-006: Lưu dữ liệu lượt chạy nội dung cục bộ

Prototype quy trình nội dung chưa được mount lưu brief, nguồn, manifest, tệp tải lên đã kiểm tra, kế hoạch sáng tạo, nội dung được tạo và thông tin/tệp ảnh dưới `.wiseai/runs/<run-id>/phase-{1,2,3}/`. Dữ liệu prototype hết hạn sau 30 ngày. API đang chạy hiện không tạo các bản ghi này.

### D-007: Ghi log request đã lược bỏ dữ liệu nhạy cảm

Log HTTP có mã request, phương thức, mẫu route, trạng thái và thời lượng. Log lỗi nhà cung cấp có tên thao tác và loại exception. Prompt, nội dung request và thông báo lỗi từ nhà cung cấp không được ghi log.

### D-008: Giao diện Studio/Workbench thử API cục bộ

FastAPI phục vụ giao diện Studio/Workbench viết bằng HTML/CSS/JavaScript thuần tại `/`. Giao diện có biểu mẫu tạo nội dung, nhưng API quy trình chưa được đăng ký. Giao diện không có xác thực và phải chạy cùng API trên loopback. Xác nhận gọi nhà cung cấp trong giao diện không phải dự toán hay giới hạn chi phí.

## Câu hỏi còn mở

1. Cần danh sách cho phép nền tảng và ngôn ngữ nào thay cho các chuỗi do caller tự gửi?
2. Người dùng có thể sửa kế hoạch sáng tạo trước khi duyệt không?
3. Nguồn nào đủ độ tin cậy để hỗ trợ claim và cần xác minh dữ kiện bằng cách nào?
4. Cần giới hạn chi phí mỗi lượt chạy và danh sách cho phép provider/model ra sao?
5. Lượt chạy lỗi có cần hỗ trợ thử lại từng bước hoặc tiếp tục sau khi khởi động lại không?
6. Cần xác thực, kiểm tra quyền sở hữu và giới hạn tần suất nào trước khi triển khai dùng chung?
7. Folder được phép chứa định dạng tài liệu và ảnh nào; giới hạn từng tệp, toàn folder và thời gian xử lý là bao nhiêu?
8. Ảnh sản phẩm tải lên chỉ dùng để phân tích hay phiên bản sau cần chỉnh sửa/ghép ảnh?
9. Có được gửi brief, tài liệu và ảnh tới nhà cung cấp AI bên ngoài không; cần quy định lưu giữ và xóa dữ liệu thế nào?

API hiện tại là dịch vụ thử nghiệm cục bộ, không phải dịch vụ công khai. Giữ API trên loopback cho đến khi biện pháp kiểm soát truy cập được triển khai và rà soát.
