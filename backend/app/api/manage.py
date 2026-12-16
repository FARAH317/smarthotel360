"""Équipements, RFID, règles, historique, réseau, réglages."""
import csv
import io
from datetime import datetime
from xml.sax.saxutils import escape
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session
from ..core.config import settings
from ..core.security import admin_user, current_user
from ..database import get_db
from ..models import (AutomationRule, Device, DeviceType, Event, NetworkDevice, NetworkInterface, RFIDCard,
                      RFIDEvent, Room, SystemSetting, User)
from ..schemas import CardIn, DeviceIn, InterfaceIn, NetDeviceIn, RuleIn, SettingsIn
from ..services import hotel
from .rooms import device_json, iso, mode_info

router = APIRouter(prefix="/api")


def need(db, model, key):
    row = db.get(model, key)
    if not row:
        raise HTTPException(404, "Élément introuvable")
    return row


def audit(db, user, kind, value, room=""):
    hotel.log(db, "système", kind, room=room, new=value, actor=user.username)


# ---------- Équipements ----------
@router.get("/devices", tags=["Équipements"])
def devices(floor: int | None = None, room: str | None = None, type: str | None = None,
            status: str | None = None, ip: str | None = None,
            _: User = Depends(current_user), db: Session = Depends(get_db)):
    ad = hotel.adapter(db)
    rows = [device_json(ad, d) for d in db.scalars(select(Device).order_by(Device.id))]
    return [d for d in rows if (floor is None or d["floor"] == floor) and (not room or d["room"] == room)
            and (not type or d["type"] == type) and (not status or d["connection"] == status)
            and (not ip or ip in (d["ip_address"] or ""))]


@router.get("/devices/{device_id}", tags=["Équipements"])
def device(device_id: int, _: User = Depends(current_user), db: Session = Depends(get_db)):
    return device_json(hotel.adapter(db), need(db, Device, device_id))


def fill_device(db, row: Device, data: DeviceIn):
    if data.room_id is not None:
        need(db, Room, data.room_id)
    row.name, row.room_id, row.ip_address = data.name, data.room_id, data.ip_address
    row.type = db.scalars(select(DeviceType).where(DeviceType.code == data.type)).one()


@router.post("/devices", status_code=201, tags=["Équipements"])
def add_device(data: DeviceIn, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    row = Device(sim_state={}, real_state={})
    fill_device(db, row, data)
    db.add(row)
    audit(db, user, "Équipement ajouté", data.name)
    db.commit()
    return {"id": row.id}


@router.put("/devices/{device_id}", tags=["Équipements"])
def edit_device(device_id: int, data: DeviceIn, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    fill_device(db, need(db, Device, device_id), data)
    audit(db, user, "Équipement modifié", data.name)
    db.commit()
    return {"ok": True}


@router.delete("/devices/{device_id}", tags=["Équipements"])
def remove_device(device_id: int, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    row = need(db, Device, device_id)
    audit(db, user, "Équipement supprimé", row.name)
    db.delete(row)
    db.commit()
    return {"ok": True}


# ---------- RFID ----------
@router.get("/rfid/cards", tags=["RFID"])
def cards(_: User = Depends(current_user), db: Session = Depends(get_db)):
    return [{"id": c.id, "card_id": c.card_id, "room_id": c.room_id, "room": c.room.number, "active": c.active,
             "authorized": c.authorized, "created_at": iso(c.created_at), "expires_at": iso(c.expires_at)}
            for c in db.scalars(select(RFIDCard).join(Room).order_by(Room.number, RFIDCard.id))]


def fill_card(db, row: RFIDCard, data: CardIn):
    need(db, Room, data.room_id)
    for key, value in data.model_dump().items():
        setattr(row, key, value)


@router.post("/rfid/cards", status_code=201, tags=["RFID"])
def add_card(data: CardIn, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    row = RFIDCard()
    fill_card(db, row, data)
    db.add(row)
    audit(db, user, "Carte RFID ajoutée", data.card_id)
    db.commit()
    return {"id": row.id}


@router.put("/rfid/cards/{key}", tags=["RFID"])
def edit_card(key: int, data: CardIn, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    fill_card(db, need(db, RFIDCard, key), data)
    audit(db, user, "Carte RFID modifiée", data.card_id)
    db.commit()
    return {"ok": True}


@router.post("/rfid/cards/{key}/disable", tags=["RFID"])
def disable_card(key: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Autorisé aussi au Hotel Manager : réaction à une carte perdue."""
    row = need(db, RFIDCard, key)
    row.active = False
    audit(db, user, "Carte RFID désactivée", row.card_id, row.room.number)
    db.commit()
    return {"ok": True}


@router.get("/rfid/events", tags=["RFID"])
def rfid_events(granted: bool | None = None, limit: int = Query(200, ge=1, le=2000),
                _: User = Depends(current_user), db: Session = Depends(get_db)):
    query = select(RFIDEvent).where(RFIDEvent.source == hotel.adapter(db).source)
    if granted is not None:
        query = query.where(RFIDEvent.granted == granted)
    return [{"at": iso(e.at), "card_id": e.card_id, "room": e.room.number, "granted": e.granted,
             "reason": e.reason, "source": e.source}
            for e in db.scalars(query.order_by(RFIDEvent.id.desc()).limit(limit))]


# ---------- Règles ----------
@router.get("/automation/rules", tags=["Automatisation"])
def rules(_: User = Depends(current_user), db: Session = Depends(get_db)):
    numbers = {r.id: r.number for r in db.scalars(select(Room))}
    return {"conditions": hotel.CONDITIONS, "actions": hotel.ACTIONS, "rules": [
        {"id": r.id, "name": r.name, "description": r.description, "condition": r.condition, "action": r.action,
         "room_id": r.room_id, "room": numbers.get(r.room_id), "enabled": r.enabled}
        for r in db.scalars(select(AutomationRule).order_by(AutomationRule.id))]}


def fill_rule(db, row, data: RuleIn):
    try:
        hotel.check_rule(data.condition, data.action)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    if data.room_id is not None:
        need(db, Room, data.room_id)
    for key, value in data.model_dump().items():
        setattr(row, key, value)


@router.post("/automation/rules", status_code=201, tags=["Automatisation"])
def add_rule(data: RuleIn, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    row = AutomationRule()
    fill_rule(db, row, data)
    db.add(row)
    audit(db, user, "Règle créée", data.name)
    db.commit()
    return {"id": row.id}


@router.put("/automation/rules/{key}", tags=["Automatisation"])
def edit_rule(key: int, data: RuleIn, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    fill_rule(db, need(db, AutomationRule, key), data)
    audit(db, user, "Règle modifiée", f"{data.name} (active={data.enabled})")
    db.commit()
    return {"ok": True}


@router.delete("/automation/rules/{key}", tags=["Automatisation"])
def remove_rule(key: int, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    row = need(db, AutomationRule, key)
    audit(db, user, "Règle supprimée", row.name)
    db.delete(row)
    db.commit()
    return {"ok": True}


# ---------- Historique ----------
HEADERS = ["Date", "Heure (UTC)", "Chambre", "Équipement", "Type", "Ancienne", "Nouvelle", "Résultat", "Auteur", "Source"]


def query_events(db, room, kind, search, start: datetime | None, end: datetime | None, source, limit):
    query = select(Event)
    if room:
        query = query.where(Event.room == room)
    if kind:
        query = query.where(Event.kind == kind)
    if source:
        query = query.where(Event.source == source)
    if start:
        query = query.where(Event.at >= start.replace(tzinfo=None))
    if end:
        query = query.where(Event.at <= end.replace(tzinfo=None))
    if search:
        query = query.where(Event.device.contains(search) | Event.kind.contains(search) |
                            Event.result.contains(search) | Event.new_value.contains(search) |
                            Event.actor.contains(search))
    return db.scalars(query.order_by(Event.id.desc()).limit(limit)).all()


def row_of(e: Event):
    return [e.at.strftime("%Y-%m-%d"), e.at.strftime("%H:%M:%S"), e.room, e.device, e.kind, e.old_value,
            e.new_value, e.result, e.actor, e.source]


def filters(room: str | None = None, kind: str | None = None, search: str | None = None,
            start: datetime | None = None, end: datetime | None = None, source: str | None = None):
    return dict(room=room, kind=kind, search=search, start=start, end=end, source=source)


@router.get("/events", tags=["Historique"])
def events(f: dict = Depends(filters), limit: int = Query(200, ge=1, le=2000),
           _: User = Depends(current_user), db: Session = Depends(get_db)):
    return {"kinds": sorted(db.scalars(select(Event.kind).distinct()).all()),
            "events": [{"at": iso(e.at), "room": e.room, "device": e.device, "kind": e.kind, "old": e.old_value,
                        "new": e.new_value, "result": e.result, "actor": e.actor, "source": e.source}
                       for e in query_events(db, **f, limit=limit)]}


@router.get("/events/export.csv", tags=["Historique"])
def export_csv(f: dict = Depends(filters), _: User = Depends(current_user), db: Session = Depends(get_db)):
    out = io.StringIO()
    writer = csv.writer(out, delimiter=";")
    writer.writerow(HEADERS)
    for e in query_events(db, **f, limit=20000):
        # Neutralise les formules interprétées par les tableurs.
        writer.writerow([("'" + v) if v[:1] in "=+-@" else v for v in row_of(e)])
    return Response("﻿" + out.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": "attachment; filename=historique.csv"})


@router.get("/events/export.pdf", tags=["Historique"])
def export_pdf(f: dict = Depends(filters), _: User = Depends(current_user), db: Session = Depends(get_db)):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle
    styles = getSampleStyleSheet()
    small = styles["BodyText"].clone("small", fontSize=7, leading=8)
    data = [HEADERS] + [[Paragraph(escape(v), small) for v in row_of(e)] for e in query_events(db, **f, limit=2000)]
    out = io.BytesIO()
    table = Table(data, repeatRows=1, colWidths=[52, 48, 40, 90, 120, 50, 55, 140, 60, 55])
    table.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#13294b")),
                               ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("FONTSIZE", (0, 0), (-1, -1), 7),
                               ("GRID", (0, 0), (-1, -1), .25, colors.HexColor("#c9d3e0")),
                               ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    SimpleDocTemplate(out, pagesize=landscape(A4), leftMargin=20, rightMargin=20).build(
        [Paragraph("SmartHotel 360 – Historique (2000 événements au maximum)", styles["Title"]), table])
    return Response(out.getvalue(), media_type="application/pdf",
                    headers={"Content-Disposition": "attachment; filename=historique.pdf"})


# ---------- Réseau et réglages ----------
VLANS = [(10, "ADMIN"), (20, "IOT"), (30, "GUEST"), (40, "SERVERS")]


@router.get("/network/status", tags=["Réseau"])
def network(_: User = Depends(current_user), db: Session = Depends(get_db)):
    ad = hotel.adapter(db)
    return {**mode_info(db),
            "vlans": [{"id": v, "name": n, "network": f"192.168.{v}.0/24", "gateway": f"192.168.{v}.1"}
                      for v, n in VLANS],
            # L'application ne peut pas sonder le réseau virtuel : l'infrastructure reste « non vérifiée ».
            "infrastructure": [{"id": d.id, "name": d.name, "kind": d.kind, "notes": d.notes, "status": "non vérifié",
                                "interfaces": [{"id": i.id, "name": i.name, "vlan": i.vlan, "ip_address": i.ip_address}
                                               for i in d.interfaces]}
                               for d in db.scalars(select(NetworkDevice).order_by(NetworkDevice.id))],
            "iot": [x for x in (device_json(ad, d) for d in db.scalars(select(Device).order_by(Device.id)))
                    if x["type"] != "card"]}


@router.post("/network/devices", status_code=201, tags=["Réseau"])
def add_net(data: NetDeviceIn, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    row = NetworkDevice(**data.model_dump())
    db.add(row)
    audit(db, user, "Équipement réseau ajouté", data.name)
    db.commit()
    return {"id": row.id}


@router.delete("/network/devices/{key}", tags=["Réseau"])
def del_net(key: int, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    row = need(db, NetworkDevice, key)
    audit(db, user, "Équipement réseau supprimé", row.name)
    db.delete(row)
    db.commit()
    return {"ok": True}


@router.post("/network/devices/{key}/interfaces", status_code=201, tags=["Réseau"])
def add_interface(key: int, data: InterfaceIn, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    need(db, NetworkDevice, key)
    row = NetworkInterface(network_device_id=key, **data.model_dump())
    db.add(row)
    audit(db, user, "Interface ajoutée", data.name)
    db.commit()
    return {"id": row.id}


@router.put("/network/interfaces/{key}", tags=["Réseau"])
def edit_interface(key: int, data: InterfaceIn, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    row = need(db, NetworkInterface, key)
    for name, value in data.model_dump().items():
        setattr(row, name, value)
    audit(db, user, "Interface modifiée", f"{data.name} {data.ip_address}")
    db.commit()
    return {"ok": True}


@router.get("/settings", tags=["Réglages"])
def get_settings(_: User = Depends(current_user), db: Session = Depends(get_db)):
    values = {s.key: s.value for s in db.scalars(select(SystemSetting))}
    return {"mode": values["mode"], "auto_lock_on_close": values["auto_lock_on_close"] == "true",
            "lamp_watts": float(values["lamp_watts"]), "bridge_configured": len(settings.bridge_token) >= 16}


@router.put("/settings", tags=["Réglages"])
def put_settings(data: SettingsIn, user: User = Depends(admin_user), db: Session = Depends(get_db)):
    if data.mode == "packet_tracer" and len(settings.bridge_token) < 16:
        raise HTTPException(409, "Définissez PT_BRIDGE_TOKEN (16 caractères minimum) dans .env, puis redémarrez")
    for key, value in data.model_dump(exclude_none=True).items():
        text = str(value).lower() if isinstance(value, bool) else str(value)
        db.get(SystemSetting, key).value = text
        audit(db, user, "Réglage modifié", f"{key}={text}")
    db.commit()
    return get_settings(user, db)
