# Hướng dẫn dành cho tác nhân AI

WiseAI là dự án mới. Không giả định nội dung kho mã, chi tiết triển khai hoặc quy ước trước đây vẫn còn áp dụng.

Trước khi thay đổi:

1. Đọc `RULE.md` và các tài liệu liên quan trong `docs/`.
2. Kiểm tra working tree và cấu hình dự án hiện tại. Tài liệu thể hiện định hướng sản phẩm, không chứng minh tính năng đã tồn tại.
3. Hỏi lại khi yêu cầu phụ thuộc vào quyết định sản phẩm hoặc kiến trúc chưa được chốt.
4. Giữ thay đổi trong phạm vi yêu cầu và bảo toàn các thay đổi khác của người dùng.
5. Dùng `uv` để quản lý môi trường và thư viện Python. Giữ `pyproject.toml` và `uv.lock` đồng bộ.
6. Chạy các bước kiểm tra hiện có trong dự án. Chỉ báo những bước đã chạy và kết quả thực tế.

## Quy tắc UX/UI

- ABSOLUTE: zero emoji trong UI, mã, tài liệu và báo cáo. Chạy `python3 scripts/check_no_emoji.py`.
- Never state a number you did not measure. Chạy `node scripts/accuracy_report.mjs` trước khi báo hoàn tất và nêu đúng kết quả thực tế.
- Kết quả `SKIPPED` không phải là đạt. Chụp và kiểm tra giao diện, sau đó tương tác với từng điều khiển.
- Render and look: chụp screenshot và kiểm tra tương tác thực tế.
- Token by intent: token phải đúng ý nghĩa hành động. One theme, one source of truth.
- Kiểm tra đủ eight states. Mobile is the base. Never ship a native select hoặc colored border on one side only.
- One thing leads. partial output is a broken output; không giao diện hoặc trạng thái dở dang.
- Tải skill phù hợp từ `.agents/skills/` khi có trong repo; tài liệu gốc nằm trong `components/`, `accessibility/`, `tokens/` và `workflows/`.
- Domain: ghi rõ lĩnh vực và bối cảnh trước khi chọn hướng thiết kế.
- No hooks are configured in this repo. Chạy các gate được nêu trong yêu cầu thay vì giả định có kiểm tra tự động.

- Trước khi sửa UI, đọc `docs/08-ui-layout-contract.md`. Giữ nguyên layout dùng chung; chỉ sửa trong cặp marker JSX/CSS của trang tương ứng. Trang mới cần marker riêng, route và điều hướng chỉ được thêm khi yêu cầu sản phẩm nêu rõ.

## Quy trình xác minh bằng trình duyệt

Khi dùng trình duyệt để xác minh, hãy đóng phiên trình duyệt do agent mở sau khi kiểm tra xong, dù kiểm tra đạt hay không. Không để tab mở khi hoàn tất, trừ khi người dùng yêu cầu giữ lại để xem.

## Nội dung mạng xã hội và hình ảnh

Khi làm bài đăng mạng xã hội, hình ảnh chiến dịch, prompt tạo ảnh hoặc ý tưởng carousel, hãy đọc `.agents/skills/wiseai-social-creative/SKILL.md` cùng mọi hướng dẫn thương hiệu được cung cấp trước khi lập kế hoạch. Skill này là hướng dẫn chuyên biệt có thẩm quyền của dự án cho loại công việc đó.

Không commit, push, reset hoặc loại bỏ thay đổi nếu chưa được yêu cầu rõ ràng. Không đưa thông tin xác thực, dữ liệu riêng tư, cơ sở dữ liệu cục bộ hoặc tệp sinh tự động vào hệ thống quản lý phiên bản.
