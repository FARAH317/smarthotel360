import ipaddress
from datetime import datetime, timezone
from typing import Annotated, Literal
from pydantic import AfterValidator, BaseModel, Field


def _ip(value: str | None) -> str | None:
    if value in (None, ""):
        return None
    return str(ipaddress.ip_address(value.strip()))


def _utc(value: datetime | None) -> datetime | None:
    if value and value.tzinfo:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


IP = Annotated[str | None, AfterValidator(_ip)]
UTC = Annotated[datetime | None, AfterValidator(_utc)]
Name = Annotated[str, Field(min_length=1, max_length=60, pattern=r"^[\w .\-]+$")]


class Login(BaseModel):
    username: str = Field(max_length=60)
    password: str = Field(max_length=128)


class PasswordChange(BaseModel):
    current: str = Field(max_length=128)
    new: str = Field(min_length=10, max_length=128)


class UserIn(BaseModel):
    username: Name
    password: str = Field(min_length=10, max_length=128)
    role: Literal["Administrator", "Hotel Manager"]


class DeviceIn(BaseModel):
    name: Name
    type: Literal["sbc", "motion", "door", "light", "rfid", "card", "temp", "ac", "smoke", "siren", "level", "warning"]
    room_id: int | None = None
    ip_address: IP = None


class CardIn(BaseModel):
    card_id: str = Field(pattern=r"^[0-9A-Za-z\-]{1,32}$")
    room_id: int
    active: bool = True
    authorized: bool = True
    expires_at: UTC = None


class RuleIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    description: str = Field("", max_length=300)
    condition: str
    action: str
    room_id: int | None = None
    enabled: bool = True


class NetDeviceIn(BaseModel):
    name: Name
    kind: str = Field(min_length=1, max_length=30)
    notes: str = Field("", max_length=160)


class InterfaceIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    vlan: int | None = Field(None, ge=1, le=4094)
    ip_address: IP = None


class SettingsIn(BaseModel):
    mode: Literal["simulation", "packet_tracer"] | None = None
    auto_lock_on_close: bool | None = None
    lamp_watts: float | None = Field(None, gt=0, le=1000)


class Occupancy(BaseModel):
    occupied: bool


class SimEvent(BaseModel):
    """Action manuelle sur les capteurs simulés."""
    type: Literal["motion", "door", "card", "online"]
    value: bool | None = None
    card_id: str | None = Field(None, pattern=r"^[0-9A-Za-z\-]{1,32}$")
    device_id: int | None = None


class ZoneSim(BaseModel):
    """Action manuelle sur les capteurs simulés d'une zone."""
    type: Literal["motion", "smoke", "temp", "level", "online"]
    value: bool | float | None = None
    device_id: int | None = None


class ZoneRuleIn(BaseModel):
    enabled: bool
    params: dict[str, float] | None = None
