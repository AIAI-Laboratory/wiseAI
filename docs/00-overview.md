# Tổng quan WiseAI

## Phần đã triển khai

WiseAI cung cấp thư viện Python và ứng dụng FastAPI chạy cục bộ. API hiện đăng ký các chức năng hỏi đáp bằng văn bản, tìm kiếm web, tổng hợp nghiên cứu, tạo ảnh và tiếp nhận đầu vào text/file để trích xuất, chuẩn hóa. Đường dẫn `/` phục vụ bộ khung giao diện sáng kiểu macOS với thanh bên có thể thu gọn; trang chưa kết nối các API tính năng.

Quy trình nội dung đầy đủ hiện chỉ có tài liệu định hướng, chưa có mã triển khai. Các API độc lập, gồm các bước tiếp nhận đầu vào, có thể gọi qua Swagger hoặc client. Xem [tài liệu API](05-api.md) để biết các route hiện có.

## Định hướng sản phẩm

Định hướng sản phẩm là quy trình theo từng bước, chuyển brief và bộ tài nguyên do người dùng chuẩn bị thành gói nội dung có nghiên cứu và có thể xem lại. Hệ thống không nhằm tạo chiến dịch hoàn chỉnh chỉ từ một URL. Xem [đặc tả quy trình nội dung](06-content-workflow-spec.md) để biết yêu cầu đề xuất và các quyết định còn mở.

## Danh mục tài liệu

1. [Mục tiêu và phạm vi](01-goals-and-scope.md)
2. [Kiến trúc hệ thống](02-system-architecture.md)
3. [Luồng API và hợp đồng dữ liệu](03-workflow-and-data-contracts.md)
4. [Quyết định và câu hỏi còn mở](04-decisions-and-open-questions.md)
5. [Tài liệu tham khảo API](05-api.md)
6. [Đặc tả quy trình nội dung](06-content-workflow-spec.md)
7. [Cấu trúc kho mã](07-repository-layout.md)
8. [Hợp đồng layout giao diện](08-ui-layout-contract.md)
