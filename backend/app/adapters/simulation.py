from ..models import Device, DeviceStatusHistory, now
from .base import DeviceError, IoTDeviceAdapter


class SimulationAdapter(IoTDeviceAdapter):
    source = "simulation"

    def is_online(self, device: Device) -> bool:
        return device.sim_online

    def get_device_status(self, device: Device) -> dict:
        online = self.is_online(device)
        return {"online": online, "state": dict(device.sim_state or {}) if online else {}, "updated": device.sim_updated}

    def send(self, device: Device, key: str, value, actor: str) -> str:
        if not self.is_online(device):
            raise DeviceError(f"{device.name} est hors ligne")
        if device.type.code == "door" and key == "locked" and value and device.sim_state.get("open"):
            raise DeviceError("Porte ouverte : fermez-la avant de la verrouiller")
        device.sim_state = {**(device.sim_state or {}), key: value}
        device.sim_updated = now()
        self.db.add(DeviceStatusHistory(device_id=device.id, key=key, value=str(value), source=self.source))
        return "confirmed"
