from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator, field_validator

class Block(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^[a-z][a-z0-9_-]{0,39}$")
    type: Literal["heading", "text", "button"]
    text: str = Field(min_length=1, max_length=500)
    action_screen: str | None = Field(default=None, pattern=r"^[a-z][a-z0-9_-]{0,63}$")

    @model_validator(mode="after")
    def valid_action(self):
        if self.type == "button" and self.action_screen is None:
            raise ValueError("button requires action_screen")
        if self.type != "button" and self.action_screen is not None:
            raise ValueError("only button may have action_screen")
        return self

class ScreenConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal[1]
    blocks: list[Block] = Field(min_length=1, max_length=30)

    @field_validator("schema_version", mode="before")
    @classmethod
    def integer_schema(cls, value):
        if type(value) is not int or value != 1:
            raise ValueError("schema_version must be integer 1")
        return value

    @model_validator(mode="after")
    def unique_ids(self):
        ids = [block.id for block in self.blocks]
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate block id")
        return self

class CreateScreen(BaseModel):
    model_config = ConfigDict(extra="forbid")
    slug: str = Field(pattern=r"^[a-z][a-z0-9_-]{0,63}$")
    config: ScreenConfig

class Missing(Exception):
    pass
class Conflict(Exception):
    pass
class ProjectionPending(Exception):
    pass
