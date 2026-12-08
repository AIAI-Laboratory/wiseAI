from pydantic import BaseModel, Field

from wiseai.features.common import RequestModel


class SearchRequest(RequestModel):
    query: str = Field(
        min_length=1,
        max_length=1000,
        title="Từ khóa tìm kiếm",
        description="Nội dung cần tìm trên web.",
        examples=["Công nghệ tái chế pin mới"],
    )
    max_results: int = Field(
        default=5, ge=1, le=10, title="Số kết quả tối đa", description="Từ 1 đến 10."
    )


class SearchResultResponse(BaseModel):
    title: str
    url: str
    content: str


class SearchResponse(BaseModel):
    results: list[SearchResultResponse]
