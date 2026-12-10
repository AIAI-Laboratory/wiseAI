# Luồng API và hợp đồng dữ liệu

Hợp đồng API được ghi trong [tài liệu tham khảo API](05-api.md). Trang này mô tả luồng của các thao tác API hiện được cung cấp.

## Các luồng request hiện tại

- **Hỏi đáp:** API gửi câu hỏi tới model văn bản đã cấu hình rồi trả lời. API không tìm kiếm web hoặc lưu hội thoại.
- **Tìm kiếm:** API gửi truy vấn tới Tavily và trả về các kết quả đã lọc. API không yêu cầu model văn bản tóm tắt kết quả.
- **Nghiên cứu:** API tìm kiếm web một lần, sau đó gửi câu hỏi và trích đoạn tìm kiếm tới model văn bản. API trả lời cùng các nguồn tương ứng. Nếu không có nguồn dùng được, API trả `No relevant sources were found.` và danh sách nguồn rỗng.
- **Tạo ảnh:** API gửi một prompt tới model ảnh đã cấu hình rồi trả URL ảnh và/hoặc dữ liệu base64. API không tải xuống hoặc lưu ảnh.

Các thao tác này dùng mô hình request/response. Hiện chưa có endpoint quy trình nội dung nào được đăng ký.

## Quy trình nội dung chưa được tích hợp

Phần triển khai quy trình nội dung hiện tách rời API đang chạy. Hàm tạo router có khai báo các route prototype, nhưng `create_app()` không thêm router đó. Chỉ các thao tác Hỏi đáp, Tìm kiếm, Nghiên cứu và Tạo ảnh được cung cấp qua API.

Giao diện Studio hiện gửi request tới `POST /api/v1/content-studio`, nhưng ứng dụng đang chạy trả `404` cho đường dẫn này. Các request tải tài nguyên của lượt chạy nội dung cũng gặp tình trạng tương tự. Không xem quy trình Studio là hợp đồng API đang khả dụng.
