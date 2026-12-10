# Đóng góp cho WiseAI

Để báo lỗi hoặc đề xuất tính năng, hãy [tạo issue](https://github.com/AIAI-Laboratory/wiseAI/issues). Giấy phép [PolyForm Strict 1.0.0](LICENSE) cho phép các mục đích phi thương mại nhưng không cấp quyền phân phối hoặc sửa đổi phần mềm. Không gửi mã để đưa vào dự án nếu chưa được chủ sở hữu bản quyền cho phép riêng bằng văn bản.

## Cài đặt

WiseAI cần Python 3.12 trở lên, [uv](https://docs.astral.sh/uv/), `make`, `curl` và `flock` (thuộc util-linux trên Linux). Clone kho mã rồi cài các thư viện phụ thuộc:

```sh
git clone https://github.com/AIAI-Laboratory/wiseAI.git
cd wiseAI
make setup
```

Bộ kiểm thử tự động không cần thông tin xác thực của nhà cung cấp. Không commit tệp `.env` hoặc khóa API thật.

## Trước khi mở pull request

Chạy các bước kiểm tra của dự án. Ruff kiểm tra mã chạy và test của WiseAI; kho mã còn có các script riêng của bộ công cụ UX/UI.

```sh
uv run pytest
uv run ruff check src/wiseai tests
uv build
```

Mô tả vấn đề và thay đổi trong pull request. Bổ sung test khi thay đổi hành vi; cập nhật tài liệu liên quan khi API công khai hoặc lệnh thay đổi. Không gộp các chỉnh sửa dọn dẹp không liên quan.

## Phạm vi và an toàn

API là dịch vụ thử nghiệm cục bộ, không có xác thực hoặc giới hạn tần suất. Giữ API tại `127.0.0.1`; không thêm hướng dẫn đưa API ra mạng công khai khi chưa có biện pháp kiểm soát truy cập cần thiết.

Con người cần xem lại trích đoạn tìm kiếm và nội dung được tạo. Không mô tả chúng là sự thật đã xác minh hoặc nội dung sẵn sàng đăng nếu chưa qua bước kiểm tra.
