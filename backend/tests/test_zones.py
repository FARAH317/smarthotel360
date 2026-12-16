import pytest
from app.core.config import settings
from app.zones.service import MODULES

BRIDGE = {"X-Bridge-Token": "jeton-de-test-0123456789"}


def sim(c, zone, **body):
    return c.post(f"/api/simulation/zones/{zone}", json=body)


def z(c, zone):
    return c.get(f"/api/zones/{zone}").json()


def dev(c, zone, kind):
    return next(d for d in z(c, zone)["devices"] if d["type"] == kind)


def alerts(c, zone, active=True):
    return [a["kind"] for a in c.get("/api/alerts", params={"zone": zone, "active": active}).json()]


def test_equipment_names(client):
    names = {d["name"] for d in client.get("/api/devices").json() if d["zone"]}
    assert names == {"MOTION-RES", "LIGHT-REST", "TEMP-REST", "AC-REST", "SMOKE-REST", "SIREN-REST",
                     "MOTION-POOL", "LIGHT-POOL", "TEMP-POOL", "LEVEL-POOL", "SMOKE-POOL", "SIREN-POOL",
                     "WARNING-POOL"}
    assert [x["name"] for x in client.get("/api/zones").json()] == ["Restaurant", "Piscine"]


@pytest.mark.parametrize("zone", ["restaurant", "pool"])
def test_light_follows_motion(client, zone):
    sim(client, zone, type="motion", value=True)
    assert z(client, zone)["values"]["light"] is True
    sim(client, zone, type="motion", value=False)
    assert z(client, zone)["values"]["light"] is False


def test_restaurant_ac_hysteresis(client):
    sim(client, "restaurant", type="temp", value=26.0)          # pas strictement supérieur
    assert z(client, "restaurant")["values"]["ac"] is False
    sim(client, "restaurant", type="temp", value=26.1)
    assert z(client, "restaurant")["values"]["ac"] is True
    sim(client, "restaurant", type="temp", value=25.0)          # zone intermédiaire : état conservé
    assert z(client, "restaurant")["values"]["ac"] is True
    sim(client, "restaurant", type="temp", value=24.0)          # <= 24 : désactivée
    assert z(client, "restaurant")["values"]["ac"] is False
    sim(client, "restaurant", type="temp", value=25.0)          # toujours conservé
    assert z(client, "restaurant")["values"]["ac"] is False


def test_restaurant_smoke_siren(client):
    sim(client, "restaurant", type="smoke", value=True)
    assert z(client, "restaurant")["values"]["siren"] is True and alerts(client, "restaurant") == ["smoke"]
    sim(client, "restaurant", type="smoke", value=False)
    assert z(client, "restaurant")["values"]["siren"] is False and alerts(client, "restaurant") == []
    assert alerts(client, "restaurant", active=False) == ["smoke"]


def test_pool_alerts_are_independent(client):
    sim(client, "pool", type="level", value=29.9)
    assert alerts(client, "pool") == ["low_level"]
    assert z(client, "pool")["values"]["siren"] is False             # le niveau bas ne déclenche pas la sirène
    sim(client, "pool", type="smoke", value=True)
    assert sorted(alerts(client, "pool")) == ["low_level", "smoke"] and z(client, "pool")["values"]["siren"] is True
    sim(client, "pool", type="smoke", value=False)                    # clôture la fumée seulement
    assert alerts(client, "pool") == ["low_level"]
    assert z(client, "pool")["values"]["siren"] is False
    sim(client, "pool", type="level", value=30.0)                     # >= 30 : clôture
    assert alerts(client, "pool") == []


def test_siren_stays_on_while_another_alert_requires_it(client, monkeypatch):
    """Si un second type d'alerte réclame la sirène, la fin de la fumée ne l'éteint pas."""
    monkeypatch.setitem(MODULES["pool"].alert_kinds["low_level"], "drives", "siren")
    sim(client, "pool", type="level", value=10)
    sim(client, "pool", type="smoke", value=True)
    sim(client, "pool", type="smoke", value=False)
    assert alerts(client, "pool") == ["low_level"]
    assert z(client, "pool")["values"]["siren"] is True
    sim(client, "pool", type="level", value=50)
    assert z(client, "pool")["values"]["siren"] is False


def test_pool_temperature_warning(client):
    sim(client, "pool", type="temp", value=30.0)
    assert z(client, "pool")["values"]["warning"] is False
    sim(client, "pool", type="temp", value=30.1)
    assert z(client, "pool")["values"]["warning"] is True and alerts(client, "pool") == ["high_temp"]
    sim(client, "pool", type="temp", value=30.0)
    assert z(client, "pool")["values"]["warning"] is False and alerts(client, "pool") == []


def test_manual_commands_and_guards(client):
    assert client.post("/api/zones/restaurant/light/on").status_code == 200
    assert z(client, "restaurant")["values"]["light"] is True
    assert client.post("/api/zones/restaurant/ac/on").status_code == 200
    assert client.post("/api/zones/restaurant/warning/on").status_code == 404   # pas de voyant au restaurant
    sim(client, "restaurant", type="smoke", value=True)
    r = client.post("/api/zones/restaurant/siren/off")
    assert r.status_code == 409 and "alerte" in r.json()["detail"]
    assert z(client, "restaurant")["values"]["siren"] is True
    events = client.get("/api/events", params={"room": "Restaurant"}).json()["events"]
    kinds = [e["kind"] for e in events]
    assert "Alerte ouverte" in kinds and any(k.startswith("Commande manuelle") for k in kinds)


def test_offline_and_blind_smoke(client):
    smoke = dev(client, "pool", "smoke")
    sim(client, "pool", type="smoke", value=True)
    sim(client, "pool", type="online", value=False, device_id=smoke["id"])
    state = z(client, "pool")
    assert state["smoke_blind"] is True and alerts(client, "pool") == ["smoke"]   # l'alerte n'est pas effacée
    assert sim(client, "pool", type="smoke", value=False).status_code == 409
    siren = dev(client, "pool", "siren")
    sim(client, "pool", type="online", value=False, device_id=siren["id"])
    assert client.post("/api/zones/pool/siren/on").status_code == 409             # aucun faux succès


def test_rules_management(client):
    rules = {r["code"]: r for r in z(client, "restaurant")["rules"]}
    assert client.put(f"/api/zones/rules/{rules['smoke_siren']['id']}", json={"enabled": False}).status_code == 422
    ac = rules["ac_temp"]["id"]
    assert client.put(f"/api/zones/rules/{ac}", json={"enabled": True, "params": {"high": 20, "low": 24}}).status_code == 422
    assert client.put(f"/api/zones/rules/{ac}", json={"enabled": True, "params": {"high": 28, "low": 25}}).status_code == 200
    sim(client, "restaurant", type="temp", value=27)
    assert z(client, "restaurant")["values"]["ac"] is False
    client.put(f"/api/zones/rules/{ac}", json={"enabled": False})
    sim(client, "restaurant", type="temp", value=35)
    assert z(client, "restaurant")["values"]["ac"] is False
    pool = {r["code"]: r for r in z(client, "pool")["rules"]}
    sim(client, "pool", type="level", value=5)
    assert alerts(client, "pool") == ["low_level"]
    client.put(f"/api/zones/rules/{pool['level_alert']['id']}", json={"enabled": False})
    assert alerts(client, "pool") == []                                           # désactiver clôture l'alerte
    client.post("/api/users", json={"username": "mgr", "password": "Manager-12345", "role": "Hotel Manager"})
    client.post("/api/auth/logout")
    client.post("/api/auth/login", json={"username": "mgr", "password": "Manager-12345"})
    client.post("/api/auth/password", json={"current": "Manager-12345", "new": "Manager-67890"})
    assert client.put(f"/api/zones/rules/{ac}", json={"enabled": True}).status_code == 403


def test_validation(client):
    assert sim(client, "pool", type="temp", value=900).status_code == 422
    assert sim(client, "pool", type="temp", value=True).status_code == 422
    assert sim(client, "pool", type="motion", value=3.5).status_code == 422
    assert sim(client, "nowhere", type="motion", value=True).status_code == 404
    assert client.post("/api/zones/pool/light/maybe").status_code == 404


def test_history_and_dashboard(client):
    sim(client, "pool", type="temp", value=28.5)
    sim(client, "pool", type="temp", value=31)
    sim(client, "pool", type="level", value=20)
    h = client.get("/api/zones/pool/history").json()
    assert [p["v"] for p in h["temp"]][:2] == [28.5, 31.0] and h["level"][0]["v"] == 20.0
    d = client.get("/api/dashboard").json()
    assert d["alerts_active"] == 2 and {x["code"] for x in d["zones"]} == {"restaurant", "pool"}
    assert d["lights_on"] == 0 and d["energy_total_wh"] == 0     # les lampes de zone ne comptent pas
    sim(client, "pool", type="motion", value=True)
    assert client.get("/api/dashboard").json()["energy_total_wh"] == 0


def test_real_mode_zone_bridge(client, monkeypatch):
    client.put("/api/settings", json={"mode": "packet_tracer"})
    s = z(client, "pool")
    assert all(not d["state"] for d in s["devices"]) and s["values"]["temp"] is None   # rien de simulé
    assert client.get("/bridge/zones/pool/report?smoke=0", headers=BRIDGE).status_code == 200
    assert dev(client, "pool", "smoke")["connection"] == "online"
    assert dev(client, "pool", "siren")["connection"] == "offline"                    # n'a jamais rapporté
    assert client.post("/api/zones/pool/siren/on").status_code == 409
    client.get("/bridge/zones/pool/report?siren=0&light=0&warning=0&temp=29&level=50&motion=0", headers=BRIDGE)
    client.get("/bridge/zones/pool/report?smoke=1", headers=BRIDGE)
    assert alerts(client, "pool") == ["smoke"]
    assert z(client, "pool")["values"]["siren"] is False                              # commande seulement en attente
    cmds = client.get("/bridge/zones/pool/commands", headers=BRIDGE).text.split("\n")
    cid, key, val = cmds[0].split("|")
    assert (key, val) == ("siren.on", "true")
    assert client.get(f"/bridge/zones/pool/ack?id={cid}&ok=1", headers=BRIDGE).status_code == 200
    assert z(client, "pool")["values"]["siren"] is True
    assert client.get("/bridge/zones/pool/report?smoke=0", headers=BRIDGE).status_code == 200
    assert alerts(client, "pool") == []
    assert client.get("/bridge/zones/pool/commands", headers=BRIDGE).text.split("|")[1:] == ["siren.on", "false"]
    monkeypatch.setattr(settings, "heartbeat_timeout", -1)
    assert dev(client, "pool", "temp")["connection"] == "offline"
    assert z(client, "pool")["values"]["temp"] is None
    assert client.get("/bridge/zones/pool/report?smoke=0").status_code == 401


def test_siren_reasserted_by_safety_loop(client):
    """Une alerte active réclame sa sirène : une commande échouée est retentée par le filet de sécurité."""
    client.put("/api/settings", json={"mode": "packet_tracer"})
    client.get("/bridge/zones/restaurant/report?siren=0&smoke=0", headers=BRIDGE)
    client.get("/bridge/zones/restaurant/report?smoke=1", headers=BRIDGE)
    cid = client.get("/bridge/zones/restaurant/commands", headers=BRIDGE).text.split("|")[0]
    client.get(f"/bridge/zones/restaurant/ack?id={cid}&ok=0", headers=BRIDGE)       # le contrôleur échoue
    assert z(client, "restaurant")["values"]["siren"] is False
    from app.database import SessionLocal
    from app.models import Command
    with SessionLocal() as db:
        for c in db.query(Command):
            c.created_at = c.created_at.replace(year=2020)                          # fin du délai d'attente
        db.commit()
    z(client, "restaurant")                                                           # un rafraîchissement suffit
    assert client.get("/bridge/zones/restaurant/commands", headers=BRIDGE).text.endswith("siren.on|true")
