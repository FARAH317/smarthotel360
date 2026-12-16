import pytest
from app.core.config import settings

ROOMS = ["101", "102", "103", "104", "105", "201", "202", "203", "204", "205"]
BRIDGE = {"X-Bridge-Token": "jeton-de-test-0123456789"}


def card_of(room):
    return str(int(room[0]) * 1000 + int(room[-1]))


def sim(c, room, **body):
    return c.post(f"/api/simulation/rooms/{room}", json=body)


def state(c, room):
    return c.get(f"/api/rooms/{room}").json()


def test_ten_rooms(client):
    assert [r["number"] for r in client.get("/api/rooms").json()] == ROOMS
    assert len([d for d in client.get("/api/devices").json() if d["room"]]) == 60


@pytest.mark.parametrize("room", ROOMS)
def test_scenarios_1_to_8(client, room):
    sim(client, room, type="motion", value=True)
    assert state(client, room)["light"] is True                      # T1
    sim(client, room, type="motion", value=False)
    assert state(client, room)["light"] is False                     # T2
    assert sim(client, room, type="door", value=True).status_code == 409  # verrouillée
    assert sim(client, room, type="card", card_id=card_of(room)).json()["granted"]  # T5
    s = state(client, room)
    assert s["rfid"] == "valid" and s["locked"] is False             # T7
    sim(client, room, type="door", value=True)
    assert state(client, room)["light"] is True                      # T3
    sim(client, room, type="door", value=False)
    s = state(client, room)
    assert s["light"] is False and s["locked"] is True               # T4 + reverrouillage
    sim(client, room, type="card", card_id=card_of(room))
    assert sim(client, room, type="card", card_id="9999").json()["granted"] is False  # T6
    s = state(client, room)
    assert s["rfid"] == "invalid" and s["locked"] is True            # T8


def test_light_conflict(client):
    sim(client, "101", type="card", card_id="1001")
    sim(client, "101", type="door", value=True)
    sim(client, "101", type="motion", value=True)
    sim(client, "101", type="motion", value=False)
    assert state(client, "101")["light"] is True   # porte encore ouverte
    sim(client, "101", type="motion", value=True)
    sim(client, "101", type="door", value=False)
    assert state(client, "101")["light"] is True   # mouvement encore présent


def test_motion_never_unlocks(client):
    sim(client, "101", type="motion", value=True)
    assert state(client, "101")["locked"] is True
    bad = {"name": "x", "condition": "motion_on", "action": "door_unlock"}
    assert client.post("/api/automation/rules", json=bad).status_code == 422


def test_card_of_other_room_disabled_or_expired(client):
    assert sim(client, "102", type="card", card_id="1001").json()["granted"] is False
    card = client.get("/api/rfid/cards").json()[0]
    client.put(f"/api/rfid/cards/{card['id']}", json={"card_id": "1001", "room_id": card["room_id"],
                                                      "expires_at": "2020-01-01T00:00:00Z"})
    assert sim(client, "101", type="card", card_id="1001").json()["reason"] == "carte expirée"
    client.post(f"/api/rfid/cards/{card['id']}/disable")
    assert sim(client, "101", type="card", card_id="1001").json()["reason"] == "carte désactivée"


def test_offline_and_failed_command(client):
    light = next(d for d in state(client, "101")["devices"] if d["type"] == "light")
    sim(client, "101", type="online", value=False, device_id=light["id"])
    after = next(d for d in state(client, "101")["devices"] if d["type"] == "light")
    assert after["connection"] == "offline"                                  # T9
    r = client.post("/api/rooms/101/light/on")
    assert r.status_code == 409 and "hors ligne" in r.json()["detail"]       # T10
    assert state(client, "101")["light"] is None            # hors ligne = inconnu
    sim(client, "101", type="online", value=True, device_id=light["id"])
    assert state(client, "101")["light"] is False           # la commande n'a rien changé
    events = client.get("/api/events", params={"room": "101"}).json()["events"]
    assert any(e["result"].startswith("échec") for e in events)


def test_cannot_lock_open_door(client):
    sim(client, "101", type="card", card_id="1001")
    sim(client, "101", type="door", value=True)
    assert client.post("/api/rooms/101/door/lock").status_code == 409


def test_security(client):
    client.post("/api/users", json={"username": "manager", "password": "Manager-12345", "role": "Hotel Manager"})
    assert client.post("/api/rooms/101/light/on", headers={"X-Requested-With": ""}).status_code == 403
    client.post("/api/auth/logout")
    assert client.get("/api/rooms").status_code == 401
    client.post("/api/auth/login", json={"username": "manager", "password": "Manager-12345"})
    assert client.get("/api/rooms").status_code == 403            # mot de passe temporaire
    client.post("/api/auth/password", json={"current": "Manager-12345", "new": "Manager-67890"})
    assert client.get("/api/rooms").status_code == 200
    assert client.put("/api/settings", json={"mode": "packet_tracer"}).status_code == 403


def test_exports_and_pages(client):
    sim(client, "101", type="motion", value=True)
    assert "Mouvement détecté" in client.get("/api/events/export.csv").text
    assert client.get("/api/events/export.pdf").content.startswith(b"%PDF")
    assert client.get("/api/dashboard").json()["lights_on"] == 1
    assert client.get("/api/network/status").status_code == 200
    assert client.get("/").status_code == 200


def test_real_mode_requires_sbc_and_confirmation(client):
    sim(client, "101", type="motion", value=True)
    client.put("/api/settings", json={"mode": "packet_tracer"})
    assert client.get("/api/mode").json()["label"] == "PACKET TRACER DISCONNECTED"
    s = state(client, "101")
    assert s["light"] is None and s["connection"] == "offline"   # aucune donnée simulée
    assert client.post("/api/rooms/101/light/on").status_code == 409
    assert sim(client, "101", type="motion", value=True).status_code == 409
    assert client.get("/bridge/101/report").status_code == 401
    assert client.get("/bridge/101/report?light=0", headers=BRIDGE).status_code == 200
    assert client.get("/api/mode").json()["label"] == "PACKET TRACER CONNECTED"
    r = client.post("/api/rooms/101/light/on")
    assert r.status_code == 202 and r.json()["status"] == "pending"
    assert state(client, "101")["light"] is False                # pas de succès anticipé
    cmd_id, key, value = client.get("/bridge/101/commands", headers=BRIDGE).text.split("|")
    assert (key, value) == ("light.on", "true")
    assert client.get(f"/bridge/101/ack?id={cmd_id}&ok=1", headers=BRIDGE).status_code == 200
    assert state(client, "101")["light"] is True
    assert state(client, "101")["door_open"] is None             # jamais remontée = inconnue


def test_real_mode_failure_timeout_and_rfid(client, monkeypatch):
    client.put("/api/settings", json={"mode": "packet_tracer"})
    client.get("/bridge/101/report?light=0&locked=1&door=0&card=0", headers=BRIDGE)
    client.post("/api/rooms/101/light/on")
    cmd_id = client.get("/bridge/101/commands", headers=BRIDGE).text.split("|")[0]
    client.get(f"/bridge/101/ack?id={cmd_id}&ok=0", headers=BRIDGE)
    assert state(client, "101")["light"] is False
    client.get("/bridge/101/report?card=1001", headers=BRIDGE)
    client.get("/bridge/101/report?card=1001", headers=BRIDGE)
    assert len(client.get("/api/rfid/events").json()) == 1       # une seule présentation
    assert "door.locked|false" in client.get("/bridge/101/commands", headers=BRIDGE).text
    monkeypatch.setattr(settings, "command_timeout", -1)
    assert "timeout" in [c["status"] for c in state(client, "101")["commands"]]
    monkeypatch.setattr(settings, "heartbeat_timeout", -1)
    assert state(client, "101")["connection"] == "offline"
