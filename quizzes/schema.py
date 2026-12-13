from typing import Annotated, Literal
from pydantic import BaseModel, BeforeValidator, Field, StringConstraints, field_validator, model_validator

def normalize_newlines(value):
    # Browsers send textarea line breaks as CRLF, even for LF input from MCP.
    return value.replace("\r\n", "\n").replace("\r", "\n") if isinstance(value, str) else value


Title = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120, pattern=r"^[^\r\n\x00]+$")
]
Option = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300),
    BeforeValidator(normalize_newlines),
]


def topic_label(value):
    label = " ".join((value or "").split())
    return "General" if not label or label.casefold() == "general" else label


class Question(BaseModel, extra="forbid"):
    prompt: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=800),
        BeforeValidator(normalize_newlines),
    ]
    options: Annotated[list[Option], Field(min_length=4, max_length=4)]
    correct: Literal["A", "B", "C", "D"]

    topic: str = Field(default="General", max_length=60, pattern=r"^[^\x00]*$")

    @field_validator("topic", mode="before")
    @classmethod
    def normalize_topic(cls, value):
        return topic_label(value) if isinstance(value, str) else value

    def for_mcp_draft(self):
        """Recover simple topic prefixes only when importing new MCP drafts."""
        data = self.model_dump()
        if self.topic != "General" or not self.prompt.startswith("["):
            return data
        label, _, rest = self.prompt[1:].partition("]")
        if (not rest or rest[0] not in " \t" or not rest.strip() or not rest.lstrip()[:1].isalpha()
                or not 2 <= len(label.strip()) <= 60 or not label[:1].isalpha()
                or not all(c.isalnum() or c in " +#&-" for c in label)):
            return data
        data.update(topic=topic_label(label), prompt=rest.lstrip())
        return data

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
