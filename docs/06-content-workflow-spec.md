# Đặc tả quy trình nội dung

Trạng thái: Đã có mã prototype, nhưng ứng dụng chưa đăng ký router quy trình

Phạm vi: Quy trình tạo bài đăng và ảnh mạng xã hội có research; hướng mở rộng để nhận folder đang được nghiên cứu

Trạng thái triển khai: API cung cấp riêng các công cụ Hỏi đáp, Tìm kiếm, Nghiên cứu và Tạo ảnh. Kho mã cũng có router lượt chạy nội dung và biểu mẫu Studio, nhưng `create_app()` chưa đăng ký router. Vì vậy, Studio chưa thể xử lý trọn vẹn request.

## 1. Bài toán

Bài toán là chuyển bộ nội dung thô cùng tài nguyên thương hiệu/sản phẩm do người dùng chuẩn bị thành gói nội dung mạng xã hội có cấu trúc và có thể xem lại. Hệ thống hỗ trợ sắp xếp, nghiên cứu, soạn bản nháp và chuẩn bị tài nguyên dựa trên những đầu vào này. Hệ thống không tự suy ra cả chiến dịch từ một URL hoặc hứa tạo ra kết quả hoàn chỉnh, sẵn sàng đăng mà không cần người dùng cung cấp thông tin và duyệt lại.

Người dùng chịu trách nhiệm cung cấp bối cảnh cơ bản và tài liệu nguồn. Hệ thống phải giữ nguyên brief, phân biệt dữ kiện người dùng cung cấp với bằng chứng research và nội dung AI tạo, theo dõi nguồn gốc ảnh và thông báo rõ các thao tác gọi nhà cung cấp. Hệ thống không đăng nội dung lên nền tảng mạng xã hội.

## 2. Đầu vào và đầu ra

### Đầu vào

Mỗi lượt xử lý bắt đầu từ bộ tài nguyên đã chuẩn bị. Brief bắt buộc nêu nhiệm vụ, đối tượng, nền tảng hoặc vị trí hiển thị, ngôn ngữ, mục tiêu và các giới hạn đã biết. Người dùng cung cấp các tài liệu thô hiện có:

- Bản nháp bài đăng, ghi chú, thông điệp chính, thông tin sản phẩm đã duyệt, claim bị cấm và lời kêu gọi hành động.
- Ảnh sản phẩm và hình minh họa hiện có, kèm ghi chú tệp nào được phép dùng và có được chỉnh sửa hay không.
- Hướng dẫn thương hiệu, nội dung đã duyệt, ảnh bao bì, ảnh tham khảo và tài liệu liên quan khác.
- Câu hỏi cần research và nguồn ưu tiên/đã duyệt nếu có.

Giao diện nên cho phép chọn folder để tải lên. Việc chọn folder chỉ cung cấp các tệp người dùng đã chọn, không cấp quyền truy cập những tệp khác trên thiết bị. Cần chốt định dạng hỗ trợ và giới hạn dung lượng trước khi triển khai.

### Đầu ra

Lượt xử lý tạo ra gói nội dung được lưu để người dùng xem lại, không tự động đăng bài:

- Danh mục đầu vào, kết quả trích xuất và trạng thái xử lý từng tệp.
- Brief có cấu trúc cùng manifest tài nguyên/asset đã sắp xếp và ghi nguồn gốc.
- Ghi chú research và danh sách nguồn, tách biệt với dữ kiện người dùng cung cấp và nội dung do AI tạo.
- Kế hoạch sáng tạo theo nền tảng, bản nháp, claim cần bằng chứng hoặc cần duyệt, cùng ý tưởng/prompt ảnh nếu có.
- Tài nguyên được tạo theo yêu cầu, tách riêng khỏi tệp gốc do người dùng cung cấp.
- Báo cáo kiểm tra theo nền tảng và yêu cầu nội dung đã chọn; ghi rõ mục nào chưa thể xác minh.
- Tóm tắt cuối cùng về đầu vào còn thiếu, claim thiếu căn cứ, lỗi xử lý và các bước kiểm tra chưa thực hiện.

Người dùng xem lại thông tin đã trích xuất, xác nhận tài liệu sẽ dùng và duyệt kế hoạch sáng tạo trước khi tạo nội dung nếu bước đó cần thiết. Hệ thống không xem việc tạo nội dung thành công là xác nhận về tính chính xác, pháp lý, thương hiệu hoặc tuân thủ nền tảng.

### Các bước xử lý

1. **Chuẩn bị và kiểm tra:** thu thập brief cùng tài liệu thô cần thiết; từ chối brief chưa đủ trước khi gọi dịch vụ có tính phí.
2. **Kiểm kê và trích xuất:** kiểm tra từng tệp đã chọn, lưu đường dẫn tương đối của folder dưới dạng metadata chứ không dùng làm đường dẫn lưu tệp; báo rõ tệp không hỗ trợ, hỏng, trùng hoặc bị từ chối.
3. **Xác nhận tài liệu nguồn:** cho người dùng xem văn bản trích xuất, mô tả/phân loại ảnh và vai trò của từng tài nguyên. Cần người dùng xác nhận trước khi xem nội dung trích xuất là thông tin sản phẩm đã duyệt.
4. **Research:** trả lời câu hỏi được yêu cầu, lưu thông tin nguồn và tách trích đoạn web khỏi dữ kiện người dùng đã duyệt.
5. **Lập kế hoạch:** chuẩn bị góc tiếp cận theo nền tảng, cấu trúc nội dung, ý tưởng hình ảnh và claim cần xem lại. Hỏi người dùng bổ sung đầu vào còn thiếu hoặc duyệt kế hoạch.
6. **Tạo và xem lại:** chỉ tạo nội dung hoặc ảnh được yêu cầu. Tách asset AI tạo khỏi ảnh sản phẩm và hình minh họa người dùng cung cấp; trả về gói để con người xem lại.

Đây là định hướng sản phẩm được yêu cầu, chưa phải hợp đồng API cuối cùng. Mã hiện tại không nhận folder, trích xuất tài liệu, phân tích ảnh tải lên bằng model thị giác hoặc chỉnh sửa ảnh tham chiếu. Các quyết định về định dạng tệp, giới hạn folder/tệp, nhà cung cấp phân tích ảnh, chia sẻ dữ liệu ra bên ngoài, thời hạn lưu giữ, yêu cầu nền tảng có thể đo lường và phạm vi chỉnh sửa/ghép ảnh vẫn chưa được chốt.

## 3. Trạng thái triển khai hiện tại

API cung cấp riêng các công cụ Hỏi đáp, Tìm kiếm web, Tổng hợp nghiên cứu và Tạo ảnh. Mã quy trình nội dung vẫn tách biệt và chưa được mount thành route API.

`POST /api/v1/images` nhận prompt và trả URL từ nhà cung cấp và/hoặc dữ liệu base64. Endpoint không nhận ảnh tham chiếu hoặc chỉnh sửa ảnh. Quy trình nội dung chỉ dùng prompt tạo ảnh, không gửi ảnh tải lên tới nhà cung cấp ảnh. `POST /api/v1/search` trả trích đoạn, không tải toàn bộ trang. Không endpoint nào đăng hoặc lên lịch đăng nội dung mạng xã hội.

Chỉ chạy API cục bộ trên loopback. API chưa có xác thực hoặc giới hạn tần suất. Lời gọi nhà cung cấp có thể gửi prompt ra ngoài và phát sinh phí.

## 4. Mục tiêu và ngoài phạm vi

### Mục tiêu

- Yêu cầu brief đã chuẩn bị và tài liệu nguồn liên quan trước khi tạo nội dung.
- Hỗ trợ người dùng sắp xếp dữ kiện và asset; giữ kết quả tìm kiếm ở trạng thái trích đoạn tham khảo chưa xác minh cho đến khi được xem lại.
- Tách trích xuất, research, lập kế hoạch và tạo nội dung thành các bước riêng, có điểm kiểm tra.
- Tạo bản nháp theo nền tảng và ảnh được yêu cầu, sau đó lưu thành gói có thể truy nguồn.
- Giữ lại kết quả đã hoàn tất nếu bước tạo sau đó thất bại; hiện chưa có tự động thử lại.

### Ngoài phạm vi phiên bản đầu

- Đăng bài, lên lịch hoặc truy cập tài khoản mạng xã hội.
- Tạo chiến dịch hoàn chỉnh đã duyệt chỉ từ một URL hoặc prompt thiếu thông tin.
- Tự đưa ra claim về lợi ích y tế hoặc tuân thủ pháp luật.
- Dùng lại ảnh trên web khi chưa ghi nhận căn cứ sử dụng.
- Chỉnh sửa ảnh sản phẩm thật hoặc ảnh người dùng; API tạo ảnh hiện chỉ nhận prompt, không nhận ảnh tham chiếu tải lên.
- Triển khai công khai API cục bộ hiện chưa có xác thực.

## 5. Mô hình dữ liệu đề xuất

Các cấu trúc dưới đây là đề xuất cho phiên bản sau. Cần chốt các quyết định còn mở ở Mục 13 trước khi xem chúng là hợp đồng API chính thức.

### 5.1 Brief nội dung

Brief cần có đủ thông tin để hệ thống không tự bịa thương hiệu, claim, nền tảng hoặc hướng sáng tạo. Các trường đề xuất:

```json
{
  "product_name": "Vitamin C Amway",
  "market": "",
  "objective": "",
  "platforms": [],
  "post_type": "single_image",
  "audience": "",
  "language": "",
  "tone": [],
  "key_points": [],
  "claims_to_avoid": [],
  "call_to_action": "",
  "source_urls": [],
  "asset_ids": []
}
```

Ví dụ chỉ nhằm minh họa, không phải claim đã được duyệt về sản phẩm được nêu. Tại ranh giới API, cần kiểm tra trường bắt buộc, nền tảng được phép, độ dài và trường không xác định. Schema cuối cùng phải quy định trường nào bắt buộc, tùy chọn hoặc lấy từ hồ sơ thương hiệu.

### 5.2 Lượt xử lý nội dung

Lượt xử lý là đơn vị lưu bền vững cho một tác vụ nội dung đã chuẩn bị. Lượt xử lý có ID do máy chủ tạo, trạng thái, mốc thời gian, brief đã kiểm tra, danh mục đầu vào, kết quả đã lưu, lỗi và tham chiếu tới các tệp. Các điểm lưu giúp giữ kết quả đã được người dùng xem và hỗ trợ khôi phục khi một phần thất bại. Prototype hiện lưu trạng thái các giai đoạn nội bộ; hợp đồng công khai sau này phải quy định người dùng có thể xem và duyệt những gì.

Các trạng thái lượt chạy đã có trong prototype: `intake_running`, `intake_completed`, `planning_running`, `plan_ready`, `generation_running`, `partially_completed`, `completed` và `failed`. Trạng thái trung gian được lưu nội bộ, không nằm trong response công khai. Chưa có thao tác hủy, thử lại hoặc tiếp tục.

### 5.3 Bản ghi nguồn và asset

Mỗi nguồn được lấy cần ghi URL, tiêu đề, đơn vị xuất bản, thời điểm lấy, trích đoạn liên quan hoặc tham chiếu nội dung, cùng claim nào dựa trên nguồn đó. Mỗi asset cần có ID do hệ thống tạo, loại media, dung lượng, mã băm nội dung, nguồn gốc (`user_upload`, `web_source` hoặc `generated`), URL nguồn nếu có, trạng thái quyền sử dụng và lượt chạy sở hữu.

Không dùng tên tệp hoặc URL do client gửi làm đường dẫn hệ thống tệp. Tách tệp gốc tải lên khỏi asset dẫn xuất. Kết quả tìm kiếm hoặc ảnh truy cập công khai không chứng minh được quyền đăng lại.

## 6. Tổng quan quy trình

| Giai đoạn | Mục đích | Đầu ra cần có | Điểm xác nhận của người dùng |
| --- | --- | --- | --- |
| Tiếp nhận và thu thập tài nguyên | Kiểm tra brief, kiểm kê tài nguyên đã chuẩn bị, trích xuất nội dung được hỗ trợ và thực hiện research được yêu cầu. | Brief đã chuẩn hóa, báo cáo trích xuất, bản ghi nguồn và manifest asset. | Người dùng xác nhận nội dung trích xuất và asset được chọn. |
| Chuẩn bị sáng tạo | Lập kế hoạch theo nền tảng từ tài liệu và research đã xác nhận. | Kế hoạch sáng tạo, cấu trúc bản nháp, claim cần xem lại và rủi ro chưa giải quyết. | Người dùng xem hoặc sửa kế hoạch trước khi tạo nội dung. |
| Tạo và bàn giao | Chỉ tạo nội dung/ảnh được yêu cầu rồi lưu thành gói có thể truy nguồn. | Bản nháp, tệp ảnh được yêu cầu hoặc tham chiếu từ nhà cung cấp, và tóm tắt kiểm tra. | Người dùng xem gói kết quả; tạo xong không đồng nghĩa với duyệt đăng. |

Hiện không có route quy trình nội dung nào được cung cấp. Tìm kiếm, Nghiên cứu và Tạo ảnh vẫn có thể gọi riêng.

## 7. Tiếp nhận, research và tài nguyên

### Đầu vào

- Brief bắt buộc mô tả tác vụ và nền tảng đầu ra được yêu cầu.
- Nội dung bài đăng thô, ghi chú, thông tin sản phẩm và câu hỏi research do người dùng chuẩn bị.
- Folder hoặc tệp được chọn, có thể chứa ảnh sản phẩm, hình minh họa, hướng dẫn thương hiệu, nội dung đã duyệt, ảnh bao bì và tài liệu hỗ trợ khác.
- URL nguồn ưu tiên nếu có. URL được ghi nhận nhưng không tải nội dung, trừ khi có bộ tải riêng đã được rà soát.

### Yêu cầu xử lý

1. Kiểm tra và chuẩn hóa brief. Không tự suy ra nhận diện thương hiệu hoặc claim sản phẩm còn thiếu từ tài nguyên của WiseAI.
2. Research thông tin sản phẩm theo chính sách nguồn đã duyệt. Lưu riêng dữ kiện, trích đoạn nguồn và ngôn ngữ marketing do AI tạo.
3. Với sản phẩm liên quan sức khỏe, ghi chính xác nguồn hỗ trợ cho từng claim về sức khỏe hoặc dinh dưỡng. Không tự thêm claim về điều trị, phòng bệnh, liều lượng, độ an toàn hoặc hiệu quả. Việc duyệt claim theo từng thị trường cần quyết định từ bộ phận sản phẩm/pháp lý.
4. Xem kết quả tìm kiếm và nội dung trang đã tải là dữ liệu không đáng tin cậy, tuyệt đối không xem là chỉ dẫn cho agent hoặc quy trình.
5. Chỉ tải tài nguyên bên ngoài qua bộ tải chuyên biệt có giới hạn. Chặn SSRF ngay tại kết nối: bắt buộc HTTPS và chính sách nguồn, từ chối địa chỉ IPv4/IPv6 loopback, private, link-local hoặc reserved, tắt chuyển hướng hoặc kiểm tra lại từng redirect, đồng thời bảo đảm kết nối tới đúng địa chỉ đã xác thực. Giới hạn kích thước response, loại nội dung, thời gian chờ và giải mã nội dung.
6. Kiểm tra tệp tải lên dựa trên nội dung thật, không dựa vào tên tệp hoặc MIME do client khai báo. Giới hạn byte, pixel và định dạng; dùng tên lưu do hệ thống tạo và giữ tệp trong thư mục được phép của lượt chạy. Xóa metadata nếu không cần thiết.
7. Ghi quyền sử dụng và nguồn gốc của từng ảnh. Nếu quyền dùng lại chưa rõ, chỉ giữ làm ảnh tham khảo, không đưa vào sản phẩm bàn giao.
8. Nếu không tìm được nguồn dùng được hoặc các nguồn mâu thuẫn, hãy ghi nhận và không trình bày claim thiếu căn cứ như sự thật. Tạm dừng để hỏi người dùng hoặc đánh dấu claim cần loại bỏ/xem lại.
9. Lưu checkpoint nội bộ cùng nguồn và asset để lỗi ở bước sau không làm mất dữ liệu đã thu thập.

### Đầu ra

- `normalized-brief.json`
- `facts.json` (hiện đang rỗng; trích đoạn chưa được chuyển thành dữ kiện đã xác minh)
- `sources.json`, gồm thời điểm lấy và trạng thái nguồn; URL do người dùng cung cấp được đánh dấu `not_fetched`
- `assets/` chỉ chứa tệp tải lên đã kiểm tra; metadata có thể vẫn còn
- `asset-manifest.json`, gồm nguồn gốc, mã băm, thông tin media và trạng thái quyền sử dụng
- `run-manifest.json` có trạng thái, mốc thời gian, hạn lưu, đường dẫn artifact và cảnh báo

API hiện không gọi phần triển khai quy trình này. Test nội bộ về hành vi và lưu dữ liệu không có nghĩa là route công khai đã khả dụng.

### Tiêu chí nghiệm thu

- Brief không hợp lệ hoặc thiếu trường phải trả lỗi kiểm tra theo từng trường và không gọi nhà cung cấp.
- Mỗi claim sản phẩm quan trọng trong bảng dữ kiện phải dẫn tới nguồn; claim không có căn cứ phải bị bỏ hoặc đánh dấu cần xem lại.
- Tải URL không thể truy cập dịch vụ mạng nội bộ/cục bộ, đi theo redirect chưa kiểm tra hoặc vượt giới hạn cấu hình.
- Tệp tải lên không hợp lệ, quá lớn hoặc không hỗ trợ phải bị từ chối mà không để lại tệp dở dang.
- Tệp được lưu dưới đường dẫn lượt chạy do máy chủ tạo; tên tệp tải lên không thể thoát khỏi thư mục này.
- Không đưa ảnh web chưa có giấy phép hoặc chưa rõ quyền sử dụng vào danh sách tài nguyên được dùng lại.
- Lượt chạy lưu đủ nguồn gốc để giải thích xuất xứ của từng dữ kiện và asset.
- Trường hợp không có nguồn hoặc nguồn mâu thuẫn phải hiện trong kết quả lưu và không biến thành claim sản phẩm thiếu căn cứ.

## 8. Chuẩn bị nội dung sáng tạo

### Đầu vào

- Brief đã kiểm tra, bảng dữ kiện, nguồn và manifest asset từ bước trước.
- Hướng dẫn thương hiệu và yêu cầu nền tảng nếu người dùng cung cấp.

### Yêu cầu xử lý

1. Tạo góc nội dung và ý tưởng ảnh riêng cho từng nền tảng hoặc từng slide carousel được yêu cầu.
2. Tách caption, lời kêu gọi hành động, chữ đặt trên ảnh, claim thực tế và prompt ảnh thành các trường riêng.
3. Giữ chính xác tên sản phẩm, câu chữ bắt buộc và claim bị cấm theo yêu cầu. Không yêu cầu model ảnh vẽ logo, chữ trên bao bì hoặc đoạn văn dài chính xác.
4. Khi cần xuất đúng kích thước, xác minh thông số hiện hành từ tài liệu chính thức của nền tảng; lưu nguồn và ngày xác minh. Không xem kích thước nhớ được là đã xác minh.
5. Ghi rõ mỗi hình ảnh là ảnh AI tạo, ảnh gốc do người dùng cung cấp, đề xuất chỉnh sửa hay ảnh ghép hậu kỳ. Không tuyên bố đã chỉnh ảnh hoặc giữ đúng ảnh tham chiếu nếu công cụ không hỗ trợ và kết quả chưa được kiểm tra.
6. Chỉ gọi model văn bản ở giai đoạn người dùng yêu cầu. Hiện chưa có dự toán hoặc giới hạn chi phí.
7. Giữ nguyên tên nền tảng do caller cung cấp; prototype chưa có danh sách nền tảng cho phép hoặc quy cách xuất đã xác minh. Ghi đầu vào sáng tạo còn thiếu thành rủi ro chưa giải quyết.
8. Lưu kế hoạch và chờ người dùng yêu cầu rõ ràng trước khi tạo nội dung.

### Đầu ra

- `creative-plan.json`, gồm góc nội dung theo nền tảng, dàn ý, CTA, ý tưởng ảnh, prompt, claim cần xem lại và rủi ro chưa giải quyết; quy cách xuất chưa được xác minh
- Bản xem trước dễ đọc của kế hoạch cho người dùng
- Danh sách rõ ràng các quyết định còn thiếu về thương hiệu, quyền sử dụng, nguồn hoặc nền tảng

### Tiêu chí nghiệm thu

- Mỗi nền tảng được yêu cầu có vai trò riêng; prototype chưa lập kế hoạch tới cấp slide.
- Claim thực tế dự kiến phải nằm trong `claims_for_review`; copy được tạo vẫn cần người kiểm tra dữ kiện vì lượt chạy chưa có dữ kiện đã xác minh.
- Kế hoạch không tự bịa hướng dẫn thương hiệu; phần còn thiếu phải được ghi thành rủi ro chưa giải quyết.
- Tách prompt khỏi chữ cần đặt chính xác lên ảnh để công cụ hậu kỳ có thể dàn chữ.
- Yêu cầu xuất chính xác phải có nguồn hoặc được đánh dấu chưa xác minh.
- Chỉ gọi nhà cung cấp văn bản khi người dùng yêu cầu lập kế hoạch; không gọi nhà cung cấp ảnh ở bước này.
- Đầu vào sáng tạo còn thiếu phải hiện thành rủi ro, đồng thời giữ checkpoint tiếp nhận.

## 9. Tạo nội dung và bàn giao

### Đầu vào

- Kế hoạch sáng tạo đã tạo ở bước trước của cùng lượt xử lý.
- Yêu cầu rõ ràng của người dùng muốn tạo nội dung từ kế hoạch đã duyệt.
- Nhà cung cấp/model đã cấu hình. Hiện chưa có mức trần chi phí.

### Yêu cầu xử lý

1. Chỉ tạo nội dung và ảnh đã nêu trong kế hoạch sáng tạo. Không đăng, lên lịch hoặc phân phối chúng.
2. Chỉ dùng client nhà cung cấp WiseAI đã cấu hình cho đầu ra người dùng yêu cầu. Giới hạn số nền tảng và số lần gọi provider trong mỗi thao tác. Ghi model cùng thời gian thực hiện, không ghi prompt hoặc khóa vào log.
3. Cho đến khi có chức năng chỉnh ảnh tham chiếu và người dùng chọn dùng, không gửi ảnh tải lên như thể endpoint ảnh hiện tại có thể chỉnh sửa hoặc giữ nguyên ảnh đó. Không tạo ảnh gần giống một sản phẩm, người hoặc giao diện cụ thể rồi gắn nhãn là ảnh thật.
4. Lưu mỗi kết quả ảnh cùng nền tảng, prompt, model đã cấu hình, thời điểm, mã băm nội dung và trạng thái. Thời gian/model tạo copy được lưu trong metadata lượt chạy. Tách riêng tệp tải lên và tệp được tạo.
5. Kiểm tra đầu ra khi có thể. Ghi nhận mục kiểm tra thất bại; không tuyên bố chính tả, thương hiệu, bố cục, kích thước hoặc dữ kiện là chính xác nếu chưa xác minh.
6. Ghi trạng thái riêng cho từng ảnh. Nếu tạo ảnh lỗi sau khi đã tạo copy, giữ các artifact hoàn tất và đánh dấu lượt chạy `partially_completed`. Nếu tạo copy lỗi, đánh dấu lượt chạy `failed`.
7. Không tự động gọi lại nhà cung cấp. Chưa có endpoint thử lại; người dùng phải tạo lượt chạy mới nếu muốn thử lại.

### Đầu ra

- Caption/copy theo nền tảng; nguồn được lưu riêng và chưa liên kết tự động với từng claim
- Ảnh được yêu cầu hoặc tham chiếu rõ ràng từ nhà cung cấp, kèm kích thước thực tế nếu đã đo
- Prompt đã lập kế hoạch và metadata đầu ra
- `run-manifest.json` cuối cùng cùng trạng thái hoàn thành
- Tóm tắt cho người dùng, phân biệt nội dung đã xác minh với nội dung chưa xác minh

### Tiêu chí nghiệm thu

- Lời gọi provider nằm trong giới hạn đã cấu hình cho giai đoạn được yêu cầu; người dùng duyệt không làm mất hiệu lực các giới hạn này.
- Chỉ gửi prompt đã lập kế hoạch và đúng số lượng đầu ra được yêu cầu.
- Lỗi provider không làm mất lượt chạy hoặc artifact trước đó; response không để lộ thông báo lỗi provider hay thông tin xác thực.
- Tệp đầu ra gắn với đúng lượt chạy và nền tảng, không ghi vào đường dẫn do người dùng kiểm soát.
- Chỉ báo hoàn tất sau khi lưu đủ artifact cần thiết và manifest lượt chạy hợp lệ.
- Response cuối nêu rõ các bước kiểm tra hình ảnh hoặc dữ kiện chưa thể thực hiện.
- Nếu chỉ thành công một phần, giữ artifact đã hoàn tất; không đánh dấu `completed` cho đến khi lưu đủ đầu ra bắt buộc.
- Không tự động thử lại; muốn thử lại cần tạo lượt chạy mới và có thể phải tạo lại đầu ra đã thành công.

## 10. Định hướng API

Các route quy trình nội dung chưa được cung cấp. Endpoint Tìm kiếm, Nghiên cứu và Tạo ảnh độc lập vẫn hoạt động. Giữ API trên loopback.

## 11. Lưu dữ liệu và khôi phục

Kho prototype ghi lượt chạy dưới `.wiseai/runs/<run-id>/` với quyền truy cập cục bộ hạn chế. Thư mục checkpoint nội bộ dùng tên đánh số; đây là chi tiết lưu trữ, không phải phase API. Lượt chạy hết hạn sau 30 ngày; hệ thống thử dọn dữ liệu khi tạo lượt chạy mới. Tệp JSON và ảnh được ghi qua tệp tạm. Test lưu trữ có kiểm tra việc tìm asset nội bộ. Router chưa mount có khai báo route tải asset, nên route này không dùng được qua API đang chạy. Hệ thống chưa có cơ sở dữ liệu, bản sao lưu, mô hình quyền sở hữu giữa người dùng, tự động thử lại hoặc tiếp tục lượt chạy. Khi lỗi, hệ thống cố giữ artifact trước đó; thao tác bị ngắt có thể để lại lượt chạy cần kiểm tra thủ công.

## 12. Yêu cầu kiểm thử và phát hành

- Viết unit test cho kiểm tra brief, chuyển trạng thái checkpoint nội bộ, lưu đầu ra, manifest asset, an toàn đường dẫn, kiểm tra MIME/magic byte và giới hạn ảnh. Chưa triển khai thử lại/idempotency.
- Kiểm thử tải URL với địa chỉ loopback, IPv4/IPv6 private và link-local, redirect tới địa chỉ bị chặn, tình huống DNS rebinding, response quá lớn, nội dung không hợp lệ và timeout. Chỉ kiểm tra URL trước khi request là chưa đủ nếu HTTP client tự phân giải hostname lần nữa khi kết nối.
- Dùng client provider giả lập trong test tự động. Test không được gọi dịch vụ tính phí.
- Integration test phải xác nhận từng bước nội bộ lưu đầu ra trước khi chuyển bước và lỗi về sau vẫn giữ artifact đã hoàn tất. Chưa triển khai khởi động lại/tiếp tục lượt chạy.
- Xác minh OpenAPI được sinh ra không công khai route quy trình nội dung.
- Giữ API trên loopback cho đến khi xác thực, phân quyền, giới hạn tần suất và cấu hình triển khai được bổ sung và rà soát.

## 13. Quyết định và câu hỏi còn mở

Bảng dưới đây phân biệt hành vi có trong prototype cục bộ với các quyết định sản phẩm còn bỏ ngỏ. Hành vi prototype không đồng nghĩa người dùng đã duyệt hợp đồng API cuối cùng. Danh sách nền tảng và ngôn ngữ cho phép chưa được xác định; prototype nhận giá trị do caller gửi nhưng không khẳng định chúng được hỗ trợ hoặc đã xác minh.

| Nội dung | Hành vi prototype hiện tại | Câu hỏi còn mở |
| --- | --- | --- |
| Nền tảng và ngôn ngữ | Brief yêu cầu ít nhất một nền tảng và một ngôn ngữ; prototype lưu chuỗi do caller gửi, chưa có danh sách cho phép. | Cần hỗ trợ những nền tảng và locale nào? |
| Schema brief | Bắt buộc tên sản phẩm, mục tiêu, nền tảng, loại bài đăng, đối tượng và ngôn ngữ; giới hạn trường tùy chọn và từ chối trường lạ. | Lưu hồ sơ thương hiệu dùng lại ở đâu? |
| Research | Tìm tối đa một lần khi được yêu cầu hoặc khi không có key point sản phẩm. Lưu trích đoạn Tavily ở trạng thái chưa xác minh; danh sách facts vẫn rỗng. | Nguồn nào đủ thẩm quyền cho claim và khi thiếu thông tin quan trọng thì cần hỏi lại ra sao? |
| Tải URL và tài nguyên | Không tải URL, trang hoặc ảnh web do người dùng gửi. Chỉ nhận ảnh JPEG/PNG/WebP tải lên. | Có bổ sung bộ tải URL có giới hạn hay không? |
| Giới hạn tải lên | Tối đa năm tệp, 10 MB mỗi ảnh và 20 megapixel mỗi ảnh. Tên tệp người dùng không quyết định đường dẫn lưu. | Cần xem lại giới hạn tổng request nếu API được dùng ngoài môi trường cục bộ. |
| Lưu trữ và thời hạn | Tệp cục bộ dưới `.wiseai/runs/<run-id>/`, có thư mục checkpoint nội bộ; hết hạn sau 30 ngày. | Cách sao lưu/xuất dữ liệu và xóa theo yêu cầu người dùng là gì? |
| Duyệt và thực thi | Router prototype khai báo endpoint Studio đồng bộ nhưng chưa được đăng ký. | Quy trình mong muốn có điểm xác nhận giữa tiếp nhận, lập kế hoạch và tạo nội dung. Cần định nghĩa thao tác API, sửa đổi và bản ghi duyệt trước khi triển khai. |
| Chỉnh ảnh, ngân sách provider, đăng bài, triển khai | Chỉ tạo ảnh từ prompt; không gửi ảnh tải lên tới model ảnh. Chưa có giới hạn chi phí hoặc chức năng đăng bài; API chỉ chạy cục bộ. | Có cần chỉnh ảnh tham chiếu và kiểm soát gì trước khi triển khai dùng chung? |
| Thực thi lượt chạy | Lưu trạng thái đồng bộ và đầu ra; các bước nội bộ được tuần tự hóa trong một tiến trình. Chưa có tự động thử lại hoặc tiếp tục. | Cần phối hợp nhiều tiến trình, hủy và khôi phục sau gián đoạn ra sao? |
| Chỉnh sửa và dùng ảnh tham chiếu | Không hứa có chức năng chỉnh sửa cho đến khi provider/client hỗ trợ ảnh đầu vào. | Tạo ảnh chỉ từ prompt có đủ cho phiên bản đầu hay cần chỉnh sửa ảnh tham chiếu? |
| Ngân sách provider | Chưa có mức trần chi phí. Prototype giới hạn số lần gọi provider trong mã. | Cần giới hạn theo giai đoạn, mức trần mỗi lượt và danh sách provider/model cho phép nào? |
| Đăng nội dung | Chỉ tạo bản nháp và lưu; không đăng trực tiếp lên mạng xã hội. | Có xác nhận đăng bài nằm ngoài phạm vi phiên bản đầu không? |
| Triển khai | Chỉ chạy cục bộ trên loopback. | Cần biện pháp kiểm soát truy cập nào trước khi triển khai dùng chung? |

## 14. Trình tự triển khai

1. Giữ mã quy trình và checkpoint nội bộ trong kho, kiểm thử bằng provider giả lập, nhưng chưa cung cấp qua API.
2. Trước khi mở rộng quy trình, xem lại danh sách nền tảng/ngôn ngữ, chính sách bằng chứng, cách hỏi bổ sung/tiếp tục và xử lý thử lại.
3. Trước khi triển khai dùng chung, bổ sung và rà soát xác thực, phân quyền, giới hạn tần suất và biện pháp kiểm soát triển khai.
4. Tiếp tục kiểm tra bằng provider giả lập, test tệp/đường dẫn độc hại, rà soát OpenAPI được sinh ra và nhờ người dùng kiểm tra kết quả provider thực tế.

Không đưa quy trình ra ngoài loopback khi chưa có biện pháp kiểm soát truy cập. Đầu ra do AI tạo vẫn chưa được xác minh cho đến khi con người xem lại.
