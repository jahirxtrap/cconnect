from typing import Annotated, Literal

from pydantic import BaseModel, Field

Policy = Literal["keep", "replace", "skip"]
ProjectKey = Annotated[str, Field(pattern=r"^[A-Za-z0-9-]*$", max_length=255)]


class FolderBody(BaseModel):
    path: str


class RenameEntryBody(BaseModel):
    path: str
    name: str


class TransferBody(BaseModel):
    paths: list[str]
    dest: str
    policy: Policy = "keep"


class PathsBody(BaseModel):
    paths: list[str]


class UnlockBody(BaseModel):
    path: str
    password: str
