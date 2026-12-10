from typing import Literal

from pydantic import BaseModel, Field, model_validator

from wiseai.features.common import RequestModel

SourceType = Literal["text", "markdown", "image", "unknown"]


class TextIntakeRequest(RequestModel):
    source_name: str = Field(
        default="pasted-text",
        min_length=1,
        max_length=200,
        title="Tên nguồn",
        description="Nhãn để nhận diện phần văn bản được gửi.",
    )
    text: str = Field(
        min_length=1,
        max_length=50_000,
        title="Văn bản thô",
        description="Nội dung copy, ghi chú sản phẩm hoặc bản nháp cần trích xuất.",
    )


class SourceMaterial(RequestModel):
    source_id: str = Field(
        min_length=1,
        max_length=100,
        description="ID nguồn do API tiếp nhận trả về.",
    )
    source_name: str = Field(
        min_length=1,
        max_length=200,
        description="Tên hiển thị của nguồn, không phải đường dẫn lưu file.",
    )
    content: str = Field(
        min_length=1,
        max_length=50_000,
        description="Nội dung trích xuất đã được người gọi chọn gửi chuẩn hóa.",
    )
    source_type: SourceType | None = Field(
        default=None,
        description="Loại nguồn do API tiếp nhận nhận diện.",
    )
    status: Literal["completed", "failed", "rejected"] | None = Field(
        default=None,
        description="Trạng thái nguồn; chỉ nguồn completed được chuẩn hóa.",
    )
    error: str | None = Field(
        default=None,
        description="Mô tả lỗi an toàn nếu bước tiếp nhận không hoàn tất.",
    )


class SourceExtraction(BaseModel):
    source_id: str = Field(description="ID dùng để truyền nguồn sang chuẩn hóa.")
    source_name: str = Field(description="Tên hiển thị, không phải đường dẫn lưu file.")
    source_type: SourceType = Field(
        description="Loại nguồn được nhận diện từ text hoặc file."
    )
    content: str = Field(
        max_length=50_000,
        description="Nội dung model trích xuất; cần được người dùng xem lại.",
    )
    status: Literal["completed", "failed", "rejected"] = Field(
        description="completed, failed hoặc rejected."
    )
    error: str | None = Field(
        default=None,
        description="Lý do an toàn khi nguồn không được trích xuất.",
    )


class FileIntakeResponse(BaseModel):
    sources: list[SourceExtraction]


class NormalizationRequest(RequestModel):
    sources: list[SourceMaterial] = Field(
        min_length=1,
        max_length=20,
        description=(
            "Các nguồn đã trích xuất. Tổng content không vượt 200.000 ký tự."
        ),
    )

    @model_validator(mode="after")
    def require_completed_sources(self):
        if any(source.status not in (None, "completed") for source in self.sources):
            raise ValueError("Only completed source extractions can be normalized")
        if len({source.source_id for source in self.sources}) != len(self.sources):
            raise ValueError("Source IDs must be unique")
        if sum(len(source.content) for source in self.sources) > 200_000:
            raise ValueError("Combined source content exceeds 200,000 characters")
        return self


class AttributedText(BaseModel):
    text: str = Field(
        min_length=1,
        max_length=10_000,
        description="Nội dung lấy từ hoặc được soạn dựa trên nguồn.",
    )
    source_ids: list[str] = Field(
        min_length=1,
        max_length=20,
        description="ID nguồn hỗ trợ nội dung này.",
    )


class NormalizedInput(BaseModel):
    product_name: str | None = Field(
        max_length=500, description="Tên sản phẩm nếu có trong nguồn."
    )
    product_description: str | None = Field(
        max_length=10_000, description="Mô tả sản phẩm được trích từ các nguồn."
    )
    audience: str | None = Field(
        max_length=2_000, description="Đối tượng được nêu trong nguồn."
    )
    language: str | None = Field(
        max_length=100, description="Ngôn ngữ đầu vào hoặc ngôn ngữ được yêu cầu."
    )
    key_points: list[AttributedText] = Field(
        max_length=100, description="Các điểm chính có ID nguồn hỗ trợ."
    )
    post_drafts: list[AttributedText] = Field(
        max_length=50, description="Bản nháp bài đăng tìm thấy trong nguồn."
    )
    claims_to_verify: list[AttributedText] = Field(
        max_length=100, description="Claim cần người dùng kiểm tra."
    )
    claims_to_avoid: list[str] = Field(
        max_length=100, description="Claim được nguồn đánh dấu không sử dụng."
    )
    call_to_action: str | None = Field(
        max_length=2_000, description="CTA có trong nguồn, nếu có."
    )
    missing_information: list[str] = Field(
        max_length=100, description="Thông tin cần hỏi người dùng bổ sung."
    )
    conflicts: list[str] = Field(
        max_length=100, description="Thông tin mâu thuẫn giữa các nguồn."
    )


class NormalizationResponse(BaseModel):
    normalized_input: NormalizedInput


class NormalizationPayload(RequestModel):
    sources: list[SourceMaterial]
    normalized_input: NormalizedInput

    @model_validator(mode="after")
    def validate_source_references(self):
        source_ids = {source.source_id for source in self.sources}
        attributed_values = (
            *self.normalized_input.key_points,
            *self.normalized_input.post_drafts,
            *self.normalized_input.claims_to_verify,
        )
        unknown_ids = {
            source_id
            for attributed_value in attributed_values
            for source_id in attributed_value.source_ids
            if source_id not in source_ids
        }
        if unknown_ids:
            raise ValueError("Model output references unknown source IDs")
        return self
