# Đặc tả: Studio UI gọi API hiện có

- **Trạng thái:** Spec đã duyệt; prototype tĩnh là giai đoạn 1, kết nối API chờ người dùng duyệt giao diện
- **Ngày:** 2026-12-04
- **Mục tiêu:** Thêm giao diện web Studio vào backend FastAPI hiện tại, dùng các route đã đăng ký; không dựng lại hay giả lập hành vi backend.
- **Nguồn sự thật:** `README.md`, `RULE.md`, `src/content_pipeline/api/`, `src/content_pipeline/main.py`.

## 1. Mục tiêu người dùng

Người dùng nội bộ mở một workspace web để trao đổi với assistant, tạo run nội dung, theo dõi kết quả đã lưu, xem lịch sử và mở artifacts. Từ UI có thể gọi các hành động run/image hiện có, với trạng thái và lỗi lấy từ API.

Thành công khi người dùng có thể hoàn thành các luồng API hiện hữu từ UI mà không cần gọi Swagger/curl; tải lại trang không làm mất dữ liệu đã lưu; UI không trình bày năng lực chưa có như thể đã chạy được.

## 2. Kiến trúc và ranh giới

- Thêm frontend React + TypeScript + Vite dưới `web/`, theo hướng đã có trong `docs/04-decisions-and-open-questions.md` và plan guided-studio.
- Trong Docker, build frontend thành static assets rồi đóng gói vào image `api`; UI và FastAPI cùng phục vụ qua một published host port `9910`. Không thêm service web hoặc port public thứ hai. LiteLLM vẫn là service nội bộ hiện có.
- FastAPI phục vụ UI tại `/` và assets ở route riêng sau khi đăng ký API routers; không để frontend route bắt `/docs`, `/openapi.json`, `/health` hoặc `/studio`. API dùng same-origin; không cần Vite proxy trong đường chạy Docker.
- Trong giai đoạn mẫu đầu tiên, UI là prototype tĩnh, đánh dấu dữ liệu preview và chưa gọi API. Chỉ sau khi người dùng duyệt giao diện mới triển khai các luồng chat/run/image/API ở các task tiếp theo của plan.
- Trình duyệt không gọi LiteLLM/provider trực tiếp; không đưa `XAH_API_KEY` hoặc `LITELLM_PROXY_API_KEY` vào bundle.
- Khi giai đoạn API được duyệt, UI dựa trên response API để hiển thị trạng thái; poll run detail khi run còn `queued`/`running`; không tự khởi động lại run sau reload.
- Giữ API contract, persistence, schema và migration hiện hữu; chỉ thêm cách phục vụ static assets trong API app.

## 3. Giao diện và luồng

- **Navigation/history:** hội thoại gần đây, tạo hội thoại, lịch sử run; có thể mở lại message/run từ API.
- **Workspace chính:** timeline chat, composer gửi message, tạo run từ conversation với `client_request_id`; đồng thời cho phép tạo run độc lập qua `POST /studio/runs`. Form chọn brief và platform, phần overrides chỉ hiển thị theo field có trong response/schema hiện tại.
- **Run detail:** trạng thái, step theo thứ tự API, input/output/error an toàn, attempts và liên kết artifacts.
- **Hành động run:** chọn `automatic` (tạo run rồi coordinator chạy toàn pipeline) hoặc `manual` (run bắt đầu `ready`, nút advance gửi đúng `expected_step_id`; đây không phải automatic-run review). Resume chỉ dành cho run lỗi được backend cho phép; retry chỉ hiện cho image variant lỗi và gọi endpoint có sẵn.
- **Ảnh:** conversation image request yêu cầu upload PNG/JPEG/WEBP ≤10 MiB, prompt, mode `reference`/`edit` và request ID; chỉ gọi khi người dùng gửi. Image edit độc lập cũng cần upload ảnh/prompt/mode. Provider có thể trả 501/503 nếu không khả dụng; hiển thị lỗi API thật, không giả lập output. Artifact ảnh mở bằng đúng route theo loại artifact.
- Giao diện tiếng Việt. Trạng thái loading/empty/error/success và khả năng khôi phục được hiển thị rõ; form có label, lỗi gắn với trường, focus bàn phím nhìn thấy.

## 4. Hợp đồng API được dùng

- Run độc lập: `POST /studio/runs` nhận `brief`, `execution_mode` (`automatic` mặc định hoặc `manual`), và `platforms` hoặc `content_options`; không gửi đồng thời `platforms` và `content_options`. Với `platforms`, backend sinh profile defaults/feed targets/image variants; không có trường UI độc lập cho format/target length hoặc tuỳ biến từng ảnh trong payload rút gọn.
- Run trong conversation: `POST /studio/conversations/{conversation_id}/runs` nhận cùng run fields cộng `client_request_id` bắt buộc. Dùng ID mới cho mỗi thao tác tạo run; retry request cùng ID chỉ khi giữ nguyên payload để tận dụng idempotency. Conversation events gắn run vào timeline.
- `POST /studio/conversations/{conversation_id}/messages` nhận `{content, client_request_id?}` và gọi model chat đồng bộ; UI chỉ gửi khi người dùng submit.
- Conversation image request: multipart `image`, `prompt`, `mode` (`reference`/`edit`), `client_request_id`; file tối đa 10 MiB và xác thực định dạng ảnh. Đây là thao tác upload có thể dẫn đến provider call.
- Image edit độc lập: multipart `image`, `prompt`, `mode`; provider chưa sẵn sàng trả 501/503, lỗi provider trả 502. Chỉ trình bày lỗi thật, không giả lập output.
- Run status/step detail đọc từ `GET /studio/runs/{run_id}`; polling khi trạng thái `queued`/`running`. `POST /studio/runs/{run_id}/steps/next` chỉ cho manual; `POST .../resume` queue tiếp execution; retry route nhận `variant_id` và platform query tùy chọn.
- Conversations: list/create, messages, events và runs được đọc từ routes tương ứng; không suy luận liên kết run cũ với conversation theo timestamp.
- Artifacts: run artifacts qua `GET /studio/artifacts/{artifact_id}`; image edit artifact qua `GET /studio/image-edits/{artifact_id}`. Không ghép nhầm route; dùng `media_type` API trả về.
- Health: `GET /health`, `GET /health/llm`; không tự gọi `POST /health/llm/check` vì endpoint phát sinh provider requests.
- Pipeline/config/step-test routes được dùng chỉ nếu UI thật sự hiển thị chức năng tương ứng. Không tạo editor step config khi metadata trả fields/config schema rỗng; step-test là thao tác có thể gọi model nên chỉ chạy do người dùng chủ động yêu cầu.
- API schemas/status/error handling trong mã nguồn là thẩm quyền; spec không thay đổi payload để phù hợp một UI giả định.

## 5. Giới hạn đã xác minh
- Đã có prototype React/TypeScript trong `web/`; Docker Compose vẫn chỉ chạy `api` và `litellm`, host port `9910` hiện trỏ tới FastAPI.
- Run `automatic` được coordinator chạy toàn pipeline; run `manual` bắt đầu `ready` và chỉ tiến khi gọi endpoint advance, không có automatic-run approval pause.
- Sáu step dùng `EmptyConfig`; không trình bày cấu hình step giả. Platform run dùng profile defaults/feed targets/image variants; không có form rút gọn cho format/target length hoặc tuỳ biến ảnh.
- Provider-backed chat/run/image/edit chỉ được gọi theo thao tác submit rõ ràng; health LLM probe không tự chạy. Image endpoints cần upload; provider availability có thể trả lỗi.
- Chưa có xác thực/phân quyền theo `docs/04-decisions-and-open-questions.md`; UI không mô tả đây là hệ thống multi-user an toàn.

## 6. Ngoài phạm vi

Không thêm tính năng duyệt/edit output theo từng bước, không thêm bộ chỉnh nhiều ảnh tùy biến nếu contract chưa cung cấp, không tự đăng mạng xã hội, không lập lịch đăng, không auth/multi-user, không đổi kiến trúc triển khai ngoài việc build static UI vào image API và phục vụ cùng host port `9910`. Giai đoạn đầu dừng sau prototype để người dùng duyệt giao diện; không tự mở rộng sang chat/run/image API calls.

## 7. Kiểm thử và xác nhận

- Giai đoạn 1: frontend production build; test FastAPI phục vụ `/` và `/assets`, giữ nguyên `/docs`, `/openapi.json`, `/health` và API `/studio`; build Docker image và xác minh cùng host port `9910`.
- Giai đoạn 2, chỉ sau khi người dùng duyệt giao diện: tests cho API client contracts/error handling, history/conversations, chat/run, polling terminal state, manual advance/resume/retry, artifacts và loading/error/empty states.
- Typecheck, lint, tests và production build frontend; browser desktop/mobile, console errors, keyboard và responsive.
- Không gọi model/provider trả phí trong test hoặc browser smoke; prototype giai đoạn 1 không gọi API/provider.
