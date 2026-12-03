# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Nhóm nội bộ tạo nội dung và hình ảnh từ brief, xem lại lịch sử và kiểm soát các bước xử lý khi cần.

## Product Purpose

WiseAI Content Studio cho phép nhóm nội bộ trò chuyện với hệ thống hoặc chạy pipeline nội dung/ảnh theo yêu cầu. Thành công là nhập yêu cầu thuận tiện, xem kết quả và lịch sử, đồng thời kiểm tra và điều khiển pipeline khi cần.

## Positioning

Studio kết hợp một luồng nhập yêu cầu theo hội thoại với pipeline tuần tự do backend khai báo; người dùng không tự nối hoặc sắp xếp bước.

## Operating Context

Ứng dụng web React/TypeScript gọi backend FastAPI. Pipeline chạy qua LiteLLM Proxy. Run, hội thoại và artifacts được lưu cục bộ bằng SQLite và artifact store.

## Capabilities and Constraints

Có các chế độ chat, chạy pipeline và xử lý ảnh; lịch sử hội thoại/run/ảnh; cấu hình pipeline; xem và thử từng bước; resume run lỗi; xem và tải artifacts; theme sáng/tối/theo hệ thống. Chỉ thể hiện những thao tác backend/provider thực sự hỗ trợ. Khả năng tham chiếu/chỉnh sửa ảnh phụ thuộc hợp đồng provider hiện có và không được giả định là thành công. Pipeline là thứ tự cố định từ backend, không phải canvas workflow tự do. Xác thực, phân quyền, cộng tác và queue phân tán ngoài phạm vi đã xác nhận.

## Evidence on Hand

Có mã nguồn và test trong repository; không có khách hàng, số liệu hiệu năng, testimonial hoặc tài sản thương hiệu được xác nhận để trình bày như bằng chứng.

## Product Principles

- Ưu tiên luồng nhập brief và xem kết quả rõ ràng.
- Giữ khả năng quan sát và điều khiển pipeline khi người dùng cần.
- Lịch sử phải phản ánh liên kết dữ liệu thực, không suy luận theo timestamp.
- Báo trạng thái/lỗi provider trung thực; giữ nội dung nhập khi thao tác thất bại.
- Không đưa tính năng chưa được backend hỗ trợ thành affordance đang hoạt động.
