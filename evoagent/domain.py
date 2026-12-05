from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")

class Skill(Strict):
    separators: list[Literal[":","=","->","|"]] = Field(default_factory=lambda:[":"],min_length=1,max_length=4)
    ignore_case: bool = False
    strip_quotes: bool = False
    collapse_space: bool = False
    duplicate_policy: Literal["first","last","abstain"] = "first"

    @model_validator(mode="after")
    def unique(self):
        if len(set(self.separators)) != len(self.separators):
            raise ValueError("Duplicate separators")
        return self

class Task(Strict):
    text: str = Field(min_length=1,max_length=16000)
    field: str = Field(min_length=1,max_length=100,pattern=r"^[a-zA-Z0-9_ -]+$")

class Example(Strict):
    task: Task
    expected: str | None = Field(default=None,max_length=2000)
    group: str = Field(min_length=1,max_length=80)

class Feedback(Strict):
    expected: str | None = Field(default=None,max_length=2000)

class Dataset(Strict):
    name: str = Field(min_length=1,max_length=100)
    train: list[Example] = Field(min_length=8,max_length=500)
    holdout: list[Example] = Field(min_length=12,max_length=500)

class EvolutionRequest(Strict):
    dataset_id: str
    proposer: Literal["search","llm"] = "search"

class Promote(Strict):
    expected_active: str

class Rollback(Strict):
    expected_active: str
    target: str
