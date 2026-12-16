"""Adaptateur Packet Tracer par « pont inversé ».

Aucune API REST de contrôle du serveur IoT n'est supposée. C'est le script d'un
SBC, dans Packet Tracer, qui appelle l'application (realhttp.RealHTTPClient) :
il envoie les mesures, vient chercher les commandes et en accuse réception.
"""
from datetime import timedelta
from sqlalchemy import select
from ..core.config import settings
from ..models import Command, Device, DeviceType, now
from .base import DeviceError, IoTDeviceAdapter


class PacketTracerAdapter(IoTDeviceAdapter):
    source = "real"

    def controller(self, device: Device) -> Device | None:
        if device.room_id is None:
            return None
        return self.db.scalars(select(Device).join(DeviceType).where(
            Device.room_id == device.room_id, DeviceType.code == "sbc")).first()

    def is_online(self, device: Device) -> bool:
        limit = now() - timedelta(seconds=settings.heartbeat_timeout)
        if device.zone_id is not None:  # zones communes : chaque équipement signale sa propre présence
            return bool(device.real_updated and device.real_updated >= limit)
        sbc = self.controller(device)
        if not sbc or not sbc.real_updated or sbc.real_updated < limit:
            return False
        # Un capteur n'est « en ligne » que si le SBC l'a réellement remonté récemment.
        return device.id == sbc.id or bool(device.real_updated and device.real_updated >= limit)

    def get_device_status(self, device: Device) -> dict:
        online = self.is_online(device)
        return {"online": online, "state": dict(device.real_state or {}) if online else {},
                "updated": device.real_updated}

    def send(self, device: Device, key: str, value, actor: str) -> str:
        if not self.is_online(device):
            raise DeviceError(f"{device.name} n'est pas joignable via Packet Tracer")
        text = str(value).lower()
        # La nouvelle commande remplace les précédentes non exécutées pour la même sortie.
        for old in self.db.scalars(select(Command).where(
                Command.device_id == device.id, Command.key == key, Command.status == "pending")):
            old.status = "failed"
        self.db.add(Command(device_id=device.id, key=key, value=text, actor=actor))
        return "pending"
