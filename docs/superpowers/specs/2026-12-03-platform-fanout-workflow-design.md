# Đặc tả: Fan-out workflow nội dung theo platform

- **Trạng thái:** Chờ người dùng duyệt
- **Ngày tạo:** 2026-12-03
- **Phạm vi:** Backend FastAPI; không thay đổi UI.
- **Liên quan:** `docs/superpowers/specs/2026-12-02-personal-content-workflow-design.md` (đặc tả đó chưa được duyệt; tài liệu này chỉ mô tả fan-out backend và không kế thừa yêu cầu UI/manual workflow của nó).

## 1. Mục tiêu

Hoàn thiện run hiện có để tạo nội dung theo nhiều platform độc lập. Cấu hình profile nằm trong YAML; mỗi run hợp nhất default, profile và override rồi lưu snapshot. Mỗi platform có post, image prompt, ảnh, validation, trạng thái lỗi và khả năng resume riêng. Lỗi một platform không ngăn platform còn lại hoàn tất.

## 2. Luồng

```text
brief + platforms + run overrides
  → resolve defaults + platform profiles + run overrides
  → lưu resolved config snapshot trong run
  → normalize_brief → optimize_input (dùng chung)
  → fan-out song song cho từng platform:
       generate_copy → validate length/hashtags/CTA
       → generate_image_prompt → generate_image(s) theo profile
  → trả kết quả và trạng thái riêng cho mỗi platform
```

Thứ tự merge: `defaults < platform profile < run override`. Override chỉ được phép thay đổi các field đã khai báo trong schema; platform không có trong config bị từ chối trước khi xếp lịch run. Snapshot không thay đổi khi file YAML được cập nhật sau đó.

## 3. Platform config và API

- Thêm `config/platforms.yaml` làm nguồn profile runtime và prompt templates có phiên bản trong `prompts/`.
- Config chứa aliases model text/image; language; số lần thử tối đa (mặc định 2 lần tổng cộng), thời gian nghỉ giữa lần thử (3 giây), timeout text/image (60/180 giây); mỗi profile chứa `max_chars`, tone, min/max hashtags, CTA, prompt template, aspect ratio, image size/style hint và số ảnh mặc định.
- Giữ các API request cũ (`brief`, `content_options`, `config_overrides`) hoạt động. Bổ sung cách gọi gọn bằng danh sách platform và run overrides có kiểu dữ liệu chặt chẽ; không yêu cầu caller lặp lại cấu hình profile mặc định.
- Thêm `GET /studio/platforms` để trả danh sách profile đã nạp và cấu hình công khai an toàn; không trả provider credentials.
- Mở rộng `POST /studio/step-tests` để nhận `platform` khi kiểm thử nhánh platform.
- Khi merge run, lưu cả resolved profile, platform được chọn và overrides vào config snapshot hiện có. Không thêm schema DB trừ khi trạng thái JSON hiện tại không đủ cho tính đúng đắn hoặc truy vấn cần thiết.

Profiles ban đầu phải giữ tương thích `facebook` và `instagram` đã được API chấp nhận, đồng thời thêm `tiktok` và `linkedin` trong thiết kế trước. `max_chars` là giới hạn ứng dụng trong profile, không phải khẳng định về giới hạn chính thức của nền tảng. Giá trị ban đầu: Facebook 1200, Instagram 1800 (giá trị mẫu đã có trong test), TikTok 300, LinkedIn 1800; người vận hành có thể đổi trong YAML hoặc run override. Instagram mặc định này cần được người dùng xác nhận khi review.

## 4. Copy, validation và retry

- LLM trả structured output cho `caption`, `hashtags`, `cta`; backend render thành `text` hoàn chỉnh theo thứ tự và separator ổn định. Giữ `text`/`actual_chars` trong output API hiện có để tránh phá caller.
- Đo giới hạn trên chuỗi đã render, gồm caption, CTA, hashtag và dấu phân cách; output vượt `max_chars` không được đánh dấu thành công. Validation cũng kiểm tra số hashtag theo profile và các platform/variant ID được trả đúng, không thiếu hoặc trùng.
- Khi output sai schema hoặc vi phạm validation, gọi lại prompt yêu cầu sửa trong giới hạn `max_attempts`. Lỗi mạng/timeout/429/5xx được retry có giới hạn; lỗi request 4xx không retry. Lỗi sau lần cuối được gắn vào nhánh tương ứng.
- Các nhánh chạy song song có giới hạn bằng số platform được chọn; lỗi/cancel ở một nhánh không hủy các nhánh khác. Ảnh dùng size/aspect/style theo profile và adapter hiện có để crop/resize về kích thước đích.

## 5. Trạng thái, partial failure và resume

- Lưu trạng thái/attempts và output theo platform trong step state JSON hiện có; bảo toàn kết quả thành công khi nhánh khác lỗi.
- Run chỉ hoàn tất thành công khi mọi platform được chọn hoàn tất các bước bắt buộc. Nếu có nhánh lỗi sau khi các nhánh còn lại kết thúc, run ở trạng thái `failed` nhưng vẫn trả đủ output thành công và lỗi theo platform.
- `POST /studio/runs/{run_id}/resume` chạy lại các nhánh lỗi từ bước lỗi đầu tiên của từng nhánh; không gọi lại model cho platform đã hoàn tất. Config snapshot cũ được dùng khi resume.
- Trạng thái nhánh và lỗi dùng mã ổn định, message an toàn; không trả raw provider error, credentials hoặc nội dung response lỗi.
- Giữ nguyên retry ảnh theo variant hiện có; variant ID/route phải phân biệt được platform để tránh retry nhầm khi hai profile cùng dùng một variant ID.

## 6. Tương thích và không thuộc phạm vi

- Giữ nguyên bước `normalize_brief` và `optimize_input` dùng chung, API run hiện tại, manual/automatic modes, step tests, image artifact storage và image-variant retry.
- Không thêm UI, tự đăng bài, lịch đăng, workflow canvas, tham chiếu ảnh nguồn, queue bền vững hoặc nền tảng ngoài Facebook/Instagram/TikTok/LinkedIn.
- Không thay đổi cấu hình proxy LiteLLM hoặc public port `9910`.

## 7. Tiêu chí chấp nhận

1. `GET /studio/platforms` trả đúng profile đã nạp; profile/request sai bị từ chối trước mọi model call.
2. Một run nhiều platform gọi từng nhánh song song, giữ thứ tự output ổn định theo request và trả status riêng từng platform.
3. Một platform lỗi không làm mất kết quả platform thành công; run tổng thể phản ánh partial failure.
4. Nội dung cuối không vượt `max_chars`; hashtag bounds và structured output được kiểm tra; output sai thử lại không quá số lần snapshot quy định.
5. Resume chỉ gọi lại platform/step lỗi và dùng đúng snapshot dù YAML hoặc config hiện tại đã đổi.
6. Cấu hình mặc định < profile < run override cho mọi field; API hiện có tiếp tục nhận body cũ.
7. Unit/integration tests dùng fake clients để chứng minh concurrency, isolated failure, length/hashtag validation, retry/backoff/timeout, snapshot/merge, resume chọn đúng nhánh và không lộ lỗi provider.
8. Docker build chứa YAML/templates và API mới vẫn chạy trên `9910`; kiểm tra OpenAPI và route công khai không lộ secrets.

## 8. Ràng buộc triển khai cần chốt trong plan

`RunModel.config_snapshot` và `RunStepModel.state` hiện lưu JSON, còn `PipelineExecutor` thực thi tuyến tính theo step. Kế hoạch phải chỉ rõ cách biểu diễn kết quả/attempts từng nhánh trong state hiện tại để resume có thể bỏ qua nhánh đã thành công; nếu không bảo đảm được bằng JSON state, cần nêu migration nhỏ, có kiểm thử tương thích cho run cũ. PyYAML đang là dev dependency trong `pyproject.toml`, nên YAML runtime loader cần chuyển dependency sang runtime và khóa lại `uv.lock`; Dockerfile hiện chỉ copy source/Alembic, cần đóng gói YAML/templates.
