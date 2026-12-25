from typing import Literal

from pydantic import BaseModel

Policy = Literal["keep", "replace", "skip"]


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
