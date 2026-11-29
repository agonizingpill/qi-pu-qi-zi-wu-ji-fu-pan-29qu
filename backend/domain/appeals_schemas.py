from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Code = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]


class OpenAppeal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: Code
    flag: Code
    items: list[Code] = Field(min_length=1)
    candidates: dict[Code, list[Any]] = Field(default_factory=dict)


class ApplyTrial(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: Code
    token: Code


class RecordReading(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: Code
    values: dict[Code, Any] = Field(min_length=1)
    token: Code | None = None


class ResumeAppeal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: Code
