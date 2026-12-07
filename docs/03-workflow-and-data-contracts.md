# Workflow và hợp đồng dữ liệu

## Workflow hiện có

Run full ở chế độ tự động (pipeline version 2) thực thi theo thứ tự:

```text
input → research_web → approve_research → normalize_brief → optimize_input → generate_posts → generate_image_prompts → generate_image
```

Sau `research_web`, run tạm dừng ở trạng thái `awaiting_approval`. API chỉ tiếp tục các bước sau khi người dùng duyệt đúng phiên bản nghiên cứu. Chế độ thủ công, step-test và run pipeline version 1 giữ hành vi tương ứng của chúng; run version 1 không có bước research/approval.

Các node Studio ánh xạ vào step như sau: `idea` → `input`; `research` → `research_web`; `approval` → `approve_research`; `analysis` → `normalize_brief`, `optimize_input`; `content` → `generate_posts`; `image` → `generate_image_prompts`, `generate_image`. Mỗi run lưu trạng thái và các step attempt có phiên bản để API trả về lịch sử và tính stale.

Hai step `generate_posts` và `generate_image_prompts` chạy riêng từng platform; kết quả giữ `platform` cùng `variant_id`. Resume giữ nhánh thành công, chỉ gọi lại nhánh copy/prompt lỗi. Tạo lại một node chạy lại node đó; kết quả ở các node phụ thuộc được đánh dấu stale và không tự chạy lại. Bước ảnh giữ artifact thành công và chỉ tạo lại variant lỗi.

## API

- `GET /studio/platforms`: danh sách profile platform an toàn.
- `GET /studio/pipeline`: mô tả pipeline và step.
- `GET /studio/pipeline/config`, `PUT /studio/pipeline/config`: đọc và lưu cấu hình pipeline.
- `POST /studio/runs`: nhận `brief` cùng `platforms`/`overrides` gọn hoặc `content_options` cũ; trả `202` cùng run ID.
- `GET /studio/runs/{run_id}`: đọc trạng thái run và kết quả riêng từng platform.
- `GET /studio/runs/{run_id}/workflow`: đọc trạng thái, attempt và phiên bản của sáu node Studio.
- `POST /studio/runs/{run_id}/research/approve` với `research_version`: duyệt phiên bản nghiên cứu đang chờ; trả `202` khi pipeline được xếp lịch tiếp tục.
- `POST /studio/runs/{run_id}/nodes/{node_id}/regenerate`: tạo lại node `research`, `analysis`, `content` hoặc `image`; node phụ thuộc được đánh dấu stale.
- `POST /studio/runs/{run_id}/resume`: chạy lại nhánh platform lỗi theo snapshot cũ.
- `POST /studio/step-tests`: tạo và xếp lịch run thử một step.
- `GET /studio/artifacts/{artifact_id}`: mở artifact của pipeline.
- `POST /studio/runs/{run_id}/image-variants/{variant_id}/retry?platform=instagram`: retry ảnh lỗi; `platform` tùy chọn để xác nhận variant thuộc platform. Không truyền vẫn tương thích client cũ.
- `POST /studio/image-generations` và `GET /studio/image-generations`: tạo ảnh từ ảnh tham chiếu và liệt kê lịch sử; `GET /studio/image-generations/{artifact_id}` đọc ảnh.
- `POST /studio/conversations/{conversation_id}/image-requests`: tạo ảnh tham chiếu trong cuộc trò chuyện; request multipart gồm `image`, `prompt`, `client_request_id`.

`POST /studio/step-tests` có thể nhận `platform` khi `step_id` là `generate_posts`; gửi `input_override.optimized_brief`, API tự lấy target length từ profile:

```json
{
  "step_id": "generate_posts",
  "platform": "instagram",
  "input_override": {
    "optimized_brief": {
      "topic": "Ra mắt cà phê cold brew",
      "audience": "Người yêu cà phê",
      "objective": "Giới thiệu sản phẩm",
      "key_message": "Ủ lạnh 18 giờ",
      "visual_direction": "Ánh sáng buổi sáng",
      "constraints": [],
      "optimized_brief": "Giới thiệu dòng cold brew mới."
    }
  }
}
```

`GET /health` kiểm tra backend. `GET /health/llm` kiểm tra LiteLLM Proxy mà không gọi model. `POST /health/llm/check` gửi request thật tới model và có thể phát sinh phí; response chỉ trả trạng thái an toàn.

## Cấu hình

Các API đọc/lưu cấu hình có thật, nhưng cả tám step khai báo `EmptyConfig`; hiện không có tùy chọn cấu hình per-step có thể chỉnh sửa. Đây là khoảng trống triển khai còn mở, không phải tính năng đã hoàn tất.

## Định tuyến model

Hai step `normalize_brief` và `generate_image_prompts` gọi alias `content-text`; step `generate_image` gọi `content-image`. `config/litellm_config.yaml` ánh xạ hai alias tới API XAH tương thích OpenAI. Backend dùng `LITELLM_PROXY_URL` và `LITELLM_PROXY_API_KEY`; proxy đọc `XAH_API_KEY` cho upstream.
Adapter ảnh chuẩn hóa ảnh từ provider thành đúng kích thước yêu cầu trước khi lưu artifact. Khi tỷ lệ ảnh nguồn khác tỷ lệ đích, ảnh được center-crop rồi resize bằng Lanczos, không kéo méo; nội dung ở rìa có thể bị cắt.

## Run, lỗi và restart

Run mới được xếp lịch xử lý bất đồng bộ trong tiến trình. Các trạng thái step gồm `running`, `awaiting_approval`, `succeeded`, `failed`, `skipped` và `interrupted`; run tự động có thể ở `awaiting_approval` sau research. Resume áp dụng với run `failed` có step lỗi, bắt đầu lại từ step lỗi đầu tiên. Lỗi thực thi đánh dấu run là failed. Khi tiến trình khởi động, run còn ở trạng thái `queued` hoặc `running` được đổi thành `interrupted`; không có tự động chạy lại. Cơ chế này không tương đương queue bền vững.

## Persistence và artifact

SQLite mặc định là `./data/studio.db`; Alembic migrations cần được áp dụng trước khi backend khởi động. `STUDIO_DATABASE_URL` có thể chọn URL migration/runtime khác. Artifact bytes nằm dưới `data/artifacts`; database giữ metadata artifact và dữ liệu run.

Khi chạy bằng Docker Compose, SQLite và artifact nằm trong volume `studio-data` tại `/data` trong container API. Volume này tách biệt với `./data` trên host và được giữ lại khi chạy `docker compose down`; `down -v` sẽ xóa volume. Ảnh lưu trực tiếp trên host không tự được đăng ký vào run trong Studio.
