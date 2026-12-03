# Đặc tả: Workspace cá nhân tạo nội dung đa kênh

- **Trạng thái:** Chờ người dùng duyệt
- **Ngày tạo:** 2026-12-02
- **Mục đích:** Mở rộng Studio hiện có thành workspace web cho một người điều khiển quy trình tạo bài đăng và ảnh, có lịch sử và duyệt từng bước.
- **Liên quan:** `2026-11-29-content-image-pipeline-design.md`

## 1. Mục tiêu

Người dùng nhập một brief, tạo các phiên bản nội dung Facebook và Instagram trong cùng một lượt, theo dõi và chủ động chạy từng bước, duyệt/chỉnh kết quả trung gian, rồi xem và tải toàn bộ bài đăng, prompt và ảnh từ lịch sử lượt chạy.

## 2. Luồng chính

1. Người dùng mở lịch sử, chọn một lượt cũ hoặc tạo lượt mới.
2. Nhập brief; chọn Facebook và Instagram; đặt format và độ dài mục tiêu riêng cho mỗi kênh.
3. Chọn số ảnh (mặc định 5). Mỗi ảnh có prompt, kích thước/tỷ lệ và hướng bố cục riêng; cho phép chỉnh trước khi tạo.
4. Người dùng bấm chạy bước hiện tại. Backend chạy đúng bước đó, lưu đầu vào/đầu ra và trạng thái; giao diện hiển thị tiến độ và kết quả.
5. Sau mỗi bước, lượt dừng ở trạng thái chờ duyệt. Người dùng xem/chỉnh kết quả rồi bấm chạy bước kế tiếp; không tự chạy tiếp.
6. Tạo ảnh lưu trạng thái từng ảnh riêng. Ảnh thành công được giữ lại khi ảnh khác lỗi; có thể thử lại ảnh lỗi mà không tạo lại ảnh đã hoàn tất.
7. Kết quả cuối hiển thị riêng theo nền tảng, kèm prompt và thư viện ảnh; có thể mở lại từ lịch sử.

## 3. Giao diện

- **Thanh trái:** lịch sử các lượt, trạng thái và thời điểm; tạo lượt mới.
- **Vùng giữa:** brief, bước đang xử lý, đầu ra cần xem/chỉnh, trạng thái và nút chạy bước tiếp theo.
- **Vùng phải:** cấu hình Facebook/Instagram và danh sách ảnh; mỗi ảnh có preview, prompt, kích thước/tỷ lệ và bố cục.
- Trên màn hình hẹp, lịch sử và cấu hình chuyển thành ngăn mở/đóng; nội dung và nút chạy vẫn dùng được.
- Chỉ hiện hành động có API thật. Không giả lập trạng thái chạy hoặc giả định provider thành công.

## 4. Hợp đồng và trạng thái

- Mỗi run lưu snapshot brief, các kênh được chọn, format/độ dài từng kênh và cấu hình từng ảnh.
- Run chuyển qua `ready → running → awaiting_review → running → succeeded`; lỗi chuyển thành `failed`, giữ kết quả đã có và cho retry bước/ảnh thất bại. Trạng thái phải tồn tại sau khi tải lại trang.
- Mỗi thao tác chạy bước là một lệnh backend riêng, chỉ bắt đầu khi người dùng bấm; kết quả bước được lưu trước khi giao diện cho phép tiếp tục.
- Mỗi phiên bản bài đăng có `platform`, `format`, `target_length` và nội dung. UI có bộ đếm ký tự; độ dài là mục tiêu do người dùng đặt, không khẳng định đó là giới hạn chính thức của nền tảng.
- Mỗi ảnh có định danh, prompt, kích thước/tỷ lệ, hướng bố cục, trạng thái và artifact reference. Artifact ảnh lưu riêng trong artifact store; metadata liên kết với run để mở lại từ lịch sử.
- Một run có thể chứa cả phiên bản Facebook và Instagram. Lịch sử hiện có tiếp tục là lối vào và lưu trữ chính.

## 5. Phạm vi và giả định

**Bao gồm:** giao diện web cá nhân, lịch sử run, tiến độ trực tiếp, điều khiển từng bước, đầu ra bài viết Facebook/Instagram, cấu hình và kết quả nhiều ảnh.

**Không bao gồm:** TUI/CLI làm giao diện chính, tự đăng bài lên mạng xã hội, lịch đăng, workflow canvas/reorder tự do, cộng tác nhiều người hoặc kết nối tài khoản Facebook/Instagram.

**Giả định cần người dùng duyệt:** mặc định tạo 5 ảnh nhưng cho đổi số lượng; hai kênh được tạo cùng lượt; độ dài bài là mục tiêu ký tự có thể chỉnh; người dùng duyệt đầu ra trước khi chạy bước kế tiếp.

## 6. Tiêu chí chấp nhận

- Chưa có model/provider call nào chạy trước thao tác bấm của người dùng.
- Một lần bấm chỉ chạy bước được chọn; sau khi hoàn tất, run chờ duyệt và không tự chạy bước sau.
- Tải lại hoặc mở lại lịch sử vẫn xem được brief, cấu hình, trạng thái từng bước, đầu ra và artifacts.
- Một run tạo được hai phiên bản bài viết độc lập, Facebook và Instagram, theo format và độ dài mục tiêu tương ứng.
- Có thể cấu hình 5 ảnh với kích thước/tỷ lệ, prompt và bố cục khác nhau; tiến độ, lỗi và retry hiển thị theo từng ảnh.
- Khi lỗi, không mất đầu vào hoặc kết quả đã hoàn tất; retry không tạo lại ảnh đã thành công.

## 7. Ràng buộc hiện tại

Backend hiện tự lên lịch chạy toàn pipeline khi tạo run (`src/content_pipeline/api/studio.py`); kiểm thử bước tạo một run riêng, không phải bước tiếp theo của cùng run (`src/content_pipeline/application/pipeline/service.py`). Pipeline chưa có bước tạo bài theo nền tảng; bước ảnh hiện chỉ lưu một artifact từ prompt đầu tiên ở kích thước cố định (`src/content_pipeline/application/steps/definitions.py`, `src/content_pipeline/application/steps/implementations.py`). Kế hoạch triển khai phải mở rộng API, persistence, pipeline và UI cùng nhau; chỉ đổi giao diện không đáp ứng đặc tả.
