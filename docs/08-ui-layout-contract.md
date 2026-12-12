# Hợp đồng layout giao diện

Tài liệu này quy định phần dùng chung phải giữ ổn định và vùng được phép sửa khi cập nhật giao diện WiseAI.

## Layout dùng chung

`web/main.jsx` sở hữu khung `AppShell`, sidebar, trạng thái API và thanh tiêu đề. `web/app.css` định kiểu khung dùng chung và breakpoint. Giữ nguyên cấu trúc, thứ tự và hành vi của các phần này khi sửa nội dung một trang.

Tiêu đề thanh trên căn giữa trong vùng nội dung của ứng dụng. Sidebar nằm ngoài vùng này. Trên màn hình nhỏ, nút mở sidebar nằm bên phải và không làm lệch tiêu đề.

## Vùng được phép sửa

Trang Bài đăng có đúng một vùng JSX cho nội dung trang:

```jsx
{/* UI_PAGE_EDITABLE: post:start */}
...
{/* UI_PAGE_EDITABLE: post:end */}
```

Chỉ sửa nội dung trang bên trong cặp marker tương ứng. Không sửa `AppShell`, sidebar, thanh tiêu đề, trạng thái API hoặc cấu hình responsive dùng chung để thay đổi riêng nội dung trang.

CSS nội dung trang Bài đăng nằm trong các cặp marker sau `web/app.css`:

```css
/* UI_PAGE_STYLES: post:start */
@scope (.page-post) {
  :scope { /* phần tử gốc */ }
  .brief-panel { /* chỉ hậu duệ trong scope */ }
}
/* UI_PAGE_STYLES: post:end */
```

Có một cặp cho kiểu cơ bản và một cặp trong từng breakpoint có quy tắc riêng cho trang. Mỗi cặp phải nằm trong `@scope (.page-post)`. Dùng `:scope` cho chính phần tử gốc và selector không tiền tố cho các thành phần con trong scope. Không đặt selector trang không giới hạn bên ngoài scope. Chỉ thêm quy tắc breakpoint khi bố cục thực sự cần đổi ở kích thước đó.

## Mở rộng nhiều trang

Hiện giao diện có một trang Bài đăng; marker không tự tạo route hoặc trang mới. Khi có yêu cầu thêm trang:

1. Tạo nội dung riêng cho trang và một cặp marker JSX có mã trang duy nhất, ví dụ `settings`.
2. Thêm kiểu riêng trong cặp marker CSS cùng mã, giới hạn selector dưới `.page-settings`.
3. Tích hợp route và điều hướng theo yêu cầu sản phẩm cụ thể. Không giả định route đã tồn tại.
4. Dùng chung `AppShell`, sidebar, thanh tiêu đề, token và breakpoint. Không sao chép một bộ khung mới cho từng trang.
5. Hoàn tất tất cả trạng thái và nội dung của trang. Không để trang giả, phần trống thay cho chức năng đã yêu cầu hoặc nhãn dẫn tới route chưa hoạt động.

Mọi chỉnh sửa ngoài vùng được đánh dấu chỉ dành cho thay đổi có chủ đích tới chính layout dùng chung, hoặc khi người dùng yêu cầu rõ. Khi đó cập nhật hợp đồng này cùng thay đổi.

## Kiểm tra

Sau thay đổi giao diện, chạy `npm run build:web`. Mở ứng dụng trong trình duyệt để kiểm tra căn giữa tiêu đề, sidebar, breakpoint liên quan và nội dung của từng trang đã sửa. API hiện có `GET /health`; không xem đó là bằng chứng route của một trang mới đã được triển khai.
