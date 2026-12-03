# Kế hoạch triển khai Chat Studio

> Hướng giao diện được xác nhận ngày 2026-12-02: hybrid, chat và điều khiển pipeline cùng hiện diện khi đủ không gian; trên màn hình nhỏ chuyển điều khiển sang drawer. Hoàn thiện trên nền mã đang có, không dựng lại các API/schema đã triển khai.

**Mục tiêu:** Studio tiếng Việt cho nhóm nội bộ: nhập yêu cầu qua hội thoại, theo dõi kết quả và trạng thái pipeline, truy cập cấu hình/thử/resume khi cần.

**Kiến trúc:** Giữ React/TypeScript, FastAPI, SQLite, LiteLLM Proxy và pipeline hiện có. Dùng timeline sự kiện gắn hội thoại; không suy luận liên kết theo timestamp. Bản ghi cũ không có liên kết vẫn ở lịch sử riêng.

**Tham khảo tương tác:** [YanAI sidebar](https://github.com/huaiyuechusan/YanAI/blob/main/web/src/app/image/components/image-sidebar.tsx), [composer](https://github.com/huaiyuechusan/YanAI/blob/main/web/src/app/image/components/image-composer.tsx), [kết quả](https://github.com/huaiyuechusan/YanAI/blob/main/web/src/app/image/components/image-results.tsx); [SpindleStudio](https://github.com/zanllp/SpindleStudio). Chỉ tham khảo cấu trúc và tương tác, không sao chép nhận diện.


## Hiện trạng và quyết định dữ liệu

- Backend hiện có bảng `conversation_events`, `image_requests`, API event feed và endpoint chat/run/image-request theo hội thoại; frontend có client/types tương ứng. Không tạo migration hoặc route trùng lặp; xác minh test các hợp đồng hiện hữu và chỉ bổ sung phần còn thiếu.
- Run và yêu cầu ảnh được ghi cùng event trước khi đưa vào coordinator/provider; idempotency đã có. Kiểm tra retry đồng thời khi request còn pending, không mở rộng thành queue bền vững vì không nằm trong phạm vi đã duyệt.
- Migration giữ các run/ảnh legacy chưa thể gắn với hội thoại. Không suy luận ghép nối; chúng hiển thị trong lịch sử cũ.
- UI hiện đã có timeline, composer ba chế độ, lưu draft theo hội thoại, panel pipeline, thao tác cấu hình/thử/resume và theme. Hạng mục hoàn thiện là bố cục hybrid, trạng thái và tương tác chưa được xác minh, không dựng lại feature đã chạy.

## Task 3: Khung Studio, sidebar và panel

- [ ] Bố cục desktop ba vùng: lịch sử, hội thoại và rail quy trình tóm tắt. Drawer chi tiết tiếp tục chứa cấu hình bước, thử step và resume; rail không lặp lại toàn bộ form.
- [ ] Ở tablet/mobile, rail quy trình trở thành nút mở drawer; lịch sử dùng overlay có Escape và trả focus về trigger. Chọn run legacy mở đúng chi tiết, có đường đóng quay lại hội thoại.
- [ ] Hiển thị gần đây từ dữ liệu run thật, trạng thái rõ và lịch sử có thể mở rộng; không tự gán run/ảnh cũ vào hội thoại.
- [ ] Giữ draft, hội thoại đang chọn và theme khi mở/đóng panel; bảo toàn thao tác save config, test step, xem/tải artifact, resume.
- [ ] Test thực tế tương tác panel, focus/Escape, load-more, chuyển hội thoại trong khi tải và khôi phục run; cập nhật checklist theo code hiện có trước khi đánh dấu.


## Task 5: Hoàn thiện và kiểm chứng

**Phạm vi:** Bố cục hybrid và các thiếu sót hành vi đã xác nhận. Không đổi backend chỉ vì styling; chỉ sửa backend nếu test làm rõ lỗi trong hợp đồng đang có.

- [ ] Giữ palette trung tính với một accent hiện hữu; typography dễ đọc tiếng Việt, chiều rộng dòng chat hợp lý, trạng thái rỗng/tải/lỗi/thành công có hướng khắc phục.
- [ ] Kiểm tra desktop 1440×900, tablet 768×1024, mobile 320×568 và 390×844; theme sáng/tối, zoom 200%, reduced motion, bàn phím và không tràn/che composer.
- [ ] Chạy frontend build, typecheck, lint và test liên quan; chạy các integration test backend liên quan nếu có backend sửa đổi.
- [ ] Không chạy thao tác Docker phá volume. Chỉ build container nếu runtime cần; không gọi model tạo ảnh trả phí. Xác minh provider đang giới hạn ảnh bằng test/preview deterministic.
- [ ] Kiểm tra hành vi thật của control, thông báo lỗi có hướng khôi phục, và giới hạn provider; không tuyên bố cải thiện hiệu năng nếu chưa đo.

## Thứ tự

1. Đối chiếu test và hợp đồng hiện có; kiểm tra retry/polling và lịch sử legacy.
2. Hoàn thiện responsive shell hybrid, drawer và đường quay lại hội thoại.
3. Chạy checks frontend; chạy backend tests nếu backend đổi; kiểm tra UI thật ở viewport mục tiêu.

**Điều kiện bàn giao:** Hội thoại và trạng thái pipeline cùng dễ quan sát trên desktop; các thao tác chuyên sâu còn truy cập được; mobile và keyboard không bị chặn; lịch sử legacy trung thực; provider không được trình bày sai khả năng. Chưa gọi model ảnh thật nếu provider chưa hỗ trợ.

