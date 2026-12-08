from pydantic import BaseModel, Field

from wiseai.features.common import RequestModel


class QuestionRequest(RequestModel):
    question: str = Field(
        min_length=1,
        max_length=20_000,
        title="Câu hỏi",
        description="Câu hỏi gửi đến mô hình văn bản đã cấu hình.",
        examples=["Phân biệt thời tiết và khí hậu."],
    )


class AnswerResponse(BaseModel):
    answer: str
