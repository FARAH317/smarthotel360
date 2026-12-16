"""Tableau de bord, chambres, commandes et simulation."""
from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from ..adapters.base import DeviceError
from ..core.security import current_user
from ..database import get_db
from ..models import Command, Device, DeviceStatusHistory, DeviceType, Event, RFIDEvent, Room, SystemSetting, User, now
from ..schemas import Occupancy, SimEvent
from ..services import hotel
from ..zones import service as zsvc

router = APIRouter(prefix="/api", tags=["Chambres"])


def iso(value):
    return value.isoformat() + "Z" if value else None


def device_json(ad, d: Device):
    status = ad.get_device_status(d)
    # En mode réel, une adresse IP enregistrée ne suffit jamais à déclarer un appareil connecté.
    connection = "online" if status["online"] else "offline"
    if d.type.code == "card":
        connection, status = "n/a", {**status, "state": {}}
    return {"id": d.id, "name": d.name, "type": d.type.code, "type_label": d.type.label,
            "room_id": d.room_id, "room": d.room.number if d.room else None,
            "zone": d.zone.name if d.zone else None, "zone_code": d.zone.code if d.zone else None,
            "floor": d.room.floor if d.room else None, "ip_address": d.ip_address,
            "connection": connection, "state": status["state"], "updated": iso(status["updated"])}


def room_json(db, ad, room: Room):
    devices = [device_json(ad, d) for d in sorted(room.devices, key=lambda d: d.id)]
    by = {}
    for d in devices:
        by.setdefault(d["type"], d)
    val = lambda kind, key: by.get(kind, {}).get("state", {}).get(key)
    return {"id": room.id, "number": room.number, "floor": room.floor, "occupied": room.occupied,
            "motion": val("motion", "motion"), "door_open": val("door", "open"), "locked": val("door", "locked"),
            "light": val("light", "on"), "rfid": val("rfid", "status"),
            "rfid_connection": by.get("rfid", {}).get("connection"),
            "controller_ip": by.get("sbc", {}).get("ip_address"),
            "connection": by.get("sbc", {}).get("connection", "offline"), "devices": devices}


def get_room(db, room_id: str) -> Room:
    """Accepte le numéro de chambre (101), tel qu'affiché."""
    room = db.scalars(select(Room).where(Room.number == room_id)).first()
    if not room:
        raise HTTPException(404, "Chambre introuvable")
    return room


def mode_info(db):
    if hotel.mode(db) == "simulation":
        return {"mode": "simulation", "label": "SIMULATION"}
    ad = hotel.adapter(db)
    up = any(d.type.code == "sbc" and ad.is_online(d) for d in db.scalars(select(Device)))
    return {"mode": "packet_tracer", "label": "PACKET TRACER CONNECTED" if up else "PACKET TRACER DISCONNECTED"}


@router.get("/mode")
def get_mode(_: User = Depends(current_user), db: Session = Depends(get_db)):
    return mode_info(db)


def energy_estimate(db, source, watts, hours=24):
    """Estimation : durée d'allumage observée × puissance supposée. Aucune mesure électrique."""
    end = now()
    start = end - timedelta(hours=hours)
    buckets = [0.0] * hours
    room_lights = select(Device.id).join(DeviceType).where(DeviceType.code == "light", Device.room_id.is_not(None))
    rows = db.scalars(select(DeviceStatusHistory).where(
        DeviceStatusHistory.key == "on", DeviceStatusHistory.source == source,
        DeviceStatusHistory.device_id.in_(room_lights)).order_by(DeviceStatusHistory.id))
    since = {}
    intervals = []
    for r in rows:
        if r.value.lower() == "true":
            since.setdefault(r.device_id, r.at)
        elif r.device_id in since:
            intervals.append((since.pop(r.device_id), r.at))
    intervals += [(t, end) for t in since.values()]
    for a, b in intervals:
        for i in range(hours):
            lo, hi = start + timedelta(hours=i), start + timedelta(hours=i + 1)
            overlap = (min(b, hi) - max(a, lo)).total_seconds()
            if overlap > 0:
                buckets[i] += overlap / 3600 * watts
    return [{"hour": iso(start + timedelta(hours=i)), "wh": round(v, 3)} for i, v in enumerate(buckets)]


@router.get("/dashboard")
def dashboard(_: User = Depends(current_user), db: Session = Depends(get_db)):
    hotel.tick(db)
    ad = hotel.adapter(db)
    rooms = [room_json(db, ad, r) for r in db.scalars(select(Room).order_by(Room.number))]
    devices = [d for d in (device_json(ad, x) for x in db.scalars(select(Device))) if d["type"] != "card"]
    count = lambda key: sum(1 for r in rooms if r[key] is True)
    access = dict(db.execute(select(RFIDEvent.granted, func.count()).where(RFIDEvent.source == ad.source)
                             .group_by(RFIDEvent.granted)).all())
    since = now() - timedelta(hours=24)
    activity = dict(db.execute(select(Event.room, func.count()).where(
        Event.source == ad.source, Event.at >= since,
        Event.kind.in_(["Mouvement détecté", "Porte ouverte", "Carte RFID acceptée", "Carte RFID refusée"]))
        .group_by(Event.room)).all())
    zones = zsvc.summary(db, ad)
    watts = float(db.get(SystemSetting, "lamp_watts").value)
    energy = energy_estimate(db, ad.source, watts)
    offline = sum(d["connection"] == "offline" for d in devices)
    return {**mode_info(db), "total_rooms": len(rooms),
            "occupied": sum(r["occupied"] for r in rooms), "available": sum(not r["occupied"] for r in rooms),
            "active_rooms": sum(bool(r["motion"] or r["door_open"]) for r in rooms),
            "lights_on": count("light"), "doors_open": count("door_open"),
            "alerts_active": sum(z["alerts_active"] for z in zones), "zones": zones,
            "readers_online": sum(d["type"] == "rfid" and d["connection"] == "online" for d in devices),
            "offline": offline, "online": len(devices) - offline,
            "activity": {r["number"]: activity.get(r["number"], 0) for r in rooms},
            "access": {"granted": access.get(True, 0), "denied": access.get(False, 0)},
            "energy": energy, "energy_total_wh": round(sum(e["wh"] for e in energy), 2), "lamp_watts": watts}


@router.get("/rooms")
def rooms(_: User = Depends(current_user), db: Session = Depends(get_db)):
    hotel.tick(db)
    ad = hotel.adapter(db)
    return [room_json(db, ad, r) for r in db.scalars(select(Room).order_by(Room.number))]


@router.get("/rooms/{room_id}")
@router.get("/rooms/{room_id}/status")
def room_detail(room_id: str, _: User = Depends(current_user), db: Session = Depends(get_db)):
    hotel.tick(db)
    ad = hotel.adapter(db)
    room = get_room(db, room_id)
    last = ad.get_rfid_event(room)
    commands = db.scalars(select(Command).join(Device).where(Device.room_id == room.id)
                          .order_by(Command.id.desc()).limit(5)).all() if ad.source == "real" else []
    return {**room_json(db, ad, room), **mode_info(db),
            "last_card": {"card_id": last.card_id, "granted": last.granted, "reason": last.reason,
                          "at": iso(last.at)} if last else None,
            "commands": [{"id": c.id, "device": c.device.name, "key": c.key, "value": c.value,
                          "status": c.status, "at": iso(c.created_at)} for c in commands]}


@router.put("/rooms/{room_id}/occupancy")
def occupancy(room_id: str, data: Occupancy, user: User = Depends(current_user), db: Session = Depends(get_db)):
    with hotel.LOCK:
        room = get_room(db, room_id)
        hotel.log(db, "système", "Occupation modifiée", room.number, old=room.occupied, new=data.occupied,
                  actor=user.username)
        room.occupied = data.occupied
        db.commit()
    return {"occupied": room.occupied}


def manual(db, response, room_id, kind, value, user):
    with hotel.LOCK:
        room = get_room(db, room_id)
        try:
            status = hotel.command(db, hotel.adapter(db), room, kind, value, user.username)
        except DeviceError as exc:
            db.commit()  # conserve la trace de l'échec
            raise HTTPException(409, str(exc))
        db.commit()
    if status == "pending":
        response.status_code = 202
    return {"status": status, "message": "Commande exécutée (simulation)" if status == "confirmed"
            else "Commande envoyée, en attente de confirmation du SBC"}


@router.post("/rooms/{room_id}/light/{action}")
def light(room_id: str, action: str, response: Response, user: User = Depends(current_user),
          db: Session = Depends(get_db)):
    if action not in ("on", "off"):
        raise HTTPException(404, "Action inconnue")
    return manual(db, response, room_id, "light", action == "on", user)


@router.post("/rooms/{room_id}/door/{action}")
def door(room_id: str, action: str, response: Response, user: User = Depends(current_user),
         db: Session = Depends(get_db)):
    """Le déverrouillage manuel est réservé aux comptes authentifiés et toujours journalisé."""
    if action not in ("lock", "unlock"):
        raise HTTPException(404, "Action inconnue")
    return manual(db, response, room_id, "lock", action == "lock", user)


@router.post("/simulation/rooms/{room_id}")
def simulate(room_id: str, data: SimEvent, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if hotel.mode(db) != "simulation":
        raise HTTPException(409, "Disponible uniquement en mode SIMULATION")
    with hotel.LOCK:
        room = get_room(db, room_id)
        ad = hotel.adapter(db, "simulation")
        try:
            if data.type == "card":
                if not data.card_id:
                    raise HTTPException(422, "card_id requis")
                result = hotel.present_card(db, ad, room, data.card_id)
            else:
                if data.value is None:
                    raise HTTPException(422, "value requis")
                if data.type == "online":
                    device = db.get(Device, data.device_id or 0)
                    if not device or device.room_id != room.id:
                        raise HTTPException(404, "Équipement introuvable dans cette chambre")
                    if device.sim_online != data.value:
                        device.sim_online = data.value
                        hotel.log(db, "simulation", "Équipement connecté" if data.value else "Équipement déconnecté",
                                  room.number, device.name, not data.value, data.value, actor=user.username)
                else:
                    device = ad.device(room, data.type)
                    if not device.sim_online:
                        raise DeviceError(f"{device.name} est hors ligne")
                    if data.type == "door" and data.value and device.sim_state.get("locked"):
                        raise DeviceError("Porte verrouillée : présentez une carte autorisée")
                    hotel.ingest(db, ad, device, hotel.SENSOR_KEYS[data.type], data.value)
                result = {"ok": True}
        except DeviceError as exc:
            db.rollback()
            raise HTTPException(409, str(exc))
        db.commit()
    return result
