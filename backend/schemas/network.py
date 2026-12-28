"""Request models for the network router."""


from pydantic import BaseModel


class WifiConnectRequest(BaseModel):
    ssid: str
    password: str | None = None


class RadioRequest(BaseModel):
    enabled: bool


class InterfaceRequest(BaseModel):
    name: str
    enabled: bool


class SudoRequest(BaseModel):
    password: str | None = None
