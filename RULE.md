# Quy tắc dự án WiseAI

## Trạng thái dự án

WiseAI là dự án mới. Không áp dụng giả định về công nghệ, kiến trúc, API hoặc tính năng từ trạng thái kho mã trước đây. Xác nhận từng chi tiết triển khai trong working tree hiện tại hoặc với người dùng.

Kho mã dùng `uv` để quản lý dự án và thư viện Python. `pyproject.toml` khai báo metadata dự án; `uv.lock` ghi lại các phiên bản thư viện đã phân giải. Không sửa lockfile bằng tay; dùng `uv add`, `uv remove` hoặc `uv lock`.

## Tài liệu

- Đọc các tệp liên quan trong `docs/` trước khi triển khai hành vi sản phẩm.
- Xem tài liệu thiết kế là hành vi dự kiến, không phải bằng chứng cho thấy tính năng đã được triển khai.
- Viết tài liệu hướng đến người dùng bằng tiếng Việt rõ ràng, trừ khi người dùng yêu cầu ngôn ngữ khác.
- Chỉ ghi hướng dẫn cài đặt, kiến trúc, API và kiểm thử đã được xác minh trong dự án hiện tại.

## Thay đổi và an toàn

- Chỉ thực hiện thay đổi nhỏ nhất đáp ứng yêu cầu.
- Giữ nguyên thay đổi không liên quan của người dùng. Không reset, khôi phục hoặc xóa tệp ngoài phạm vi yêu cầu.
- Không đưa thông tin xác thực, dữ liệu cá nhân, cơ sở dữ liệu cục bộ hoặc tệp sinh tự động vào hệ thống quản lý phiên bản.
- Kiểm tra dữ liệu đầu vào không đáng tin cậy và giữ cơ chế xử lý lỗi để ngăn mất dữ liệu hoặc hành vi không an toàn.

## Xác minh

- Kiểm tra cấu hình dự án trước khi chọn lệnh test, lint hoặc build.
- Chạy các bước kiểm tra phù hợp có trong kho mã và báo đúng kết quả thực tế.
- Nếu không có bước kiểm tra phù hợp, nói rõ thay vì tự đặt ra.
