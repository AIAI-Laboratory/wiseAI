# Mục tiêu và phạm vi

## Các chức năng API hiện có

Ứng dụng hiện đăng ký các thao tác gọi nhà cung cấp sau:

- Hỏi đáp bằng văn bản qua model đã cấu hình.
- Tìm kiếm web qua Tavily.
- Tổng hợp nghiên cứu bằng cách gửi trích đoạn tìm kiếm tới model văn bản.
- Tạo ảnh qua model đã cấu hình.
- Trích xuất nội dung text và file TXT/MD/PNG/JPEG đã tải lên bằng model văn bản hoặc model vision đã cấu hình.
- Chuẩn hóa các nguồn đã trích xuất thành input có cấu trúc, kèm tham chiếu nguồn và thông tin thiếu/mâu thuẫn.
- Lập kế hoạch sáng tạo cho một nền tảng và soạn bản nháp có cấu trúc từ brief cùng dữ liệu người dùng đã duyệt.

Giao diện `/` nối các API tiếp nhận, chuẩn hóa, nghiên cứu tùy chọn, lập kế hoạch, soạn bản nháp và tạo ảnh tùy chọn. API lập kế hoạch và soạn bài chạy theo từng request, không lưu lượt xử lý; trạng thái duyệt chỉ nằm trong trình duyệt. Chưa có điều phối bền vững, xác thực duyệt hoặc API đăng bài. Xem [tài liệu API](05-api.md) để biết hợp đồng và giới hạn từng route.

## Định hướng sản phẩm

Quy trình bắt đầu từ brief và tài liệu người dùng chuẩn bị, sau đó cho phép duyệt thông tin đã chuẩn hóa, kết quả nghiên cứu, kế hoạch và bản nháp trước khi tạo ảnh tùy chọn. Đây không phải dịch vụ biến một liên kết thành chiến dịch hoàn chỉnh. API nhận các file người dùng chọn nhưng không duyệt folder trên thiết bị, lưu content run hoặc điều phối bền vững. Trích đoạn tìm kiếm và nội dung LLM trích xuất không phải dữ kiện đã xác minh. Trạng thái duyệt không gắn với danh tính; chưa có thử lại/tiếp tục hoặc đăng bài.

## Chưa nằm trong phần đã triển khai

- Điều phối và lưu lượt xử lý trên máy chủ.
- Duyệt có xác thực, quyền sở hữu lượt chạy, thử lại/tiếp tục và lịch sử dựa trên cơ sở dữ liệu.
- Xác thực, phân quyền hoặc giới hạn tần suất.
- Cấu hình triển khai công khai.

Các lệnh Make gắn API với `127.0.0.1`. Không đưa API thử nghiệm này ra mạng công khai khi chưa xác định và triển khai các biện pháp kiểm soát truy cập cần thiết.
