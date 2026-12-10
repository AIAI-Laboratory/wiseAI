# Luồng API và hợp đồng dữ liệu

Hợp đồng API được ghi trong [tài liệu tham khảo API](05-api.md). Trang này mô tả luồng của các thao tác API hiện được cung cấp.

## Các luồng request hiện tại

- **Hỏi đáp:** API gửi câu hỏi tới model văn bản đã cấu hình rồi trả lời. API không tìm kiếm web hoặc lưu hội thoại.
- **Tìm kiếm:** API gửi truy vấn tới Tavily và trả về các kết quả đã lọc. API không yêu cầu model văn bản tóm tắt kết quả.
- **Nghiên cứu:** API tìm kiếm web một lần, sau đó gửi câu hỏi và trích đoạn tìm kiếm tới model văn bản. API trả lời cùng các nguồn tương ứng. Nếu không có nguồn dùng được, API trả `No relevant sources were found.` và danh sách nguồn rỗng.
- **Tạo ảnh:** API gửi một prompt tới model ảnh đã cấu hình rồi trả URL ảnh và/hoặc dữ liệu base64. API không tải xuống hoặc lưu ảnh.
- **Tiếp nhận text/file:** API gửi text thô hoặc nội dung TXT/MD tới model văn bản; gửi PNG/JPEG tới model vision đã cấu hình. Kết quả có trạng thái từng nguồn.
- **Chuẩn hóa đầu vào:** API gửi các nguồn đã trích xuất tới model văn bản, kiểm tra cấu trúc response và xác thực các source ID được trích dẫn.

Các thao tác này dùng mô hình request/response và không lưu lịch sử. Hiện chưa có endpoint điều phối toàn bộ quy trình nội dung nào được đăng ký.

## Quy trình nội dung chưa được tích hợp

Quy trình nội dung đầy đủ hiện chỉ có tài liệu định hướng. API tiếp nhận và chuẩn hóa nguồn đã có, nhưng chưa có content run, lưu trữ bền vững hoặc endpoint điều phối.

Trang `/` hiện là HTML trống và không gửi request tới API. Các request tới endpoint dự kiến của quy trình nội dung hoặc tài nguyên lượt chạy trả `404`. Không xem quy trình nội dung là hợp đồng API đang khả dụng.
