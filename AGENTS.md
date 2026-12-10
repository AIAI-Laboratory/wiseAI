# Hướng dẫn dành cho tác nhân AI

WiseAI là dự án mới. Không giả định nội dung kho mã, chi tiết triển khai hoặc quy ước trước đây vẫn còn áp dụng.

Trước khi thay đổi:

1. Đọc `RULE.md` và các tài liệu liên quan trong `docs/`.
2. Kiểm tra working tree và cấu hình dự án hiện tại. Tài liệu thể hiện định hướng sản phẩm, không chứng minh tính năng đã tồn tại.
3. Hỏi lại khi yêu cầu phụ thuộc vào quyết định sản phẩm hoặc kiến trúc chưa được chốt.
4. Giữ thay đổi trong phạm vi yêu cầu và bảo toàn các thay đổi khác của người dùng.
5. Dùng `uv` để quản lý môi trường và thư viện Python. Giữ `pyproject.toml` và `uv.lock` đồng bộ.
6. Chạy các bước kiểm tra hiện có trong dự án. Chỉ báo những bước đã chạy và kết quả thực tế.

## Quy trình xác minh bằng trình duyệt

Khi dùng trình duyệt để xác minh, hãy đóng phiên trình duyệt do agent mở sau khi kiểm tra xong, dù kiểm tra đạt hay không. Không để tab mở khi hoàn tất, trừ khi người dùng yêu cầu giữ lại để xem.

## Nội dung mạng xã hội và hình ảnh

Khi làm bài đăng mạng xã hội, hình ảnh chiến dịch, prompt tạo ảnh hoặc ý tưởng carousel, hãy đọc `.agents/skills/wiseai-social-creative/SKILL.md` cùng mọi hướng dẫn thương hiệu được cung cấp trước khi lập kế hoạch. Skill này là hướng dẫn chuyên biệt có thẩm quyền của dự án cho loại công việc đó.

Không commit, push, reset hoặc loại bỏ thay đổi nếu chưa được yêu cầu rõ ràng. Không đưa thông tin xác thực, dữ liệu riêng tư, cơ sở dữ liệu cục bộ hoặc tệp sinh tự động vào hệ thống quản lý phiên bản.
