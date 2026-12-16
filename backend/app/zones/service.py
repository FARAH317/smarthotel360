"""Registre des zones, données initiales, mesures, connectivité."""
from sqlalchemy import select
from ..models import Alert, Device, DeviceStatusHistory, DeviceType, Zone, ZoneRule, now
from ..services import hotel
from . import base as b
from .pool import Pool
from .restaurant import Restaurant

MODULES = {m.code: m for m in (Restaurant(), Pool())}
NEW_TYPES = [("temp", "Capteur de température"), ("ac", "Climatisation"), ("smoke", "Détecteur de fumée"),
             ("siren", "Sirène"), ("level", "Capteur de niveau d'eau"), ("warning", "Voyant d'avertissement")]


def seed_zones(db):
    """Idempotent : s'applique aussi aux bases créées avant l'ajout des zones."""
    types = {t.code: t for t in db.scalars(select(DeviceType))}
    for code, label in NEW_TYPES:
        if code not in types:
            types[code] = DeviceType(code=code, label=label)
            db.add(types[code])
    db.flush()
    for mod in MODULES.values():
        if db.scalars(select(Zone).where(Zone.code == mod.code)).first():
            continue
        zone = Zone(code=mod.code, name=mod.name)
        db.add(zone)
        db.flush()
        for name, kind in mod.devices:
            existing = db.scalars(select(Device).where(Device.name == name)).first()
            if existing:  # nom déjà utilisé par l'utilisateur : on le rattache plutôt que d'échouer
                existing.zone_id = existing.zone_id or zone.id
                continue
            db.add(Device(name=name, type_id=types[kind].id, zone_id=zone.id,
                          sim_state=dict(mod.sim_state.get(kind, {})), real_state={}))
        for r in mod.rules:
            db.add(ZoneRule(zone_id=zone.id, code=r["code"], name=r["name"], description=r["description"],
                            critical=r["critical"], params=dict(r["params"])))
    db.commit()


def ingest(db, ad, zone, device, key, val):
    """Enregistre une mesure ou un état et lance l'automatisation si un capteur a changé."""
    field, stamp = ("sim_state", "sim_updated") if ad.source == "simulation" else ("real_state", "real_updated")
    state = dict(getattr(device, field) or {})
    old = state.get(key)
    setattr(device, stamp, now())  # signe de vie, même sans changement
    if isinstance(val, float):
        val = round(val, 1)
    if old == val:
        return
    setattr(device, field, {**state, key: val})
    db.add(DeviceStatusHistory(device_id=device.id, key=key, value=str(val), source=ad.source))
    db.flush()
    kind = device.type.code
    names = {("motion", True): "Mouvement détecté", ("motion", False): "Mouvement terminé",
             ("smoke", True): "Fumée détectée", ("smoke", False): "Fumée dissipée"}
    if (kind, val) in names and not (old is None and val is False):
        hotel.log(db, ad.source, names[(kind, val)], zone.name, device.name, old, val)
    if kind in b.SENSORS:
        MODULES[zone.code].reconcile(db, ad, zone)


def track_connectivity(db, ad):
    for dev in db.scalars(select(Device).where(Device.zone_id.is_not(None))):
        if not dev.real_updated:
            continue
        online = ad.is_online(dev)
        if bool((dev.real_state or {}).get("link")) != online:
            dev.real_state = {**(dev.real_state or {}), "link": online}
            hotel.log(db, "real", "Équipement connecté" if online else "Équipement déconnecté",
                      dev.zone.name, dev.name, not online, online)


def tick_inner(db):
    """Appelé par hotel.tick (verrou déjà pris). Filet de sécurité : une alerte active réclame sa sirène."""
    ad = hotel.adapter(db)
    if hotel.mode(db) == "packet_tracer":
        track_connectivity(db, ad)
    for zone in db.scalars(select(Zone)):
        if zone.code in MODULES:
            MODULES[zone.code].enforce(db, ad, zone, tick=True)


def summary(db, ad):
    out = []
    for zone in db.scalars(select(Zone).order_by(Zone.id)):
        devices = db.scalars(select(Device).where(Device.zone_id == zone.id)).all()
        out.append({"code": zone.code, "name": zone.name,
                    "alerts_active": len(b.active_alerts(db, zone, ad.source)),
                    "online": sum(ad.is_online(d) for d in devices), "total": len(devices)})
    return out
