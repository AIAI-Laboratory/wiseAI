# Đặc tả thiết kế: Studio workbench gọn, dữ liệu cập nhật nền

- **Trạng thái:** Bản nháp chờ người dùng duyệt spec; hướng workbench đã được duyệt trong hội thoại
- **Ngày:** 2026-12-04
- **Phạm vi:** Tổ chức lại UI Studio hiện có; dùng API và dữ liệu thật; thêm đồng bộ nền bằng polling
- **Tham chiếu:** VS Code Workbench/editor layout, chỉ mượn nguyên tắc sidebar + editor canvas + tab/panel và mật độ compact; không sao chép nhận diện, màu hoặc chi tiết giao diện

## 1. Mục tiêu người dùng

Người dùng cần một workspace Studio gọn, rõ, tận dụng toàn bộ vùng trung tâm thay vì để form và khoảng đệm làm trang dài. Luồng hội thoại, tạo pipeline/run, chỉnh ảnh và lịch sử vẫn dùng dữ liệu backend thật. Người dùng nhìn thấy cập nhật mới mà không phải tải lại trang.

Thành công khi:

- Sidebar lịch sử vẫn truy cập được; canvas trung tâm chiếm toàn bộ phần ngang còn lại, không bị giới hạn bởi một `max-width` cố định.
- Hội thoại, Pipeline, Hình ảnh là các vùng làm việc tách bạch; chỉ vùng được chọn chiếm canvas, không xếp mọi form thành một trang dài.
- Chuyển tab không làm mất bản nháp form; polling không làm mất nội dung đang gõ, lựa chọn hiện tại hoặc tạo sự kiện/tin nhắn trùng.
- Dữ liệu hiển thị lấy từ API hiện có; không dùng fixture, dữ liệu giả hoặc mockup trong bản chạy.
- Các thay đổi bên ngoài phiên hiện tại được đồng bộ nền theo lựa chọn polling khoảng 2,5 giây.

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
- Sidebar giữ tạo hội thoại, điều hướng Studio/run history, hội thoại gần đây, run gần đây và workspace identity. Các điều hướng hiện có phải dẫn đến vùng thật.
- Vùng main có tab strip compact và panel đang chọn. Không thêm secondary sidebar chỉ để lấp chỗ.
- Màn nhỏ: sidebar tiếp tục mở bằng drawer hiện có, có scrim, đóng bằng Escape và trả focus về nút mở. Tab strip và nội dung không tràn ngang; document cuộn tự nhiên thay vì khóa chiều cao gây che form khi bàn phím ảo mở.

### 3.2 Tab và panel

- `Hội thoại`: tiêu đề hội thoại đang chọn, message list, timeline và form gửi tin nhắn. Message list/timeline tiếp tục đọc dữ liệu từ `StudioState`.
- `Pipeline`: form brief/chế độ/platform và `RunPanel` cho run đang chọn. Run detail vẫn hiển thị step, lỗi, artifact và các hành động backend hiện có.
- `Hình ảnh`: `ImageComposer` giữ giới hạn file, mode, prompt, feedback và request API hiện có.
- Chọn run từ sidebar đặt run đó làm selected run và chuyển sang Pipeline. Tạo run mới vẫn gọi flow hiện tại và hiển thị detail trong Pipeline.
- Tab dùng control có tên truy cập được, trạng thái selected rõ, thứ tự DOM trùng thứ tự trực quan và hỗ trợ bàn phím. Đổi tab không unmount mất draft của panel khác.
- Loading, error và empty states hiện có tiếp tục được giữ; lỗi khi polling không xóa dữ liệu tốt gần nhất và phải phân biệt với lỗi submit.

### 3.3 Đồng bộ dữ liệu realtime bằng polling

Người dùng chọn polling khoảng 2,5 giây. Không thêm SSE/WebSocket hoặc endpoint backend mới trong thiết kế này.

- Khi trang đang hiển thị, định kỳ đọc conversation list, run list và events của hội thoại đang chọn; chỉ đọc chi tiết run khi run được chọn còn `queued`/`running`.
- Messages được tải đầy đủ khi mở/chọn hội thoại. Poll events theo `after_id`, áp dụng `event.data` theo loại và merge theo ID; xử lý các trang `next_after_id` cho tới khi bắt kịp, không tải lại toàn bộ messages/timeline mỗi chu kỳ.

- Dừng polling khi `document.visibilityState` là hidden; chạy lại và refresh ngay khi tab hiển thị lại.
- Dùng một chu kỳ đồng bộ có single-flight guard; không để chu kỳ mới chồng request cũ. Sau thao tác submit, refresh dữ liệu liên quan ngay, không chờ hết chu kỳ.
- Merge theo ID và giữ thứ tự API; giữ conversation đang chọn dù sidebar được cập nhật; giữ bản nháp và selection form khi response nền về.
- Nếu polling lỗi, giữ dữ liệu gần nhất và thông báo không gây chặn rằng dữ liệu có thể đã cũ; thao tác submit vẫn giữ trạng thái pending/error hiện tại.
- Chỉ dùng các GET API same-origin hiện có; polling không gọi model/provider, health probe hoặc route mutation.
- `POST /messages` vẫn là request đồng bộ hiện có; polling đồng bộ dữ liệu đã được lưu, không stream từng token trong lúc model đang trả lời.

## 4. Ranh giới dữ liệu và API

- Giữ các contracts hiện có trong `web/src/api/client.ts` và FastAPI; không đổi payload, status, persistence, migrations hoặc retry semantics.
- Dùng list conversations/messages/events/runs, `GET /studio/runs/{run_id}` và các action hiện có. Events lấy theo `after_id` nếu server trả `next_after_id`.
- Không đưa credentials vào client; không gọi LiteLLM/provider trực tiếp.
- Không đổi nguồn sự thật dữ liệu: backend persistence/API; component test có thể dùng fixtures riêng nhưng production browser kiểm tra bằng dữ liệu API đang phục vụ.

## 5. Responsive và accessibility

- Desktop canvas dùng grid với track linh hoạt `minmax(0, 1fr)` và `min-width: 0` trên vùng chứa dài; không dùng `100vw` hoặc `overflow: hidden` để che tràn.
- Breakpoint theo lúc sidebar + canvas + controls không còn fit; mobile giữ drawer và tab control trong vùng chạm usable. Nội dung thật tiếng Việt phải wrap/truncate có đường xem đầy đủ.
- Giữ semantic landmarks, labels, focus-visible, nút mobile-menu, Escape/focus return; tab keyboard navigation và `aria-selected` phải đồng bộ với panel đang hiển thị.
- Không đổi theme; kiểm tra 1440, 1024, 768, 390 và 320 CSS px, zoom 200%, bàn phím và trạng thái loading/empty/error.

## 6. Phạm vi không làm

- Không làm mockup/prototype tĩnh hoặc thêm dữ liệu mẫu vào production.
- Không thêm SSE/WebSocket, service mới, endpoint backend, auth/multi-user, database schema/migration, provider call hoặc đổi business logic.
- Không thêm tính năng drag-resize panel, layout editor, theme toggle, command palette hay hoạt ảnh mới.
- Không đổi tính năng chat/run/image/artifact ngoài việc đặt chúng vào các panel workbench và cập nhật dữ liệu GET nền.

## 7. Kiểm chứng và tiêu chí chấp nhận

1. Component tests xác nhận ba tab mở đúng panel, tab keyboard hoạt động, chuyển tab giữ draft, chọn run từ sidebar mở Pipeline và giữ run đúng ID.
2. Polling tests dùng fake timers/API fixtures xác nhận chu kỳ khoảng 2,5 giây chỉ chạy khi tab visible, tiếp tục ngay khi visible lại, không chồng request/nhân đôi IDs, giữ selection/draft và phản ánh events mới.
3. Existing API client tests và Studio tests tiếp tục pass; typecheck/build frontend pass.
4. Browser smoke trên app Docker đang chạy với API data thật: desktop/mobile/zoom, tab navigation, tạo/chọn hội thoại, mở run, forms, không có tràn ngang hoặc console error.
5. Docker build/recreate thành công; API health và frontend `/` trả 200; volume dữ liệu không bị xóa.

## 8. Căn cứ hiện trạng

- `web/src/styles.css:264-270`: main padding responsive và `.content-wrap` giới hạn `max-width: 1050px`.
- `web/src/features/studio/StudioPage.tsx:91-104`: hội thoại và ImageComposer được render theo chiều dọc; RunPanel nằm sau chúng.
- `web/src/features/studio/ConversationWorkspace.tsx:120-229`: composer chat và form tạo run cùng nằm trong panel hội thoại.
- `web/src/features/studio/useStudio.ts:101-132`: initial load conversation/run list và selected conversation.
- `web/src/features/studio/useStudio.ts:234-241`: run detail hiện poll mỗi 2,5 giây khi trạng thái queued/running.
- `web/src/api/client.ts:140-153,202-206`: list conversations, events/messages, runs và run detail dùng API same-origin; events hỗ trợ `after_id`.
- VS Code reference: [User interface](https://code.visualstudio.com/docs/getstarted/userinterface), [Custom Layout](https://code.visualstudio.com/docs/configure/custom-layout).
