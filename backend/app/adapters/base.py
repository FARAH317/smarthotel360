"""Couche abstraite entre la logique de l'hôtel et les équipements."""
from abc import ABC, abstractmethod
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..models import Device, DeviceType, RFIDEvent, Room


class DeviceError(Exception):
    """Commande impossible. Aucun succès ne doit être annoncé."""


class IoTDeviceAdapter(ABC):
    source: str  # "simulation" ou "real"

    def __init__(self, db: Session):
        self.db = db

    def device(self, room: Room, kind: str) -> Device:
        dev = self.db.scalars(select(Device).join(DeviceType).where(
            Device.room_id == room.id, DeviceType.code == kind).order_by(Device.id)).first()
        if not dev:
            raise DeviceError(f"Aucun équipement « {kind} » dans la chambre {room.number}")
        return dev

    @abstractmethod
    def is_online(self, device: Device) -> bool: ...

    @abstractmethod
    def get_device_status(self, device: Device) -> dict: ...

    @abstractmethod
    def send(self, device: Device, key: str, value, actor: str) -> str:
        """Retourne "confirmed" ou "pending". Lève DeviceError en cas d'échec."""

    def get_sensor_value(self, device: Device, key: str):
        return self.get_device_status(device)["state"].get(key)

    def set_light_state(self, room: Room, on: bool, actor: str = "système") -> str:
        return self.send(self.device(room, "light"), "on", on, actor)

    def set_door_lock_state(self, room: Room, locked: bool, actor: str = "système") -> str:
        return self.send(self.device(room, "door"), "locked", locked, actor)

    def set_reader_status(self, room: Room, status: str, actor: str = "système") -> str:
        return self.send(self.device(room, "rfid"), "status", status, actor)

    def get_rfid_event(self, room: Room):
        return self.db.scalars(select(RFIDEvent).where(
            RFIDEvent.room_id == room.id, RFIDEvent.source == self.source).order_by(RFIDEvent.id.desc())).first()

    def get_room_status(self, room: Room) -> dict:
        devices = self.db.scalars(select(Device).where(Device.room_id == room.id).order_by(Device.id)).all()
        return {d.name: self.get_device_status(d) for d in devices}
