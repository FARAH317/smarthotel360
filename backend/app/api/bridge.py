"""Pont appelé par les scripts SBC de Packet Tracer (realhttp.RealHTTPClient).

Réponses en texte brut : le Python de Packet Tracer est limité.
Seules des requêtes GET sont utilisées pour rester simple côté SBC.
"""
import hmac
from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..adapters.base import DeviceError
from ..core.config import settings
from ..database import get_db
from ..models import Command, DeviceStatusHistory, Room, now
from ..services import hotel

router = APIRouter(prefix="/bridge", tags=["Pont Packet Tracer"], default_response_class=PlainTextResponse)


def bridge_auth(x_bridge_token: str | None = Header(None), db: Session = Depends(get_db)):
    if len(settings.bridge_token) < 16 or not hmac.compare_digest(
            (x_bridge_token or "").encode(), settings.bridge_token.encode()):
        raise HTTPException(401, "Jeton de pont invalide")
    if hotel.mode(db) != "packet_tracer":
        raise HTTPException(409, "Application en mode SIMULATION")


def find_room(db, number):
    room = db.scalars(select(Room).where(Room.number == number)).first()
    if not room:
        raise HTTPException(404, "Chambre introuvable")
    return room


@router.get("/{number}/report", dependencies=[Depends(bridge_auth)])
def report(number: str, motion: int | None = None, door: int | None = None, locked: int | None = None,
           light: int | None = None, rfid: int | None = None, card: str | None = None,
           db: Session = Depends(get_db)):
    """Mesures lues par le SBC. Un paramètre absent = valeur inconnue, jamais inventée."""
    with hotel.LOCK:
        room = find_room(db, number)
        ad = hotel.adapter(db, "real")
        try:
            sbc = ad.device(room, "sbc")
        except DeviceError as exc:
            raise HTTPException(409, str(exc))
        sbc.real_updated = now()
        db.flush()
        for kind, key, value in (("door", "locked", locked), ("light", "on", light), ("motion", "motion", motion),
                                 ("door", "open", door)):
            if value is not None:
                try:
                    hotel.ingest(db, ad, ad.device(room, kind), key, bool(value))
                except DeviceError:
                    pass
        if rfid is not None or card is not None:
            try:
                reader = ad.device(room, "rfid")
                reader.real_updated = now()
                previous = (reader.real_state or {}).get("card", "")
                current = (card or "").strip()[:32]
                if current == "0":
                    current = ""
                reader.real_state = {**(reader.real_state or {}), "card": current}
                db.flush()
                # Une présentation = un changement d'identifiant (pas un événement par cycle).
                if current and current != previous:
                    hotel.present_card(db, ad, room, current)
            except DeviceError:
                pass
        hotel.tick(db)
    return "OK"


@router.get("/{number}/commands", dependencies=[Depends(bridge_auth)])
def commands(number: str, db: Session = Depends(get_db)):
    """Une commande par ligne : id|sortie|valeur."""
    with hotel.LOCK:
        room = find_room(db, number)
        hotel.tick(db)
        rows = [c for c in db.scalars(select(Command).where(Command.status == "pending").order_by(Command.id))
                if c.device.room_id == room.id]
        lines = []
        for c in rows:
            c.status = "sent"
            lines.append(f"{c.id}|{c.device.type.code}.{c.key}|{c.value}")
        db.commit()
    return "\n".join(lines)


@router.get("/{number}/ack", dependencies=[Depends(bridge_auth)])
def ack(number: str, id: int, ok: int, db: Session = Depends(get_db)):
    with hotel.LOCK:
        room = find_room(db, number)
        cmd = db.get(Command, id)
        if not cmd or cmd.device.room_id != room.id or cmd.status != "sent":
            raise HTTPException(409, "Commande inconnue, expirée ou déjà traitée")
        cmd.status = "confirmed" if ok else "failed"
        device = cmd.device
        value = {"true": True, "false": False}.get(cmd.value, cmd.value)
        if ok:
            device.real_state = {**(device.real_state or {}), cmd.key: value}
            device.real_updated = now()
            db.add(DeviceStatusHistory(device_id=device.id, key=cmd.key, value=str(value), source="real"))
        hotel.log(db, "real", "Réponse du SBC", room.number, device.name, "", cmd.value,
                  "confirmée par le SBC" if ok else "échec signalé par le SBC", cmd.actor)
        db.commit()
    return "OK"
