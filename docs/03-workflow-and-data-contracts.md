# Luồng API và hợp đồng dữ liệu

Hợp đồng API được ghi trong [tài liệu tham khảo API](05-api.md). Trang này mô tả luồng của các thao tác API hiện được cung cấp.

## Các luồng request hiện tại

- **Hỏi đáp:** API gửi câu hỏi tới model văn bản đã cấu hình rồi trả lời. API không tìm kiếm web hoặc lưu hội thoại.
- **Tìm kiếm:** API gửi truy vấn tới Tavily và trả về các kết quả đã lọc. API không yêu cầu model văn bản tóm tắt kết quả.
- **Nghiên cứu:** API tìm kiếm web một lần, sau đó gửi câu hỏi và trích đoạn tìm kiếm tới model văn bản. API trả lời cùng các nguồn tương ứng. Nếu không có nguồn dùng được, API trả `No relevant sources were found.` và danh sách nguồn rỗng.
- **Tạo ảnh:** API gửi một prompt tới model ảnh đã cấu hình rồi trả URL ảnh và/hoặc dữ liệu base64. API không tải xuống hoặc lưu ảnh.
- **Tiếp nhận text/file:** API gửi text thô hoặc nội dung TXT/MD tới model văn bản; gửi PNG/JPEG tới model vision đã cấu hình. Kết quả có trạng thái từng nguồn.
- **Chuẩn hóa đầu vào:** API gửi các nguồn đã trích xuất tới model văn bản, kiểm tra cấu trúc response và xác thực các source ID được trích dẫn.
- **Lập kế hoạch:** API nhận brief, thông tin đã chuẩn hóa và research tùy chọn; trả góc tiếp cận, thông điệp, dàn ý, hướng hình ảnh, claim cần kiểm tra và rủi ro.
- **Soạn bài:** API nhận brief cùng kế hoạch do client gửi; trả caption, CTA, hashtag, chữ trên ảnh, claim cần kiểm tra và rủi ro.

Các thao tác dùng request/response độc lập và không lưu lịch sử. Giao diện giữ kết quả và trạng thái duyệt trong phiên hiện tại. Chưa có API quản lý content run, điều phối bền vững hoặc đăng bài.

## Quy trình nội dung theo từng giai đoạn

Trang `/` yêu cầu người dùng duyệt thông tin đã chuẩn hóa trước khi lập kế hoạch, duyệt kế hoạch trước khi soạn bài và duyệt bản nháp trước khi tạo ảnh. Nghiên cứu là tùy chọn. Các bước gọi API riêng; API soạn bài nhận kế hoạch do client gửi và không xác minh trạng thái duyệt phía máy chủ. Không có lượt xử lý bền vững hoặc API phục hồi sau lỗi.
