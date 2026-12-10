# Tổng quan WiseAI

## Phần đã triển khai

WiseAI cung cấp thư viện Python và ứng dụng FastAPI chạy cục bộ. API hiện đăng ký các chức năng hỏi đáp bằng văn bản, tìm kiếm web, tổng hợp nghiên cứu và tạo ảnh. Đường dẫn `/` hiện trả về trang HTML trống làm điểm bắt đầu cho giao diện sau này.

Mã quy trình nội dung vẫn có trong kho mã, nhưng `create_app()` chưa đăng ký router của quy trình này. Các API độc lập vẫn hoạt động và có thể gọi qua Swagger hoặc client. Xem [tài liệu API](05-api.md) để biết các route đang dùng được.

## Định hướng sản phẩm

Định hướng sản phẩm là quy trình theo từng bước, chuyển brief và bộ tài nguyên do người dùng chuẩn bị thành gói nội dung có nghiên cứu và có thể xem lại. Hệ thống không nhằm tạo chiến dịch hoàn chỉnh chỉ từ một URL. Các tính năng nhận folder, trích xuất tài liệu, phân tích ảnh và chỉnh sửa ảnh tham chiếu chưa được triển khai. Trích đoạn tìm kiếm chưa được xác minh; con người cần xem lại nội dung do AI tạo. Xem [đặc tả quy trình nội dung](06-content-workflow-spec.md) để biết input, output, các bước duyệt và giới hạn hiện tại.

## Danh mục tài liệu

1. [Mục tiêu và phạm vi](01-goals-and-scope.md)
2. [Kiến trúc hệ thống](02-system-architecture.md)
3. [Luồng API và hợp đồng dữ liệu](03-workflow-and-data-contracts.md)
4. [Quyết định và câu hỏi còn mở](04-decisions-and-open-questions.md)
5. [Tài liệu tham khảo API](05-api.md)
6. [Đặc tả quy trình nội dung](06-content-workflow-spec.md)
7. [Cấu trúc kho mã](07-repository-layout.md)
