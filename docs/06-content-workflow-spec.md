# Đặc tả quy trình nội dung

Trạng thái: Đặc tả quy trình nội dung đầy đủ; API lập kế hoạch và soạn bản nháp đã được triển khai theo từng request.

Phạm vi: Quy trình tạo bài đăng và ảnh mạng xã hội có research; giao diện chọn folder, lưu content run và điều phối bền vững chưa được triển khai.

Trạng thái triển khai: API cung cấp Hỏi đáp, Tìm kiếm, Nghiên cứu, lập kế hoạch, soạn bản nháp, Tạo ảnh, tiếp nhận text/file và chuẩn hóa đầu vào. Giao diện gọi từng bước và giữ kết quả cùng trạng thái duyệt trong trình duyệt. API không lưu content run, không xác thực duyệt phía máy chủ và không đăng bài.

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

Giao diện sau này có thể cho phép chọn folder và gửi các tệp đã chọn tới API upload. Việc chọn folder chỉ cung cấp các tệp người dùng đã chọn, không cấp quyền truy cập những tệp khác trên thiết bị. API hiện nhận TXT, MD, PNG và JPEG, tối đa 10 file, 10 MiB mỗi file và 25 MiB tổng dung lượng file.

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

Đây là định hướng sản phẩm cho quy trình đầy đủ, chưa phải hợp đồng API content run. API riêng đã nhận nhiều file được chọn, trích xuất TXT/MD bằng model văn bản, gửi PNG/JPEG tới model vision đã cấu hình và chuẩn hóa nguồn bằng model văn bản. Việc phân tích ảnh phụ thuộc khả năng vision của model; hệ thống không lưu tệp. Các bước duyệt, lưu trữ, research gắn với content run, lập kế hoạch, tạo gói nội dung và chỉnh sửa ảnh tham chiếu chưa được triển khai.

## 3. Trạng thái triển khai hiện tại

API cung cấp riêng các công cụ Hỏi đáp, Tìm kiếm web, Tổng hợp nghiên cứu, lập kế hoạch, soạn bản nháp, Tạo ảnh, tiếp nhận text/file và chuẩn hóa đầu vào. Hai route nội dung nhận brief theo từng request, không lưu content run hoặc điều phối bền vững.

`POST /api/v1/images` nhận prompt và trả URL từ nhà cung cấp và/hoặc dữ liệu base64. Endpoint không nhận ảnh tham chiếu hoặc chỉnh sửa ảnh. `POST /api/v1/search` trả trích đoạn, không tải toàn bộ trang. Không endpoint nào đăng hoặc lên lịch đăng nội dung mạng xã hội.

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

Các trạng thái và thao tác của lượt chạy chưa được chốt.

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

API hiện chỉ triển khai một phần tiếp nhận đầu vào; các bước còn lại trong quy trình đề xuất chưa có.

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
7. Chốt danh sách nền tảng cho phép và cách xác minh quy cách xuất. Ghi đầu vào sáng tạo còn thiếu thành rủi ro chưa giải quyết.
8. Lưu kế hoạch và chờ người dùng yêu cầu rõ ràng trước khi tạo nội dung.

### Đầu ra

- `creative-plan.json`, gồm góc nội dung theo nền tảng, dàn ý, CTA, ý tưởng ảnh, prompt, claim cần xem lại và rủi ro chưa giải quyết; quy cách xuất chưa được xác minh
- Bản xem trước dễ đọc của kế hoạch cho người dùng
- Danh sách rõ ràng các quyết định còn thiếu về thương hiệu, quyền sử dụng, nguồn hoặc nền tảng

### Tiêu chí nghiệm thu

- Mỗi nền tảng được yêu cầu có vai trò riêng; nếu cần lập kế hoạch tới cấp slide, phải xác định yêu cầu đó trước khi triển khai.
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

`POST /api/v1/content/plan` và `POST /api/v1/content/draft` bổ sung các thao tác nội dung độc lập. Giao diện nối chúng với bước tiếp nhận, chuẩn hóa, nghiên cứu tùy chọn và tạo ảnh tùy chọn. Không có API lưu lượt chạy, xác thực duyệt, thử lại hoặc đăng bài. Giữ API trên loopback.

## 11. Lưu dữ liệu và khôi phục

Chưa có cơ chế lưu trữ, khôi phục hoặc tải asset cho quy trình nội dung. Các yêu cầu về thời hạn lưu, phân quyền, sao lưu, thử lại và tiếp tục cần được quyết định trước khi triển khai.

## 12. Yêu cầu kiểm thử và phát hành

- Kiểm thử API lập kế hoạch và soạn bài phải xác nhận kiểm tra brief, JSON đầu ra, source ID và dùng model giả lập, không gọi dịch vụ tính phí. Các kiểm thử lượt chạy, lưu đầu ra, manifest asset, an toàn đường dẫn, MIME/magic byte và giới hạn ảnh chỉ áp dụng khi các chức năng lưu trữ hoặc asset tương ứng được triển khai.
- Kiểm thử tải URL với địa chỉ loopback, IPv4/IPv6 private và link-local, redirect tới địa chỉ bị chặn, tình huống DNS rebinding, response quá lớn, nội dung không hợp lệ và timeout. Chỉ kiểm tra URL trước khi request là chưa đủ nếu HTTP client tự phân giải hostname lần nữa khi kết nối.
- Dùng client provider giả lập trong test tự động. Test không được gọi dịch vụ tính phí.
- Integration test cần xác nhận từng bước lưu đầu ra trước khi chuyển bước và lỗi về sau vẫn giữ artifact đã hoàn tất. Cần định nghĩa yêu cầu khởi động lại/tiếp tục lượt chạy.
- Xác minh OpenAPI chỉ công khai các route từng bước đã triển khai; không có route lưu content run, duyệt phía máy chủ hoặc đăng bài.
- Giữ API trên loopback cho đến khi xác thực, phân quyền, giới hạn tần suất và cấu hình triển khai được bổ sung và rà soát.

## 13. Quyết định và câu hỏi còn mở

Bảng dưới đây ghi các quyết định sản phẩm còn bỏ ngỏ. Danh sách nền tảng và ngôn ngữ cho phép chưa được xác định.

| Nội dung | Định hướng hiện tại | Câu hỏi còn mở |
| --- | --- | --- |
| Nền tảng và ngôn ngữ | API nội dung nhận Instagram, Facebook, TikTok hoặc LinkedIn; ngôn ngữ là chuỗi tự do có giới hạn độ dài. | Có cần thêm nền tảng hoặc kiểm tra locale không? |
| Schema brief | API lập kế hoạch và soạn bài dùng `PostBrief` stateless; schema content run bền vững chưa được chốt. | Lưu hồ sơ thương hiệu dùng lại ở đâu? |
| Research | Chính sách nguồn và cách xác minh claim chưa được chốt. | Nguồn nào đủ thẩm quyền cho claim và khi thiếu thông tin quan trọng thì cần hỏi lại ra sao? |
| Tải URL và tài nguyên | Chưa có cơ chế tải URL hoặc tài nguyên cho quy trình này. | Có bổ sung bộ tải URL có giới hạn hay không? |
| Giới hạn tải lên | Chưa xác định. | Cần giới hạn tổng request và từng tệp ra sao? |
| Lưu trữ và thời hạn | Chưa có cơ chế lưu trữ. | Cách sao lưu/xuất dữ liệu và xóa theo yêu cầu người dùng là gì? |
| Duyệt và thực thi | Giao diện duyệt từng bước trong phiên trình duyệt; API không lưu hoặc xác thực trạng thái này. | Có cần sửa kế hoạch trực tiếp và lưu bản ghi duyệt phía máy chủ không? Cần định nghĩa thao tác, lịch sử và quyền người duyệt trước khi triển khai dùng chung. |
| Chỉnh ảnh, ngân sách provider, đăng bài, triển khai | Chưa chốt phạm vi hoặc biện pháp kiểm soát. | Có cần chỉnh ảnh tham chiếu và kiểm soát gì trước khi triển khai dùng chung? |
| Thực thi lượt chạy | Chưa có xử lý lượt chạy. | Cần phối hợp nhiều tiến trình, hủy và khôi phục sau gián đoạn ra sao? |
| Chỉnh sửa và dùng ảnh tham chiếu | Chưa có chức năng chỉnh ảnh. | Tạo ảnh chỉ từ prompt có đủ cho phiên bản đầu hay cần chỉnh sửa ảnh tham chiếu? |
| Ngân sách provider | Chưa có mức trần chi phí. | Cần giới hạn theo giai đoạn, mức trần mỗi lượt và danh sách provider/model cho phép nào? |
| Đăng nội dung | Chưa có chức năng đăng nội dung. | Có xác nhận đăng bài nằm ngoài phạm vi phiên bản đầu không? |
| Triển khai | Chỉ chạy cục bộ trên loopback. | Cần biện pháp kiểm soát truy cập nào trước khi triển khai dùng chung? |

## 14. Trình tự triển khai

1. Chốt các quyết định sản phẩm và kiến trúc trước khi bắt đầu triển khai quy trình.
2. Trước khi mở rộng quy trình, xem lại danh sách nền tảng/ngôn ngữ, chính sách bằng chứng, cách hỏi bổ sung/tiếp tục và xử lý thử lại.
3. Trước khi triển khai dùng chung, bổ sung và rà soát xác thực, phân quyền, giới hạn tần suất và biện pháp kiểm soát triển khai.
4. Tiếp tục kiểm tra bằng provider giả lập, test tệp/đường dẫn độc hại, rà soát OpenAPI được sinh ra và nhờ người dùng kiểm tra kết quả provider thực tế.

Không đưa quy trình ra ngoài loopback khi chưa có biện pháp kiểm soát truy cập. Đầu ra do AI tạo vẫn chưa được xác minh cho đến khi con người xem lại.
