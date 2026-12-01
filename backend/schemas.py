"""The API contract shared by the endpoint and the triage service."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, StringConstraints, model_validator


MessageText = Annotated[
    str,
    StringConstraints(
        strict=True, strip_whitespace=True, min_length=1, max_length=2_000
    ),
]
Species = Literal["cat", "dog", "other"]
Route = Literal["emergency_now", "contact_vet", "ask_followup"]


class HistoryMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Literal["user", "assistant"]
    content: MessageText


class ChatRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "species": "cat",
                    "message": "My cat keeps trying to pee but no urine comes out.",
                    "history": [],
                }
            ]
        },
    )

    species: Species
    message: MessageText
    history: list[HistoryMessage] = Field(default_factory=list, max_length=2)

    @model_validator(mode="after")
    def check_history_order(self) -> "ChatRequest":
        roles = [message.role for message in self.history]
        if roles not in ([], ["user"], ["user", "assistant"]):
            raise ValueError("history must contain the previous user message, then optionally the follow-up question")
        return self

    @property
    def is_followup(self) -> bool:
        return bool(self.history)


class Source(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    title: str
    url: HttpUrl


class ChatResponse(BaseModel):
    route: Route
    next_action: str
    reason: str
    question: str | None = None
    source_ids: list[str] = Field(default_factory=list)
    sources: list[Source] = Field(default_factory=list)
    request_id: str


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"


class ModelDraft(BaseModel):
    """The model chooses a route; actions and citation URLs belong to the server."""

    model_config = ConfigDict(extra="forbid")

    route: Route
    reason: str = Field(min_length=1, max_length=1_000)
    question: str | None
    source_ids: list[str] = Field(max_length=3)


class RagDraft(ModelDraft):
    evidence_sufficient: bool


class StreamAction(BaseModel):
    """An established next step; the final event supplies the complete assessment."""

    request_id: str
    next_action: str
    source_ids: list[str] = Field(default_factory=list)
    sources: list[Source] = Field(default_factory=list)


class StreamStatus(BaseModel):
    request_id: str
    stage: Literal["retrieving", "generating"]


class StreamError(ChatResponse):
    error_type: str
