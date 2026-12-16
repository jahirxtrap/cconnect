"""Request models for the accounts router."""

from typing import Optional

from pydantic import BaseModel, Field


class AccountCreateRequest(BaseModel):
    label: str


class AccountRenameRequest(BaseModel):
    label: str


class AccountDelegationRequest(BaseModel):
    delegate: bool
    purpose: str = Field("", max_length=400)


class LoginCodeRequest(BaseModel):
    code: str


class ProviderAuth(BaseModel):
    kind: str = "none"
    token: str = ""
    user: str = ""
    password: str = ""
    header_name: str = ""
    header_value: str = ""


class ProviderProbeRequest(BaseModel):
    base_url: str = ""
    auth: ProviderAuth = Field(default_factory=ProviderAuth)
    api_format: str = ""


class ProviderUpdateRequest(BaseModel):
    base_url: str
    model: Optional[str] = None
    auth: ProviderAuth = Field(default_factory=ProviderAuth)
    context_scope: str = ""
    compact_window: Optional[int] = None
    api_format: str = ""


class ProviderAccountRequest(ProviderUpdateRequest):
    label: str
    model: str = ""
