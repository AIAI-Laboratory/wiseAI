# Mục tiêu và phạm vi

## Các chức năng API hiện có

Ứng dụng hiện đăng ký các thao tác gọi nhà cung cấp sau:

- Hỏi đáp bằng văn bản qua model đã cấu hình.
- Tìm kiếm web qua Tavily.
- Tổng hợp nghiên cứu bằng cách gửi trích đoạn tìm kiếm tới model văn bản.
- Tạo ảnh qua model đã cấu hình.

Router quy trình nội dung có trong kho mã, nhưng `create_app()` chưa đăng ký router. API đang chạy chưa hỗ trợ request của quy trình nội dung. Trang `/` hiện là HTML trống; giao diện được tạm hoãn để tập trung vào backend. Xem [tài liệu API](05-api.md) để biết giới hạn request, cấu trúc response và lỗi của các route đã đăng ký.

## Định hướng sản phẩm

Quy trình dự kiến bắt đầu từ brief và bộ tài nguyên do người dùng chuẩn bị, sau đó lần lượt duyệt tài nguyên, nghiên cứu, lập kế hoạch sáng tạo và tạo nội dung theo yêu cầu, với các điểm xác nhận của người dùng. Đây không phải dịch vụ biến một liên kết thành chiến dịch hoàn chỉnh. Việc nhận folder và trích xuất tài liệu hoặc ảnh của người dùng vẫn đang được nghiên cứu, chưa phải chức năng hiện có. Trích đoạn tìm kiếm không phải dữ kiện đã xác minh. Prototype quy trình nội dung chưa có bước duyệt gắn với danh tính, chức năng thử lại/tiếp tục hoặc đăng bài.

## Chưa nằm trong phần đã triển khai

- Quy trình nội dung hoạt động xuyên suốt. API của quy trình chưa được đăng ký.
- Duyệt có xác thực, quyền sở hữu lượt chạy, thử lại/tiếp tục và lịch sử dựa trên cơ sở dữ liệu.
- Xác thực, phân quyền hoặc giới hạn tần suất.
- Cấu hình triển khai công khai.

Các lệnh Make gắn API với `127.0.0.1`. Không đưa API thử nghiệm này ra mạng công khai khi chưa xác định và triển khai các biện pháp kiểm soát truy cập cần thiết.
