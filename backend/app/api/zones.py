"""Restaurant et piscine : état, commandes, simulation, règles, alertes, historique des mesures."""
import math
from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..adapters.base import DeviceError
from ..core.security import admin_user, current_user
from ..database import get_db
from ..models import Alert, Command, Device, DeviceStatusHistory, User, Zone, ZoneRule, now
from ..schemas import ZoneRuleIn, ZoneSim
from ..services import hotel
from ..zones import base as b
from ..zones.service import MODULES, ingest
from .rooms import device_json, iso, mode_info

router = APIRouter(prefix="/api", tags=["Restaurant et Piscine"])


def get_zone(db, code):
    zone = db.scalars(select(Zone).where(Zone.code == code)).first()
    if not zone or code not in MODULES:
        raise HTTPException(404, "Zone introuvable")
    return zone, MODULES[code]


def alert_json(a: Alert):
    end = a.closed_at or now()
    return {"id": a.id, "zone": a.zone.name, "zone_code": a.zone.code, "kind": a.kind, "severity": a.severity,
            "message": a.message, "value": a.value, "opened_at": iso(a.opened_at), "closed_at": iso(a.closed_at),
            "active": a.closed_at is None, "seconds": int((end - a.opened_at).total_seconds())}


def rule_json(r: ZoneRule):
    return {"id": r.id, "code": r.code, "name": r.name, "description": r.description, "enabled": r.enabled,
            "critical": r.critical, "params": r.params}


def zone_json(db, ad, zone, mod):
    devices = [device_json(ad, d) for d in db.scalars(select(Device).where(Device.zone_id == zone.id).order_by(Device.id))]
    values = {d["type"]: d["state"].get(b.STATE_KEY[d["type"]]) for d in devices}
    online = {d["type"]: d["connection"] == "online" for d in devices}
    commands = db.scalars(select(Command).join(Device).where(Device.zone_id == zone.id)
                          .order_by(Command.id.desc()).limit(6)).all() if ad.source == "real" else []
    return {"code": zone.code, "name": zone.name, **mode_info(db), "devices": devices, "values": values,
            "online": online, "smoke_blind": "smoke" in online and not online["smoke"],
            "alerts": [alert_json(a) for a in b.active_alerts(db, zone, ad.source)],
            "rules": [rule_json(r) for r in db.scalars(select(ZoneRule).where(ZoneRule.zone_id == zone.id).order_by(ZoneRule.id))],
            "commands": [{"id": c.id, "device": c.device.name, "value": c.value, "status": c.status,
                          "at": iso(c.created_at)} for c in commands]}


@router.get("/zones")
def zones(_: User = Depends(current_user), db: Session = Depends(get_db)):
    from ..zones.service import summary
    hotel.tick(db)
    return summary(db, hotel.adapter(db))


@router.get("/zones/{code}")
def zone_detail(code: str, _: User = Depends(current_user), db: Session = Depends(get_db)):
    hotel.tick(db)
    zone, mod = get_zone(db, code)
    return zone_json(db, hotel.adapter(db), zone, mod)


@router.get("/zones/{code}/history")
def zone_history(code: str, hours: int = Query(24, ge=1, le=168), _: User = Depends(current_user),
                 db: Session = Depends(get_db)):
    """Séries de mesures (température, niveau) conservées en base."""
    zone, mod = get_zone(db, code)
    ad = hotel.adapter(db)
    since = now() - timedelta(hours=hours)
    out = {}
    for kind in ("temp", "level"):
        dev = b.zdevice(db, zone, kind)
        if dev is None:
            continue
        rows = db.scalars(select(DeviceStatusHistory).where(
            DeviceStatusHistory.device_id == dev.id, DeviceStatusHistory.key == b.STATE_KEY[kind],
            DeviceStatusHistory.source == ad.source, DeviceStatusHistory.at >= since)
            .order_by(DeviceStatusHistory.id)).all()
        points = [{"t": iso(r.at), "v": float(r.value)} for r in rows]
        current = ad.get_device_status(dev)["state"].get(b.STATE_KEY[kind])
        if current is not None:
            points.append({"t": iso(now()), "v": float(current)})
        out[kind] = points
    return out


@router.post("/zones/{code}/{kind}/{action}")
def zone_command(code: str, kind: str, action: str, response: Response, user: User = Depends(current_user),
                 db: Session = Depends(get_db)):
    if action not in ("on", "off") or kind not in b.ACTUATORS:
        raise HTTPException(404, "Commande inconnue")
    with hotel.LOCK:
        zone, mod = get_zone(db, code)
        if kind not in [k for _, k in mod.devices]:
            raise HTTPException(404, "Cet équipement n'existe pas dans cette zone")
        try:
            status = b.command(db, hotel.adapter(db), zone, kind, action == "on", user.username)
        except DeviceError as exc:
            db.commit()  # conserve la trace de l'échec
            raise HTTPException(409, str(exc))
        db.commit()
    if status == "pending":
        response.status_code = 202
    return {"status": status, "message": "Commande exécutée (simulation)" if status == "confirmed"
            else "Commande envoyée, en attente de confirmation du contrôleur"}


@router.post("/simulation/zones/{code}")
def zone_simulate(code: str, data: ZoneSim, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if hotel.mode(db) != "simulation":
        raise HTTPException(409, "Disponible uniquement en mode SIMULATION")
    with hotel.LOCK:
        zone, mod = get_zone(db, code)
        ad = hotel.adapter(db, "simulation")
        try:
            if data.type == "online":
                device = db.get(Device, data.device_id or 0)
                if not device or device.zone_id != zone.id or not isinstance(data.value, bool):
                    raise HTTPException(404, "Équipement introuvable dans cette zone")
                if device.sim_online != data.value:
                    device.sim_online = data.value
                    hotel.log(db, "simulation", "Équipement connecté" if data.value else "Équipement déconnecté",
                              zone.name, device.name, not data.value, data.value, actor=user.username)
            else:
                device = b.zdevice(db, zone, data.type)
                if device is None:
                    raise HTTPException(404, "Cet équipement n'existe pas dans cette zone")
                if not device.sim_online:
                    raise DeviceError(f"{device.name} est hors ligne")
                val = data.value
                if data.type in ("motion", "smoke"):
                    if not isinstance(val, bool):
                        raise HTTPException(422, "Valeur booléenne attendue")
                else:
                    if val is None or isinstance(val, bool) or not math.isfinite(val):
                        raise HTTPException(422, "Valeur numérique attendue")
                    low, high = (-50, 150) if data.type == "temp" else (0, 1000)
                    if not low <= val <= high:
                        raise HTTPException(422, f"Valeur hors plage ({low} à {high})")
                    val = float(val)
                ingest(db, ad, zone, device, b.STATE_KEY[data.type], val)
        except DeviceError as exc:
            db.rollback()
            raise HTTPException(409, str(exc))
        db.commit()
    return {"ok": True}


@router.put("/zones/rules/{rule_id}")
def edit_rule(rule_id: int, data: ZoneRuleIn, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    with hotel.LOCK:
        rule = db.get(ZoneRule, rule_id)
        if not rule:
            raise HTTPException(404, "Règle introuvable")
        zone = db.get(Zone, rule.zone_id)
        mod = MODULES[zone.code]
        ad = hotel.adapter(db)
        if rule.critical and not data.enabled:
            raise HTTPException(422, "Règle de sécurité : elle ne peut pas être désactivée")
        params = rule.params
        if data.params is not None:
            if any(not math.isfinite(v) for v in data.params.values()):
                raise HTTPException(422, "Valeurs numériques finies attendues")
            try:
                mod.validate_params(rule.code, data.params)
            except ValueError as exc:
                raise HTTPException(422, str(exc))
            params = dict(data.params)
        rule.enabled, rule.params = data.enabled, params
        hotel.log(db, "système", "Règle de zone modifiée", zone.name, "", "", f"{rule.name} (active={data.enabled}, {params})",
                  actor=user.username)
        kind = mod.rule_alert.get(rule.code)
        if kind and not data.enabled:
            b.close_alert(db, ad, zone, mod, kind, "règle désactivée")
        mod.reconcile(db, ad, zone)  # applique tout de suite les nouveaux seuils
        db.commit()
    return rule_json(rule)


@router.get("/alerts")
def alerts(active: bool | None = None, zone: str | None = None, limit: int = Query(200, ge=1, le=1000),
           _: User = Depends(current_user), db: Session = Depends(get_db)):
    hotel.tick(db)
    query = select(Alert).where(Alert.source == hotel.adapter(db).source)
    if active is not None:
        query = query.where(Alert.closed_at.is_(None) if active else Alert.closed_at.is_not(None))
    if zone:
        query = query.join(Zone).where(Zone.code == zone)
    return [alert_json(a) for a in db.scalars(query.order_by(Alert.id.desc()).limit(limit))]
