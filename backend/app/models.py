from datetime import datetime, timezone
from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .database import Base


def now():
    """UTC naïf : stockage identique sous SQLite et PostgreSQL."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def pk():
    return mapped_column(Integer, primary_key=True)


class Role(Base):
    __tablename__ = "roles"
    id: Mapped[int] = pk()
    name: Mapped[str] = mapped_column(String(40), unique=True)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = pk()
    username: Mapped[str] = mapped_column(String(60), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id"))
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    role: Mapped[Role] = relationship()


class UserSession(Base):
    __tablename__ = "user_sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    user: Mapped[User] = relationship()


class Room(Base):
    __tablename__ = "rooms"
    id: Mapped[int] = pk()
    number: Mapped[str] = mapped_column(String(10), unique=True)
    floor: Mapped[int] = mapped_column(Integer)
    occupied: Mapped[bool] = mapped_column(Boolean, default=False)  # saisi par la réception
    devices: Mapped[list["Device"]] = relationship(back_populates="room")


class DeviceType(Base):
    __tablename__ = "device_types"
    id: Mapped[int] = pk()
    code: Mapped[str] = mapped_column(String(20), unique=True)  # sbc, motion, door, light, rfid, card
    label: Mapped[str] = mapped_column(String(60))


class Device(Base):
    __tablename__ = "devices"
    id: Mapped[int] = pk()
    name: Mapped[str] = mapped_column(String(60), unique=True)
    type_id: Mapped[int] = mapped_column(ForeignKey("device_types.id"))
    room_id: Mapped[int | None] = mapped_column(ForeignKey("rooms.id"), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)
    # Les états simulés et réels sont stockés séparément pour ne jamais être confondus.
    sim_state: Mapped[dict] = mapped_column(JSON, default=dict)
    real_state: Mapped[dict] = mapped_column(JSON, default=dict)
    sim_online: Mapped[bool] = mapped_column(Boolean, default=True)
    sim_updated: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    real_updated: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    zone_id: Mapped[int | None] = mapped_column(ForeignKey("zones.id"), nullable=True)
    type: Mapped[DeviceType] = relationship()
    room: Mapped[Room | None] = relationship(back_populates="devices")
    zone: Mapped["Zone | None"] = relationship()


class RFIDCard(Base):
    __tablename__ = "rfid_cards"
    __table_args__ = (UniqueConstraint("card_id", "room_id"),)
    id: Mapped[int] = pk()
    card_id: Mapped[str] = mapped_column(String(32))
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    authorized: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    room: Mapped[Room] = relationship()


class RFIDEvent(Base):
    __tablename__ = "rfid_events"
    id: Mapped[int] = pk()
    at: Mapped[datetime] = mapped_column(DateTime, default=now)
    card_id: Mapped[str] = mapped_column(String(32))
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"))
    granted: Mapped[bool] = mapped_column(Boolean)
    reason: Mapped[str] = mapped_column(String(80))
    source: Mapped[str] = mapped_column(String(12))
    room: Mapped[Room] = relationship()


class AutomationRule(Base):
    __tablename__ = "automation_rules"
    id: Mapped[int] = pk()
    name: Mapped[str] = mapped_column(String(80))
    description: Mapped[str] = mapped_column(Text, default="")
    condition: Mapped[str] = mapped_column(String(30))
    action: Mapped[str] = mapped_column(String(30))
    room_id: Mapped[int | None] = mapped_column(ForeignKey("rooms.id"), nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)


class Event(Base):
    __tablename__ = "events"
    id: Mapped[int] = pk()
    at: Mapped[datetime] = mapped_column(DateTime, default=now, index=True)
    room: Mapped[str] = mapped_column(String(10), default="")
    device: Mapped[str] = mapped_column(String(60), default="")
    kind: Mapped[str] = mapped_column(String(40))
    old_value: Mapped[str] = mapped_column(String(80), default="")
    new_value: Mapped[str] = mapped_column(String(80), default="")
    result: Mapped[str] = mapped_column(String(120), default="ok")
    actor: Mapped[str] = mapped_column(String(60), default="système")
    source: Mapped[str] = mapped_column(String(12))


class Command(Base):
    __tablename__ = "commands"
    id: Mapped[int] = pk()
    device_id: Mapped[int] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"))
    key: Mapped[str] = mapped_column(String(20))
    value: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(12), default="pending")  # pending/sent/confirmed/failed/timeout
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    actor: Mapped[str] = mapped_column(String(60), default="système")
    device: Mapped[Device] = relationship()


class NetworkDevice(Base):
    __tablename__ = "network_devices"
    id: Mapped[int] = pk()
    name: Mapped[str] = mapped_column(String(60), unique=True)
    kind: Mapped[str] = mapped_column(String(30))
    notes: Mapped[str] = mapped_column(String(160), default="")
    interfaces: Mapped[list["NetworkInterface"]] = relationship(cascade="all, delete-orphan")


class NetworkInterface(Base):
    __tablename__ = "network_interfaces"
    id: Mapped[int] = pk()
    network_device_id: Mapped[int] = mapped_column(ForeignKey("network_devices.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(40))
    vlan: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)


class DeviceStatusHistory(Base):
    __tablename__ = "device_status_history"
    id: Mapped[int] = pk()
    device_id: Mapped[int] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"))
    at: Mapped[datetime] = mapped_column(DateTime, default=now, index=True)
    key: Mapped[str] = mapped_column(String(20))
    value: Mapped[str] = mapped_column(String(40))
    source: Mapped[str] = mapped_column(String(12))


class SystemSetting(Base):
    __tablename__ = "system_settings"
    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    value: Mapped[str] = mapped_column(String(120))


class Zone(Base):
    """Zone commune de l'hôtel (restaurant, piscine) : indépendante des chambres."""
    __tablename__ = "zones"
    id: Mapped[int] = pk()
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(40))


class ZoneRule(Base):
    __tablename__ = "zone_rules"
    __table_args__ = (UniqueConstraint("zone_id", "code"),)
    id: Mapped[int] = pk()
    zone_id: Mapped[int] = mapped_column(ForeignKey("zones.id", ondelete="CASCADE"))
    code: Mapped[str] = mapped_column(String(30))
    name: Mapped[str] = mapped_column(String(80))
    description: Mapped[str] = mapped_column(Text, default="")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    critical: Mapped[bool] = mapped_column(Boolean, default=False)  # sécurité : non désactivable
    params: Mapped[dict] = mapped_column(JSON, default=dict)


class Alert(Base):
    """Une alerte par type et par zone ; chaque type s'ouvre et se clôture indépendamment."""
    __tablename__ = "alerts"
    id: Mapped[int] = pk()
    zone_id: Mapped[int] = mapped_column(ForeignKey("zones.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(20))
    severity: Mapped[str] = mapped_column(String(10))
    message: Mapped[str] = mapped_column(String(160))
    value: Mapped[str] = mapped_column(String(40), default="")
    opened_at: Mapped[datetime] = mapped_column(DateTime, default=now, index=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    source: Mapped[str] = mapped_column(String(12))
    zone: Mapped[Zone] = relationship()
