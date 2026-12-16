"""Logique métier : événements, contrôle d'accès, automatisation."""
import threading
from datetime import timedelta
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..adapters.base import DeviceError, IoTDeviceAdapter
from ..adapters.packet_tracer import PacketTracerAdapter
from ..adapters.simulation import SimulationAdapter
from ..core.config import settings
from ..models import (AutomationRule, Command, Device, DeviceStatusHistory, Event, RFIDCard, RFIDEvent,
                      Room, SystemSetting, now)

LOCK = threading.RLock()

CONDITIONS = {
    "motion_on": "Mouvement détecté", "motion_off": "Aucun mouvement",
    "door_open": "Porte ouverte", "door_closed": "Porte fermée",
    "rfid_valid": "Carte RFID valide", "rfid_invalid": "Carte RFID refusée",
}
ACTIONS = {"light_on": "Allumer la lampe", "light_off": "Éteindre la lampe",
           "door_unlock": "Déverrouiller la porte", "door_lock": "Verrouiller la porte"}
SENSOR_KEYS = {"motion": "motion", "door": "open"}


def check_rule(condition: str, action: str):
    """Règles de sécurité non désactivables."""
    if condition not in CONDITIONS or action not in ACTIONS:
        raise ValueError("Condition ou action inconnue")
    if action == "door_unlock" and condition != "rfid_valid":
        raise ValueError("Seule une carte RFID valide peut déverrouiller une porte")


def mode(db: Session) -> str:
    row = db.get(SystemSetting, "mode")
    return row.value if row else "simulation"


def adapter(db: Session, source: str | None = None) -> IoTDeviceAdapter:
    source = source or ("real" if mode(db) == "packet_tracer" else "simulation")
    return PacketTracerAdapter(db) if source == "real" else SimulationAdapter(db)


def log(db, source, kind, room="", device="", old="", new="", result="ok", actor="système"):
    db.add(Event(source=source, kind=kind, room=room, device=device, old_value=str(old), new_value=str(new),
                 result=result[:120], actor=actor))


def command(db, ad: IoTDeviceAdapter, room: Room, kind: str, value, actor="système") -> str:
    """Exécute une commande d'actionneur et la journalise. Lève DeviceError en cas d'échec."""
    dev_kind, key = {"light": ("light", "on"), "lock": ("door", "locked"), "reader": ("rfid", "status")}[kind]
    label = {"light": "Commande lampe", "lock": "Commande serrure", "reader": "Statut lecteur"}[kind]
    device = ad.device(room, dev_kind)
    old = ad.get_sensor_value(device, key)
    try:
        status = ad.send(device, key, value, actor)
    except DeviceError as exc:
        log(db, ad.source, label, room.number, device.name, old, value, f"échec : {exc}", actor)
        raise
    if status == "confirmed":
        if kind == "light" and old != value:
            label = "Lampe allumée" if value else "Lampe éteinte"
        elif kind == "lock" and old != value:
            label = "Porte verrouillée" if value else "Porte déverrouillée"
        if actor != "système":
            label = f"Commande manuelle : {label.lower()}"
        if old != value or actor != "système":
            log(db, ad.source, label, room.number, device.name, old, value, "ok", actor)
    else:
        log(db, ad.source, label, room.number, device.name, old, value, "en attente de confirmation", actor)
    return status


def rules_for(db, room: Room, condition: str) -> list[str]:
    rows = db.scalars(select(AutomationRule).where(
        AutomationRule.enabled.is_(True), AutomationRule.condition == condition,
        (AutomationRule.room_id.is_(None)) | (AutomationRule.room_id == room.id)))
    return [r.action for r in rows]


def desired_light(db, ad: IoTDeviceAdapter, room: Room) -> bool | None:
    """Arbitrage unique de l'éclairage : « allumer » est prioritaire sur « éteindre ».

    Évite le conflit C2/C10 : sans mouvement mais porte ouverte, la lampe reste allumée.
    Retourne None si aucune règle active ne permet de décider.
    """
    active = []
    for kind, key, yes, no in (("motion", "motion", "motion_on", "motion_off"),
                               ("door", "open", "door_open", "door_closed")):
        try:
            value = ad.get_sensor_value(ad.device(room, kind), key)
        except DeviceError:
            continue
        if value is not None:
            active.append(yes if value else no)
    actions = [a for c in active for a in rules_for(db, room, c)]
    if "light_on" in actions:
        return True
    return False if "light_off" in actions else None


def try_command(db, ad, room, kind, value):
    try:
        command(db, ad, room, kind, value)
    except DeviceError:
        pass  # l'échec est déjà journalisé ou l'équipement n'existe pas


def apply_actions(db, ad, room, actions):
    if "door_lock" in actions:  # la sécurité l'emporte
        try_command(db, ad, room, "lock", True)
    elif "door_unlock" in actions:
        try_command(db, ad, room, "lock", False)


def sensor_changed(db, ad: IoTDeviceAdapter, room: Room, device: Device, value: bool, old):
    kind = device.type.code
    names = {"motion": ("Mouvement détecté", "Mouvement terminé"), "door": ("Porte ouverte", "Porte fermée")}
    log(db, ad.source, names[kind][0 if value else 1], room.number, device.name, old, value)
    condition = {"motion": ("motion_on", "motion_off"), "door": ("door_open", "door_closed")}[kind][0 if value else 1]
    light = desired_light(db, ad, room)
    if light is not None:
        try:
            lamp = ad.device(room, "light")
            current = ad.get_sensor_value(lamp, "on")
            # Une commande encore en route doit être remplacée, même si l'état actuel convient déjà.
            waiting = db.scalars(select(Command).where(
                Command.device_id == lamp.id, Command.status.in_(["pending", "sent"]))).first()
        except DeviceError:
            current, waiting = None, None
        if current != light or waiting:
            try_command(db, ad, room, "light", light)
    # Les capteurs ne peuvent jamais déverrouiller (garanti aussi par check_rule).
    actions = [a for a in rules_for(db, room, condition) if a == "door_lock"]
    auto = db.get(SystemSetting, "auto_lock_on_close")
    if kind == "door" and old is True and value is False and auto and auto.value == "true":
        actions.append("door_lock")
    apply_actions(db, ad, room, actions)


def check_card(db, room: Room, card_id: str) -> tuple[bool, str]:
    card = db.scalars(select(RFIDCard).where(RFIDCard.card_id == card_id, RFIDCard.room_id == room.id)).first()
    if not card:
        return False, "carte inconnue pour cette chambre"
    if not card.active:
        return False, "carte désactivée"
    if not card.authorized:
        return False, "accès non autorisé"
    if card.expires_at and card.expires_at < now():
        return False, "carte expirée"
    return True, "autorisée"


def present_card(db, ad: IoTDeviceAdapter, room: Room, card_id: str) -> dict:
    reader = ad.device(room, "rfid")
    if not ad.is_online(reader):
        raise DeviceError(f"{reader.name} est hors ligne")
    granted, reason = check_card(db, room, card_id)
    db.add(RFIDEvent(card_id=card_id, room_id=room.id, granted=granted, reason=reason, source=ad.source))
    log(db, ad.source, "Carte RFID acceptée" if granted else "Carte RFID refusée", room.number, reader.name,
        "", card_id, reason)
    try_command(db, ad, room, "reader", "valid" if granted else "invalid")
    apply_actions(db, ad, room, rules_for(db, room, "rfid_valid" if granted else "rfid_invalid"))
    return {"granted": granted, "reason": reason}


def ingest(db, ad: IoTDeviceAdapter, device: Device, key: str, value):
    """Enregistre une mesure de capteur et déclenche l'automatisation sur changement."""
    stamp = "sim_updated" if ad.source == "simulation" else "real_updated"
    field = "sim_state" if ad.source == "simulation" else "real_state"
    state = dict(getattr(device, field) or {})
    old = state.get(key)
    setattr(device, stamp, now())
    if old == value:
        return
    setattr(device, field, {**state, key: value})
    db.add(DeviceStatusHistory(device_id=device.id, key=key, value=str(value), source=ad.source))
    db.flush()
    if old is None and value is False:
        return  # première lecture au repos : ce n'est pas un événement
    if SENSOR_KEYS.get(device.type.code) == key and device.room:
        sensor_changed(db, ad, device.room, device, value, old)


def expire_commands(db):
    limit = now() - timedelta(seconds=settings.command_timeout)
    for cmd in db.scalars(select(Command).where(Command.status.in_(["pending", "sent"]), Command.created_at < limit)):
        cmd.status = "timeout"
        where = cmd.device.room.number if cmd.device.room else (cmd.device.zone.name if cmd.device.zone else "")
        log(db, "real", "Commande sans réponse", where,
            cmd.device.name, "", cmd.value, "échec : délai dépassé", cmd.actor)


def track_connectivity(db):
    """Journalise les passages en ligne / hors ligne des contrôleurs (mode réel)."""
    ad = PacketTracerAdapter(db)
    for sbc in db.scalars(select(Device)).all():
        if sbc.type.code != "sbc" or not sbc.real_updated:
            continue
        online = ad.is_online(sbc)
        if bool((sbc.real_state or {}).get("link")) != online:
            sbc.real_state = {**(sbc.real_state or {}), "link": online}
            log(db, "real", "Équipement connecté" if online else "Équipement déconnecté",
                sbc.room.number if sbc.room else "", sbc.name, not online, online)


def tick(db):
    with LOCK:
        expire_commands(db)
        track_connectivity(db)
        from ..zones import service as zones  # import tardif : le module zones utilise ce fichier
        zones.tick_inner(db)
        db.commit()
