from pydantic import BaseModel, Field

from wiseai.features.common import RequestModel


class ImageRequest(RequestModel):
    prompt: str = Field(
        min_length=1,
        max_length=4000,
        title="Mô tả hình ảnh",
        description="Mô tả hình ảnh gửi đến mô hình tạo ảnh đã cấu hình.",
        examples=["Cáo đỏ trong khu rừng phủ tuyết"],
    )


class ImageResponse(BaseModel):
    image_url: str | None
    image_base64: str | None
    revised_prompt: str | None
