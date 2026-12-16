"""Pont Packet Tracer des zones communes (mêmes principes que /bridge des chambres).

Chaque équipement de zone signale sa propre présence : un paramètre absent = valeur inconnue.
"""
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import Command, Device, DeviceStatusHistory, Zone, now
from ..services import hotel
from ..zones import base as b
from ..zones.service import MODULES, ingest
from .bridge import bridge_auth

router = APIRouter(prefix="/bridge/zones", tags=["Pont Packet Tracer"], default_response_class=PlainTextResponse,
                   dependencies=[Depends(bridge_auth)])


def find_zone(db, code):
    zone = db.scalars(select(Zone).where(Zone.code == code)).first()
    if not zone or code not in MODULES:
        raise HTTPException(404, "Zone introuvable")
    return zone


@router.get("/{code}/report")
def report(code: str, motion: int | None = None, smoke: int | None = None, temp: float | None = None,
           level: float | None = None, light: int | None = None, ac: int | None = None,
           siren: int | None = None, warning: int | None = None, db: Session = Depends(get_db)):
    with hotel.LOCK:
        zone = find_zone(db, code)
        ad = hotel.adapter(db, "real")
        sent = {"light": light, "ac": ac, "siren": siren, "warning": warning,   # retours d'état d'abord,
                "motion": motion, "smoke": smoke, "temp": temp, "level": level}  # puis capteurs (déclenchent les règles)
        for kind, raw in sent.items():
            if raw is None:
                continue
            device = b.zdevice(db, zone, kind)
            if device is None:
                continue
            val = float(raw) if kind in ("temp", "level") else bool(raw)
            ingest(db, ad, zone, device, b.STATE_KEY[kind], val)
        hotel.tick(db)
    return "OK"


@router.get("/{code}/commands")
def commands(code: str, db: Session = Depends(get_db)):
    """Une commande par ligne : id|type.on|valeur."""
    with hotel.LOCK:
        zone = find_zone(db, code)
        hotel.tick(db)
        lines = []
        for c in db.scalars(select(Command).join(Device).where(Device.zone_id == zone.id, Command.status == "pending")
                            .order_by(Command.id)):
            c.status = "sent"
            lines.append(f"{c.id}|{c.device.type.code}.{c.key}|{c.value}")
        db.commit()
    return "\n".join(lines)


@router.get("/{code}/ack")
def ack(code: str, id: int, ok: int, db: Session = Depends(get_db)):
    with hotel.LOCK:
        zone = find_zone(db, code)
        cmd = db.get(Command, id)
        if not cmd or cmd.device.zone_id != zone.id or cmd.status != "sent":
            raise HTTPException(409, "Commande inconnue, expirée ou déjà traitée")
        cmd.status = "confirmed" if ok else "failed"
        device = cmd.device
        val = {"true": True, "false": False}.get(cmd.value, cmd.value)
        if ok:
            device.real_state = {**(device.real_state or {}), cmd.key: val}
            device.real_updated = now()
            db.add(DeviceStatusHistory(device_id=device.id, key=cmd.key, value=str(val), source="real"))
        hotel.log(db, "real", "Réponse du contrôleur", zone.name, device.name, "", cmd.value,
                  "confirmée" if ok else "échec signalé", cmd.actor)
        db.commit()
    return "OK"
