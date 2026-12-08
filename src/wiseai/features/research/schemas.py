from pydantic import BaseModel, Field

from wiseai.features.common import RequestModel, SearchResultResponse


class ResearchRequest(RequestModel):
    query: str = Field(
        min_length=1,
        max_length=1000,
        title="Câu hỏi nghiên cứu",
        description="Câu hỏi cần trả lời bằng cách tìm kiếm nguồn trên web.",
        examples=["Những thay đổi gần đây trong công nghệ tái chế pin là gì?"],
    )
    max_results: int = Field(
        default=5, ge=1, le=10, title="Số kết quả tối đa", description="Từ 1 đến 10."
    )


class ResearchResponse(BaseModel):
    answer: str
    sources: list[SearchResultResponse]
