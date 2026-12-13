from typing import Annotated, Literal
from pydantic import BaseModel, Field, StringConstraints, field_validator, model_validator

Title = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120, pattern=r"^[^\r\n\x00]+$")
]
Option = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)
]


def topic_label(value):
    label = " ".join((value or "").split())
    return "General" if not label or label.casefold() == "general" else label


class Question(BaseModel, extra="forbid"):
    prompt: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=800)
    ]
    options: Annotated[list[Option], Field(min_length=4, max_length=4)]
    correct: Literal["A", "B", "C", "D"]

    topic: str = Field(default="General", max_length=60, pattern=r"^[^\x00]*$")

    @field_validator("topic", mode="before")
    @classmethod
    def normalize_topic(cls, value):
        return topic_label(value) if isinstance(value, str) else value

    @model_validator(mode="after")
    def distinct(self):
        if any("\x00" in s for s in [self.prompt, *self.options]):
            raise ValueError("Remove null characters.")
        if len({o.casefold() for o in self.options}) != 4:
            raise ValueError("Each option must be different.")
        return self


Questions = Annotated[list[Question], Field(min_length=1, max_length=30)]


class Draft(BaseModel):
    title: Title
    questions: Questions
