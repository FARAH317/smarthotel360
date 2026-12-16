"""Socle commun des modules de zone : lecture d'état, commandes, alertes indépendantes."""
from datetime import timedelta
from sqlalchemy import select
from ..adapters.base import DeviceError, IoTDeviceAdapter
from ..models import Alert, Command, Device, DeviceType, Zone, ZoneRule, now
from ..services import hotel

# Clé d'état de chaque type d'équipement de zone.
STATE_KEY = {"motion": "motion", "smoke": "smoke", "temp": "temp", "level": "level",
             "light": "on", "ac": "on", "siren": "on", "warning": "on"}
SENSORS = ("motion", "smoke", "temp", "level")
ACTUATORS = ("light", "ac", "siren", "warning")
LABELS = {"light": ("Lumière allumée", "Lumière éteinte"), "ac": ("Climatisation activée", "Climatisation désactivée"),
          "siren": ("Sirène activée", "Sirène désactivée"), "warning": ("Voyant allumé", "Voyant éteint")}
COOLDOWN = 10  # secondes entre deux tentatives automatiques sur le même équipement


class ZoneModule:
    """Description d'une zone et de ses automatismes. Un module = un fichier."""
    code = ""
    name = ""
    devices: list[tuple[str, str]] = []   # (nom, type)
    sim_state: dict = {}                  # états initiaux de la simulation, par type
    rules: list[dict] = []                # règles : code, name, description, critical, params
    alert_kinds: dict = {}                # type d'alerte -> label, severity, drives (sortie pilotée)
    rule_alert: dict = {}                 # règle -> type d'alerte qu'elle gère

    def reconcile(self, db, ad: IoTDeviceAdapter, zone: Zone):
        raise NotImplementedError

    def validate_params(self, code: str, params: dict):
        raise ValueError("Cette règle n'a pas de paramètres")

    def outputs(self):
        return sorted({c["drives"] for c in self.alert_kinds.values() if c.get("drives")})

    def enforce(self, db, ad, zone, tick=False):
        """Aligne les sorties pilotées par des alertes (sirène, voyant) sur les alertes ACTIVES.

        Chaque sortie est pilotée par l'ensemble des alertes qui la concernent : elle ne
        s'arrête que lorsqu'AUCUNE d'elles n'est active. Hors tick, elle s'éteint aussi.
        """
        for out in self.outputs():
            if required(db, ad, zone, self, out):
                drive(db, ad, zone, out, True, cooldown=tick)
            elif not tick:
                drive(db, ad, zone, out, False)


def zdevice(db, zone: Zone, kind: str) -> Device | None:
    return db.scalars(select(Device).join(DeviceType).where(
        Device.zone_id == zone.id, DeviceType.code == kind).order_by(Device.id)).first()


def value(db, ad, zone, kind):
    """Valeur actuelle ; None si l'équipement n'existe pas, est hors ligne ou n'a jamais rapporté."""
    dev = zdevice(db, zone, kind)
    return None if dev is None else ad.get_device_status(dev)["state"].get(STATE_KEY[kind])


def rule_of(db, zone, code) -> ZoneRule | None:
    return db.scalars(select(ZoneRule).where(ZoneRule.zone_id == zone.id, ZoneRule.code == code)).first()


def enabled(db, zone, code) -> bool:
    rule = rule_of(db, zone, code)
    return bool(rule and rule.enabled)


# ---------- alertes ----------
def active_alerts(db, zone, source, kind=None):
    query = select(Alert).where(Alert.zone_id == zone.id, Alert.source == source, Alert.closed_at.is_(None))
    if kind:
        query = query.where(Alert.kind == kind)
    return db.scalars(query.order_by(Alert.id)).all()


def required(db, ad, zone, mod, output) -> bool:
    return any(mod.alert_kinds.get(a.kind, {}).get("drives") == output for a in active_alerts(db, zone, ad.source))


def open_alert(db, ad, zone, mod, kind, val="", message=None):
    if active_alerts(db, zone, ad.source, kind):
        return False
    cfg = mod.alert_kinds[kind]
    text = message or cfg["label"]
    db.add(Alert(zone_id=zone.id, kind=kind, severity=cfg["severity"], message=text, value=str(val), source=ad.source))
    hotel.log(db, ad.source, "Alerte ouverte", zone.name, "", "", text, "active")
    return True


def close_alert(db, ad, zone, mod, kind, why="valeur revenue à la normale"):
    rows = active_alerts(db, zone, ad.source, kind)
    for alert in rows:
        alert.closed_at = now()
        hotel.log(db, ad.source, "Alerte clôturée", zone.name, "", alert.message, "", why)
    return bool(rows)


# ---------- commandes ----------
def command(db, ad, zone, kind, val: bool, actor="système") -> str:
    dev = zdevice(db, zone, kind)
    if dev is None:
        raise DeviceError(f"Aucun équipement « {kind} » dans {zone.name}")
    mod = MODULE_OF(zone)
    if actor != "système" and val is False and mod and required(db, ad, zone, mod, kind):
        raise DeviceError("Une alerte est active : cette sortie ne peut pas être éteinte manuellement")
    old = ad.get_device_status(dev)["state"].get("on")
    label = LABELS[kind][0 if val else 1]
    try:
        status = ad.send(dev, "on", val, actor)
    except DeviceError as exc:
        hotel.log(db, ad.source, "Commande : " + label.lower(), zone.name, dev.name, old, val, f"échec : {exc}", actor)
        raise
    if status == "confirmed":
        if old != val or actor != "système":
            hotel.log(db, ad.source, ("Commande manuelle : " + label.lower()) if actor != "système" else label,
                      zone.name, dev.name, old, val, "ok", actor)
    else:
        hotel.log(db, ad.source, "Commande : " + label.lower(), zone.name, dev.name, old, val,
                  "en attente de confirmation", actor)
    return status


def MODULE_OF(zone):
    from .service import MODULES
    return MODULES.get(zone.code)


def drive(db, ad, zone, kind, desired: bool, cooldown=False):
    """Commande automatique : silencieuse si l'équipement est absent, hors ligne ou déjà dans l'état voulu."""
    dev = zdevice(db, zone, kind)
    if dev is None or not ad.is_online(dev):
        return
    if ad.get_device_status(dev)["state"].get("on") == desired:
        return
    last = db.scalars(select(Command).where(Command.device_id == dev.id, Command.key == "on")
                      .order_by(Command.id.desc())).first()
    if last:
        if last.status in ("pending", "sent") and last.value == str(desired).lower():
            return  # déjà en route
        if cooldown and last.created_at > now() - timedelta(seconds=COOLDOWN):
            return
    try:
        command(db, ad, zone, kind, desired)
    except DeviceError:
        pass
