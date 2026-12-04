# Đặc tả thiết kế: Studio workbench gọn, dữ liệu cập nhật nền

- **Trạng thái:** Đặc tả cập nhật theo yêu cầu UX thân thiện và phủ API Studio; chờ người dùng duyệt
- **Ngày:** 2026-12-04
- **Phạm vi:** Tổ chức lại UI Studio, hoàn thiện các luồng gọi API hiện có và đồng bộ nền bằng polling
- **Tham chiếu:** VS Code Workbench/editor layout, chỉ mượn nguyên tắc sidebar + editor canvas + tab/panel và mật độ compact; không sao chép nhận diện, màu hoặc chi tiết giao diện

## 1. Mục tiêu người dùng

Người dùng cần workspace Studio gọn, rõ, tận dụng toàn bộ vùng trung tâm. Mọi luồng Studio có API phù hợp phải có nơi thao tác/trạng thái dễ hiểu trong UI, dùng dữ liệu backend thật; người dùng nhìn thấy cập nhật mới mà không cần tải lại trang.

Thành công khi:

- Sidebar lịch sử vẫn truy cập được; canvas trung tâm chiếm toàn bộ phần ngang còn lại, không bị giới hạn bởi một `max-width` cố định.
- Hội thoại, Pipeline, Hình ảnh là các vùng làm việc tách bạch; chỉ vùng được chọn chiếm canvas, không xếp mọi form thành một trang dài.
- Chuyển tab không làm mất bản nháp form; polling không làm mất nội dung đang gõ, lựa chọn hiện tại hoặc tạo sự kiện/tin nhắn trùng.
- Production UI dùng dữ liệu thật; mọi API Studio hướng tới người dùng có điểm truy cập, trạng thái phản hồi và xử lý lỗi rõ. Không có nút giả hoặc mockup tĩnh.
- Thay đổi từ phiên khác được đồng bộ nền theo lựa chọn polling khoảng 2,5 giây, không gọi model/provider trong nền.

## 2. Đọc giao diện và hướng thị giác

**Design Read:** Ứng dụng workspace cho người vận hành nội dung, dùng ngôn ngữ workbench sáng, gọn và có phân cấp; dials **ENERGY 1 / RHYTHM 1 / MOTION 1**.

- **Khung:** Sidebar lịch sử ở cạnh trái; canvas dạng editor chiếm phần còn lại. Bỏ giới hạn chiều rộng tối đa của canvas; giữ lề nội dung nhỏ để phân biệt vùng thao tác mà không tạo khoảng trắng thừa.
- **Điều hướng trung tâm:** Ba tab `Hội thoại`, `Pipeline`, `Hình ảnh`. Tab đang chọn là tiêu điểm duy nhất của vùng làm việc. Chi tiết run nằm trong tab Pipeline; mở run từ danh sách gần đây sẽ chuyển đến tab này.
- **Header/brand:** Không lặp logo hoặc brand ở header; dấu nhận diện và workspace name giữ ở sidebar. Nút mở sidebar trên màn nhỏ được giữ trong thanh công cụ compact, không kèm logo trùng.
- **Nội dung:** Hội thoại giữ message list, timeline gọn và composer; Pipeline giữ form tạo run và chi tiết run; Hình ảnh giữ form upload/prompt/mode. Chiều ngang canvas mở rộng, nhưng độ dài dòng văn bản hội thoại vẫn được giới hạn để dễ đọc.
- **Mật độ:** Giảm padding/gap thừa, dùng các mức spacing có thứ bậc; bề mặt phẳng, đường phân cách chỉ tại ranh giới panel/tab. Không thêm shadow, glow, gradient hoặc thẻ trang trí mới.
- **Nhận diện:** Giữ nền sáng, typography Be Vietnam Pro và màu xanh hiện có; màu trạng thái chỉ dùng cho trạng thái thật. Active tab và focus là điểm nhấn, không phủ accent lên mọi điều khiển.
- **Motion:** Chỉ hover/focus/selected feedback ngắn; không thêm chuyển động trang trí.

VS Code mô tả workbench gồm editor chính cùng primary/secondary sidebar, panel và tabs; chế độ compact giảm khoảng cách giữa và bên trong panel. Studio chỉ áp dụng nguyên tắc phân vùng đó, không tái tạo toàn bộ VS Code.

## 3. Cấu trúc và hành vi

### 3.1 Workspace shell

- Desktop: một sidebar lịch sử có chiều rộng ổn định khoảng 240 px và một vùng main `minmax(0, 1fr)` chiếm phần còn lại.
- Sidebar giữ tạo hội thoại, điều hướng Studio/run history, hội thoại gần đây, run gần đây và workspace identity; chân sidebar có trạng thái kết nối thật cùng lối mở kiểm tra chi tiết.
- Vùng main có tab strip compact và panel đang chọn. Không thêm secondary sidebar chỉ để lấp chỗ.
- Màn nhỏ: sidebar tiếp tục mở bằng drawer hiện có, có scrim, đóng bằng Escape và trả focus về nút mở. Tab strip và nội dung không tràn ngang; document cuộn tự nhiên thay vì khóa chiều cao gây che form khi bàn phím ảo mở.

### 3.2 Tab và panel

- `Hội thoại`: tiêu đề hội thoại đang chọn, message list, timeline và form gửi tin nhắn. Message list/timeline tiếp tục đọc dữ liệu từ `StudioState`.
- `Pipeline`: form brief/chế độ/platform lấy lựa chọn và mặc định từ API; danh sách/chi tiết run, pipeline metadata, cấu hình thực sự có schema và action test step. Không dựng form từ dữ liệu giả.
- `Hình ảnh`: form upload/prompt/mode, lịch sử chỉnh ảnh và preview artifact; giữ request API hiện có. Tách rõ ảnh trong hội thoại và image edit độc lập.
- Chọn run từ sidebar đặt run đó làm selected run và chuyển sang Pipeline. Tạo run mới vẫn gọi flow hiện tại và hiển thị detail trong Pipeline.
- Tab dùng control có tên truy cập được, trạng thái selected rõ, thứ tự DOM trùng thứ tự trực quan và hỗ trợ bàn phím. Đổi tab không unmount mất draft của panel khác.
- Loading, error và empty states hiện có tiếp tục được giữ; lỗi khi polling không xóa dữ liệu tốt gần nhất và phải phân biệt với lỗi submit.

### 3.3 Đồng bộ dữ liệu realtime bằng polling

Người dùng chọn polling khoảng 2,5 giây. Không thêm SSE/WebSocket hoặc endpoint backend mới.

- Khi mở app, đọc `/health`, `/health/llm`, `/studio/platforms`, `/studio/pipeline`, `/studio/pipeline/config`, danh sách conversations và runs. Tải messages/events khi chọn conversation; tải lịch sử image edits khi mở tab Hình ảnh; tải chi tiết run khi chọn run.
- Khi tab đang hiển thị, poll conversation list, run list và events của conversation đang chọn; chỉ poll run detail nếu run đang chọn còn `queued`/`running`. Không poll health, metadata, config hoặc gọi mutation.
- Messages tải đầy đủ lúc mở/chọn hội thoại. Poll events bằng `after_id`, merge event payload theo ID; theo `next_after_id` tới khi bắt kịp để không tải lại toàn bộ timeline mỗi chu kỳ.
- Dừng polling khi `document.visibilityState` là hidden; chạy lại và refresh ngay khi tab hiển thị lại.
- Dùng một chu kỳ đồng bộ có single-flight guard. Sau thao tác người dùng, refresh dữ liệu liên quan ngay; merge theo ID và giữ thứ tự API, selection, drafts và lựa chọn form.
- Khi poll lỗi, giữ dữ liệu tốt gần nhất và hiện dấu hiệu dữ liệu có thể cũ; không biến lỗi đồng bộ thành lỗi submit.
- Chỉ dùng GET API same-origin trong đồng bộ nền. Mọi POST/PUT hoặc request có thể chạy model/provider chỉ được gọi sau hành động rõ ràng của người dùng.
- `POST /messages` vẫn đồng bộ như API hiện có; polling phản ánh dữ liệu đã lưu, không stream từng token trong lúc model trả lời.

## 4. Ranh giới dữ liệu và API

- Không đổi API contract, persistence, migrations, retry semantics hoặc business logic backend; bổ sung client types/methods và UI chỉ để gọi các route đã có.
- Mỗi route dưới đây có đúng vùng UI, dữ liệu hiển thị và cách gọi. Read theo lúc mở/chọn/refresh; mutation theo submit/click rõ ràng. Danh sách có `next_offset` cần có thao tác tải thêm.

| API hiện có | Vùng UI / thời điểm gọi |
|---|---|
| `GET /health`, `GET /health/llm` | Trạng thái kết nối nhỏ ở sidebar; đọc khi khởi động và khi người dùng yêu cầu kiểm tra lại, không poll mỗi 2,5 giây. |
| `POST /health/llm/check` | Mục kiểm tra model trong trạng thái kết nối; chọn text/image rồi chủ động chạy. Báo rõ đây là request tới model/provider, không tự chạy nền. |
| `GET /studio/platforms`, `GET /studio/pipeline`, `GET /studio/pipeline/config` | Nạp danh sách platform/defaults, step metadata và config thật; dùng làm nguồn cho form Pipeline. |
| `PUT /studio/pipeline/config` | Lưu ở phần cấu hình Pipeline khi backend schema có field chỉnh sửa; chỉ hiện field được schema hỗ trợ, không thêm JSON editor tùy tiện. Registry hiện tại dùng `EmptyConfig` cho cả sáu step, nên chỉ giải thích cấu hình chưa chỉnh được; không tạo nút Save hoặc gửi PUT rỗng vô nghĩa. |
| `GET/POST /studio/conversations`, `GET /studio/conversations/{id}/messages`, `GET /studio/conversations/{id}/events`, `POST /studio/conversations/{id}/messages` | Sidebar và tab Hội thoại; tạo hội thoại, mở lịch sử, đồng bộ events và gửi message bằng thao tác rõ ràng. |
| `GET /studio/runs`, `GET /studio/runs/{id}`, `POST /studio/runs`, `POST /studio/conversations/{id}/runs`, `POST /studio/runs/{id}/steps/next`, `POST /studio/runs/{id}/resume`, `POST /studio/runs/{id}/image-variants/{variant_id}/retry` | Sidebar/ Pipeline; tạo run độc lập hoặc gắn conversation, mở/poll chi tiết, advance manual step, resume và retry variant đúng trạng thái API cho phép. |
| `POST /studio/step-tests` | Hành động test step trong Pipeline; chọn đúng step và dùng một source run hoặc input override. Chỉ chạy khi người dùng xác nhận; báo rõ có thể tạo run/provider work. |
| `POST /studio/conversations/{id}/image-requests`, `POST /studio/image-edits`, `GET /studio/image-edits`, `GET /studio/image-edits/{artifact_id}`, `GET /studio/artifacts/{artifact_id}` | Tab Hình ảnh và timeline; gửi yêu cầu, xem lịch sử/phản hồi và mở đúng artifact route theo loại. Tải lịch sử theo trang. |

- `GET /health/llm` chỉ phản ánh khả năng kết nối proxy; `POST /health/llm/check` thực sự gửi probe tới model. Không gộp hai trạng thái này hoặc tự gọi probe trong polling.
- Các action chat/run/image/test có thể phát sinh provider work; nêu rõ hành động và trạng thái pending/success/error, không tự retry mutation.
- Dùng API same-origin; không đưa credentials vào client hoặc gọi provider trực tiếp. Backend/API vẫn là nguồn sự thật; fixture chỉ được dùng trong tests.
- Registry hiện tại gán `EmptyConfig` cho cả sáu step; không có giá trị cấu hình hợp lệ để lưu qua PUT. Nếu schema backend đổi, UI sinh control từ metadata thật trước khi bật Save.

## 5. Responsive và accessibility

- Desktop canvas dùng grid với track linh hoạt `minmax(0, 1fr)` và `min-width: 0` trên vùng chứa dài; không dùng `100vw` hoặc `overflow: hidden` để che tràn.
- Breakpoint theo lúc sidebar + canvas + controls không còn fit; mobile giữ drawer và tab control trong vùng chạm usable. Nội dung thật tiếng Việt phải wrap/truncate có đường xem đầy đủ.
- Giữ semantic landmarks, labels, focus-visible, nút mobile-menu, Escape/focus return; tab keyboard navigation và `aria-selected` phải đồng bộ với panel đang hiển thị.
- Không đổi theme; kiểm tra 1440, 1024, 768, 390 và 320 CSS px, zoom 200%, bàn phím và trạng thái loading/empty/error.

## 6. Phạm vi không làm

- Không làm mockup/prototype tĩnh hoặc thêm dữ liệu mẫu vào production.
- Không thêm SSE/WebSocket, service/endpoint backend, auth/multi-user, schema/migration hoặc đổi business logic.
- Không thêm provider call tự động. Các API đã có khả năng gọi model chỉ được nối với submit/click rõ ràng và cảnh báo phù hợp; không gọi từ polling hay render.
- Không thêm drag-resize panel, layout editor, theme toggle, command palette hoặc hoạt ảnh mới.
- Không tự mở rộng tính năng chat/run/image/artifact ngoài các route và hành động hiện có được liệt kê ở phần API coverage.

## 7. Kiểm chứng và tiêu chí chấp nhận

1. Component tests xác nhận ba tab, bàn phím, giữ drafts, chọn run và trạng thái loading/empty/error; mọi route cho phép thao tác có ý nghĩa theo contract hiện tại đều có client contract và UI trigger/read path tương ứng.
2. Polling tests dùng fake timers/API fixtures xác nhận khoảng 2,5 giây, visibility, single-flight, merge theo ID và giữ selection/draft; diagnostics/provider mutations không được gọi bởi polling.
3. Client tests xác nhận URL, method, payload, pagination, error handling cho route metadata/config, conversation, run, image, health và step-test; provider được mock, không phát sinh request tính phí.
4. Browser smoke trên app Docker dùng API data thật ở desktop/mobile/zoom: luồng tạo/chọn hội thoại, run, ảnh, lịch sử/artifact và diagnostics có states rõ, không tràn ngang/console error. Không bấm action thực gọi provider trong smoke.
5. Docker build/recreate thành công; API health và frontend `/` trả 200; volume dữ liệu không bị xóa.

## 8. Căn cứ hiện trạng

- `web/src/styles.css:264-270`: main padding responsive và `.content-wrap` giới hạn `max-width: 1050px`.
- `web/src/features/studio/StudioPage.tsx:91-104`: hội thoại và ImageComposer được render theo chiều dọc; RunPanel nằm sau chúng.
- `web/src/features/studio/ConversationWorkspace.tsx:120-229`: composer chat và form tạo run cùng nằm trong panel hội thoại.
- `web/src/features/studio/useStudio.ts:101-132`: initial load conversation/run list và selected conversation.
- `web/src/features/studio/useStudio.ts:234-241`: run detail hiện poll mỗi 2,5 giây khi trạng thái queued/running.
- `web/src/api/client.ts:140-153,202-206`: list conversations, events/messages, runs và run detail dùng API same-origin; events hỗ trợ `after_id`.
- `src/content_pipeline/api/studio.py:205-237,284-321,433-549`: platform/pipeline/config, run, step, resume, retry và step-test routes.
- `src/content_pipeline/api/health.py:49-115`: health, proxy health và model probe có side effects khác nhau.
- `src/content_pipeline/api/image_edits.py:279-388`: image edit, paginated history và artifact retrieval.
- `web/src/api/client.ts:80-130,139-257`: client hiện có; `getPlatforms`/`getPipeline` chưa được dùng bởi UI, còn config, step-test, image history và health chưa có client methods.
- `src/content_pipeline/application/steps/definitions.py:22-24,82-145`: cả sáu step dùng `EmptyConfig`; step fields là input metadata, không phải config values.
- VS Code reference: [User interface](https://code.visualstudio.com/docs/getstarted/userinterface), [Custom Layout](https://code.visualstudio.com/docs/configure/custom-layout).
