# Workflow và hợp đồng dữ liệu

## Workflow hiện có

Pipeline cố định thực thi theo thứ tự:

```text
input → normalize_brief → optimize_input → generate_posts → generate_image_prompts → generate_image
```

Brief là input đầu vào. Các bước chuẩn hóa/tạo prompt dùng adapter text; bước ảnh tạo artifact và trả tham chiếu artifact. Mỗi run lưu trạng thái và các step attempt để API trả về chi tiết.

Hai step `generate_posts` và `generate_image_prompts` chạy riêng từng platform; kết quả giữ `platform` cùng `variant_id`. Resume giữ nhánh thành công, chỉ gọi lại nhánh copy/prompt lỗi. Bước ảnh giữ artifact thành công và chỉ tạo lại variant lỗi.

## API

- `GET /studio/platforms`: danh sách profile platform an toàn.
- `GET /studio/pipeline`: mô tả pipeline và step.
- `GET /studio/pipeline/config`, `PUT /studio/pipeline/config`: đọc và lưu cấu hình pipeline.
- `POST /studio/runs`: nhận `brief` cùng `platforms`/`overrides` gọn hoặc `content_options` cũ; trả `202` cùng run ID.
- `GET /studio/runs/{run_id}`: đọc trạng thái run và kết quả riêng từng platform.
- `POST /studio/runs/{run_id}/resume`: chạy lại nhánh platform lỗi theo snapshot cũ.
- `POST /studio/step-tests`: tạo và xếp lịch run thử một step.
- `GET /studio/artifacts/{artifact_id}`: mở artifact.
- `POST /studio/runs/{run_id}/image-variants/{variant_id}/retry?platform=instagram`: retry ảnh lỗi; `platform` tùy chọn để xác nhận variant thuộc platform. Không truyền vẫn tương thích client cũ.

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

Các API đọc/lưu cấu hình có thật, nhưng cả sáu step khai báo `EmptyConfig`; hiện không có tùy chọn per-step có thể chỉnh sửa. Đây là khoảng trống triển khai còn mở, không phải tính năng đã hoàn tất.

## Định tuyến model

Hai step `normalize_brief` và `generate_image_prompts` gọi alias `content-text`; step `generate_image` gọi `content-image`. `config/litellm_config.yaml` ánh xạ hai alias tới API XAH tương thích OpenAI. Backend dùng `LITELLM_PROXY_URL` và `LITELLM_PROXY_API_KEY`; proxy đọc `XAH_API_KEY` cho upstream.
Adapter ảnh chuẩn hóa ảnh từ provider thành đúng kích thước yêu cầu trước khi lưu artifact. Khi tỷ lệ ảnh nguồn khác tỷ lệ đích, ảnh được center-crop rồi resize bằng Lanczos, không kéo méo; nội dung ở rìa có thể bị cắt.

## Run, lỗi và restart

Run mới được xếp lịch xử lý bất đồng bộ trong tiến trình. Các trạng thái step gồm `running`, `succeeded`, `failed`, `skipped` và `interrupted`. Resume áp dụng với run `failed` có step lỗi, bắt đầu lại từ step lỗi đầu tiên. Lỗi thực thi đánh dấu run là failed. Khi tiến trình khởi động, run còn ở trạng thái `queued` hoặc `running` được đổi thành `interrupted`; không có tự động chạy lại. Cơ chế này không tương đương queue bền vững.

## Persistence và artifact

SQLite mặc định là `./data/studio.db`; Alembic migrations cần được áp dụng trước khi backend khởi động. `STUDIO_DATABASE_URL` có thể chọn URL migration/runtime khác. Artifact bytes nằm dưới `data/artifacts`; database giữ metadata artifact và dữ liệu run.

Khi chạy bằng Docker Compose, SQLite và artifact nằm trong volume `studio-data` tại `/data` trong container API. Volume này tách biệt với `./data` trên host và được giữ lại khi chạy `docker compose down`; `down -v` sẽ xóa volume. Ảnh lưu trực tiếp trên host không tự được đăng ký vào run trong Studio.

## Preview không gọi model

Preview app dùng cùng factory `content_pipeline.main.create_app` cùng text/image adapters deterministic được inject, với database và artifact root riêng. Không gửi request model/provider và không cần credential thật. Migration preview:

```sh
mkdir -p data
STUDIO_DATABASE_URL=sqlite+aiosqlite:///./data/studio-preview.db uv run alembic upgrade head
```

Chạy API tại `127.0.0.1:8000`. Biến placeholder ngăn import production app cấp module kiểm tra credential; không phải API key thật:

```sh
LITELLM_PROXY_API_KEY=preview-placeholder STUDIO_DATABASE_URL=sqlite+aiosqlite:///./data/studio-preview.db uv run uvicorn tests.support.studio_preview:app --host 127.0.0.1 --port 8000
```

Chạy frontend tại `127.0.0.1:5173`:

```sh
cd web && npm run dev -- --host 127.0.0.1 --port 5173
```

Preview dùng `./data/studio-preview.db` và `./data/studio-preview-artifacts`. Đưa chuỗi `STUDIO_PREVIEW_FAIL` vào brief để step `normalize_brief` thất bại xác định; sentinel chỉ thuộc preview adapter.

## Câu hỏi còn mở

- Schema brief chi tiết và cách xử lý trường thiếu/sai.
- Tùy chọn cấu hình thực sự cho từng step.
- Metadata và thời hạn lưu artifact.
- Authentication, phân quyền và giới hạn sử dụng.
- Queue bền vững, hủy tác vụ và xử lý bất đồng bộ ngoài coordinator trong tiến trình.
