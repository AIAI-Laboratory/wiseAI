# Kế hoạch triển khai Studio bằng Docker Compose

**Mục tiêu:** Một lệnh khởi động Studio nội bộ gồm giao diện, API và LiteLLM Proxy; dữ liệu run và ảnh tồn tại qua lần khởi động lại, test được model thật từ UI.

**Cơ sở:** `docs/superpowers/plans/2026-12-01-guided-studio.md`, `docs/02-system-architecture.md`, `docs/03-workflow-and-data-contracts.md`.

## Phạm vi và nguyên tắc

- Giữ Python/FastAPI modular monolith, React/TypeScript và pipeline cố định; không thêm workflow builder, database server, Redis hoặc worker.
- LiteLLM Proxy tiếp tục đọc `config/litellm_config.yaml` và cung cấp alias `content-text`, `content-image`. Model provider là dịch vụ bên ngoài, không chạy trong Docker.
- Nhắm tới máy local một người dùng, không tuyên bố sẵn sàng cho production hoặc mạng công cộng. Chỉ publish UI trên loopback.
- Dùng `uv.lock` và `web/package-lock.json` để cài dependency xác định; pin phiên bản image và LiteLLM tương thích sau khi xác minh. Không chọn `latest`.
- Không đưa `.env`, key, database, ảnh, `.venv`, `node_modules` hay build output của máy vào build context hoặc image. Key chỉ cấp lúc chạy, đúng service cần dùng; không ghi ra browser hoặc log.
- Không xóa, ghi đè hay tự động nhập dữ liệu trong `data/` hiện tại. Không dùng `docker compose down -v`, prune hoặc xóa volume nếu chưa được người dùng cho phép.
- Chạy đúng một instance API: SQLite và coordinator trong tiến trình chưa phải thiết kế cho nhiều replica. Restart có thể đánh dấu run đang chạy là interrupted.
- Mặc định test tự động không gọi model tính phí. Live smoke chỉ thực hiện theo phê duyệt và báo số request.

## Kiến trúc đề xuất

```mermaid
flowchart LR
    Browser[Browser localhost] --> Web[Web: static React + reverse proxy]
    Web -->|/studio| API[API: FastAPI]
    API -->|private network| Proxy[LiteLLM Proxy]
    Proxy --> XAH[XAH API]
    API --> Data[(Docker named volume: SQLite + artifacts)]
```

- `web`: build React bằng Node, chỉ chạy web server static/reverse proxy ở runtime; `/studio` chuyển đến `api:8000`, không dùng Vite dev server trong runtime. Chỉ cổng này publish ra `127.0.0.1`; chọn cổng host không xung đột và ghi rõ trong README.
- `api`: Python slim, dependency runtime cài bằng uv; thực hiện Alembic migration trước khi khởi động một Uvicorn worker. Database và artifact root cùng nằm trong volume `/data`; đặt `STUDIO_DATABASE_URL` và `STUDIO_ARTIFACT_ROOT` trỏ vào đó. Sử dụng `LITELLM_PROXY_URL=http://litellm:4000/v1` sau khi xác nhận tương thích SDK/base URL hiện hành.
- `litellm`: image LiteLLM Proxy có phiên bản được pin, mount `config/litellm_config.yaml` chỉ đọc; không publish cổng ra host. Chỉ service này nhận `XAH_API_KEY`; API và proxy nhận cùng `LITELLM_PROXY_API_KEY`. Xác minh endpoint health và command của image đã chọn trước khi cấu hình.
- Dữ liệu Docker dùng named volume riêng: không tự xuất hiện trong `./data`; file PNG thử trước đây vẫn nằm tại `data/artifacts` trên host và không tự trở thành run trong Studio. Hướng dẫn xem/download artifact qua UI, và phương án backup/export volume. Không đồng bộ hai nơi ngầm định.
- `depends_on` dựa trên healthcheck khi service phụ thuộc phải sẵn sàng; healthcheck không gửi request model. Web phản hồi lỗi rõ khi API không khả dụng, không che lỗi migration/proxy. Compose đợi healthcheck theo [Docker Docs](https://docs.docker.com/compose/how-tos/startup-order/); volume là dữ liệu tách vòng đời container theo [Docker Docs](https://docs.docker.com/engine/storage/volumes/).

## File dự kiến

| File | Thay đổi |
|---|---|
| `.dockerignore` | Loại dữ liệu, secrets, dependency và output trên host khỏi context. |
| `Dockerfile` | Multi-stage build backend Python và frontend Node; runtime không root, chỉ chứa thứ cần chạy. Có thể tách Dockerfile theo service nếu việc này làm build rõ ràng hơn. |
| `compose.yaml` | Khai báo `web`, `api`, `litellm`, named volume, môi trường tối thiểu, healthcheck và cổng loopback. |
| `docker/` | Cấu hình reverse proxy và script startup migration nếu cần; không chứa secrets. |
| `.env.example` | Ghi rõ biến bắt buộc, không ghi key thật. |
| `README.md`, `docs/02-system-architecture.md`, `docs/03-workflow-and-data-contracts.md` | Lệnh khởi động, lưu trữ, hạn chế, chẩn đoán và cách test ảnh. |
| `tests/` | Chỉ bổ sung test khi cần để bảo vệ hành vi mới của startup hoặc artifact; không test nội dung Dockerfile bằng cách so chuỗi. |

## Thứ tự triển khai và nghiệm thu

### 1. Chuẩn bị build và runtime

1. Xác minh Docker Engine/Compose, phiên bản LiteLLM và image tương thích hiện có; ghi lại các phiên bản lựa chọn. Kiểm tra phiên bản Node đáp ứng `web/package.json` và lockfile.
2. Tạo `.dockerignore`, Dockerfile multi-stage; cài backend từ `uv.lock` không kèm dev dependencies, build frontend từ `web/package-lock.json`. Tạo user runtime không root, bảo đảm volume mới ghi được mà không thay đổi quyền file host hiện hữu.
3. Build từng image; đo image size và RAM khi chạy bằng Docker, báo số đo thực tế thay vì đặt ngưỡng chưa có căn cứ. Không thêm Nginx/Node runtime vào backend nếu web có runtime riêng.

**Đạt:** image build được; dependency và frontend build không dựa vào `.venv` hay `node_modules` trên host; inspect user và build context xác nhận không đóng gói secrets hoặc dữ liệu người dùng.

### 2. Nối Compose và persistence

1. Tạo `compose.yaml` với ba service, config proxy read-only, biến môi trường theo đúng service, một named volume dữ liệu và cổng UI trên `127.0.0.1`. Không publish cổng API/proxy.
2. Tạo startup API chạy `alembic upgrade head` trước Uvicorn; nếu migration lỗi, container thoát và không đánh dấu healthy. Chạy migration lại trên volume đã khởi tạo phải an toàn.
3. Cấu hình healthchecks không gọi upstream và thứ tự sẵn sàng. Xác minh địa chỉ `/v1` của proxy bằng request thực tế, không giả định localhost trong container là host.
4. Xử lý lỗi thiếu key hoặc volume không ghi được bằng thông báo rõ ràng; không in key. Kiểm tra trường hợp proxy chưa sẵn sàng và API khởi động lại.

**Đạt:** `docker compose config --quiet` thành công; `docker compose up --build -d` khởi động stack trên môi trường đã cấu hình; UI và API truy cập qua web, migration tạo schema, volume mới có thể ghi bởi user runtime. Không yêu cầu cài Python/Node/LiteLLM trên host.

### 3. Smoke test UI và model

1. Mở UI thật trong browser; kiểm tra pipeline tải được, step `generate_image` chọn được, trạng thái chạy/lỗi hiển thị và trình duyệt không nhận keys.
2. Test độc lập, deterministic và không tốn phí cho routing, trạng thái lỗi, lưu/đọc artifact; dùng provider giả chỉ trong test, không đưa fallback giả vào runtime.
3. Nếu được duyệt live smoke, gửi **một** request `generate_image` qua UI với `prompt`, `size: 1024x1024`, `n: 1`; ghi trạng thái, kích thước file tải về và thông tin artifact. Xác nhận ảnh hiển thị và file là PNG 1024×1024. Nếu provider lỗi, báo lỗi thực; không tự retry gây thêm phí.
4. Restart stack, tra cứu lại run bằng ID và mở artifact để chứng minh dữ liệu còn nguyên. Kiểm tra cả SQLite lẫn artifact thực, không chỉ healthcheck. Xác nhận run đang chạy khi API restart có trạng thái interrupted theo contract hiện tại.

**Đạt:** UI hoạt động qua đúng một địa chỉ localhost; artifact thuộc run, tải và giải mã được; restart không làm mất run/ảnh. Kết quả deterministic và live được báo riêng.

### 4. Bàn giao vận hành

1. Cập nhật README: chuẩn bị `.env` không ghi đè file đang có, lệnh `docker compose up --build -d`, địa chỉ UI, xem logs/status, restart, stop, chạy migration, backup/export volume và xử lý lỗi cổng/key.
2. Ghi rõ `docker compose down` không chủ ý xóa volume; cảnh báo lệnh có `-v` sẽ xóa dữ liệu. Nêu volume Docker tách biệt khỏi `./data` trên host và file ảnh test trước đó không tự xuất hiện trong UI.
3. Ghi rõ phiên bản image, image size/RAM đã đo, kiểm tra đã chạy, những gì chưa test; giữ nguyên các lỗi lint ngoài phạm vi nếu còn.

**Đạt:** người dùng làm theo README trên máy đã có Docker và `.env` hợp lệ, khởi động được UI và xem ảnh từ run mà không cần thao tác nội bộ container.

## Rủi ro và giới hạn

- Cổng UI đã bị chiếm: báo rõ và hỗ trợ cấu hình cổng host; không dừng service khác.
- Cấu hình/model provider lỗi, hết quota, timeout: run thất bại có thông báo; health của container không chứng minh model hoạt động.
- SQLite/volume lỗi quyền hoặc migration thất bại: API không được báo healthy; giữ dữ liệu hiện có, không tự xóa/tạo lại.
- API không có xác thực người dùng và key được cấp qua môi trường container: chỉ dùng nội bộ trên máy tin cậy; Docker environment có thể được người có quyền quản trị Docker kiểm tra.
- Kết quả crop ảnh có thể mất nội dung ở rìa khi tỷ lệ provider khác 1:1. Chưa thêm lựa chọn crop/pad trong phạm vi này.
- Docker image nhẹ hơn hay nặng hơn cách chạy local, kích thước và tốc độ thực tế: chỉ kết luận sau khi build và đo.
