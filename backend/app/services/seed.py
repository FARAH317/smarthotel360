"""Initialisation idempotente : 10 chambres, équipements, règles, topologie connue."""
import secrets
from sqlalchemy import select
from ..core.config import ROOT, settings
from ..core.security import hash_password
from ..models import (AutomationRule, Device, DeviceType, NetworkDevice, NetworkInterface, RFIDCard, Role, Room,
                      SystemSetting, User)

ROOMS = ["101", "102", "103", "104", "105", "201", "202", "203", "204", "205"]
TYPES = [("sbc", "Contrôleur SBC", "SBC-ROOM-"), ("motion", "Détecteur de mouvement", "MOTION-"),
         ("door", "Porte (capteur et serrure)", "DOOR-"), ("light", "Lampe intelligente", "LIGHT-"),
         ("rfid", "Lecteur RFID", "RFID-READER-"), ("card", "Carte RFID", "CARTE-")]
SIM_STATE = {"motion": {"motion": False}, "door": {"open": False, "locked": True},
             "light": {"on": False}, "rfid": {"status": "waiting"}}
RULES = [
    ("Mouvement → lampe allumée", "motion_on", "light_on", "C1 : allume la lampe quand un mouvement est détecté."),
    ("Aucun mouvement → lampe éteinte", "motion_off", "light_off", "C2 : éteint la lampe, sauf si une règle « allumer » est encore active."),
    ("Porte ouverte → lampe allumée", "door_open", "light_on", "C10 : allume la lampe tant que la porte est ouverte."),
    ("Porte fermée → lampe éteinte", "door_closed", "light_off", "C11 : éteint la lampe, sauf si un mouvement est détecté."),
    ("RFID valide → déverrouiller", "rfid_valid", "door_unlock", "C8 : carte vérifiée en base de données."),
    ("RFID refusé → verrouiller", "rfid_invalid", "door_lock", "C9 : toute carte refusée verrouille la porte."),
]


def seed(db):
    if db.scalars(select(Room)).first():
        return
    admin, manager = Role(name="Administrator"), Role(name="Hotel Manager")
    db.add_all([admin, manager])
    db.flush()
    password = settings.admin_temp_password
    if not password:
        password = secrets.token_urlsafe(9)
        (ROOT / "data").mkdir(exist_ok=True)
        (ROOT / "data" / "admin_initial_password.txt").write_text(
            f"Compte : admin\nMot de passe temporaire : {password}\nSupprimez ce fichier après la 1re connexion.\n",
            encoding="utf-8")
    db.add(User(username="admin", password_hash=hash_password(password), role_id=admin.id))

    types = {}
    for code, label, _ in TYPES:
        types[code] = DeviceType(code=code, label=label)
        db.add(types[code])
    db.flush()
    for number in ROOMS:
        room = Room(number=number, floor=int(number[0]))
        db.add(room)
        db.flush()
        for code, _, prefix in TYPES:
            db.add(Device(name=prefix + number, type_id=types[code].id, room_id=room.id,
                          ip_address="192.168.20.101" if prefix + number == "SBC-ROOM-101" else None,
                          sim_state=dict(SIM_STATE.get(code, {}))))
        # 1001 : identifiant confirmé de la 101. Les autres sont des valeurs de test modifiables.
        db.add(RFIDCard(card_id=str(int(number[0]) * 1000 + int(number[-1])), room_id=room.id))
    for name, cond, action, desc in RULES:
        db.add(AutomationRule(name=name, condition=cond, action=action, description=desc))

    network = [
        ("R-HOTEL", "Routeur", "Routage inter-VLAN (sous-interfaces)",
         [(f"VLAN {v}", v, f"192.168.{v}.1") for v in (10, 20, 30, 40)]),
        ("SW-HOTEL", "Switch", "Fa0/1 trunk ; Fa0/2 serveur ; Fa0/3-4 AP IoT ; Fa0/5 AP-GUEST ; Fa0/6-7 PC ; Fa0/8 lecteur 101", []),
        ("SRV-IOT", "Serveur IoT", "HTTP activé", [("FastEthernet0", 40, "192.168.40.10")]),
        ("AP-GUEST", "Point d'accès", "", [("Port 0", 30, None)]),
        ("AP-FLOOR1", "Point d'accès", "SSID HOTEL-IOT-F1", [("Port 0", 20, None)]),
        ("AP-FLOOR2", "Point d'accès", "SSID HOTEL-IOT-F2 (à vérifier)", [("Port 0", 20, None)]),
    ]
    for name, kind, notes, interfaces in network:
        db.add(NetworkDevice(name=name, kind=kind, notes=notes, interfaces=[
            NetworkInterface(name=n, vlan=v, ip_address=ip) for n, v, ip in interfaces]))
    for key, value in {"mode": "simulation", "auto_lock_on_close": "true", "lamp_watts": "9"}.items():
        db.add(SystemSetting(key=key, value=value))
    db.commit()
