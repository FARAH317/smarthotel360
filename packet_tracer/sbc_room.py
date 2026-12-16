# SmartHotel 360 - script du SBC d'une chambre (Python de Packet Tracer).
# Copier dans SBC-ROOM-xxx > Programming > nouveau projet Python > main.py
# Prerequis : Options > Preferences > Miscellaneous >
#             "Enable External Network Access from Device Scripts".
from realhttp import *
from gpio import *
from time import *

ROOM = "101"
SERVER = "http://127.0.0.1:8000"
TOKEN = "COLLER_ICI_PT_BRIDGE_TOKEN"

# Broches D0-D3 du SBC (cable "IoT Custom Cable").
PIN_MOTION = 0
PIN_DOOR = 1
PIN_LIGHT = 2
PIN_RFID = 3

# DIAGNOSTIC = True : affiche les valeurs brutes, n'envoie rien, ne commande rien.
# Passer a False UNIQUEMENT apres avoir verifie les fonctions parse_* et write_*
# avec l'onglet "Specifications" de chaque appareil.
DIAGNOSTIC = True


# ---- A VERIFIER dans votre Packet Tracer (formats NON verifies) -------------
# Retourner None quand la valeur ne peut pas etre lue : elle restera "Inconnu".
def parse_motion():
    return 1 if digitalRead(PIN_MOTION) == HIGH else 0

def parse_door():
    # retourne (ouverte, verrouillee)
    return (None, None)

def parse_light():
    raw = str(customRead(PIN_LIGHT))
    if raw in ("0", "2"):
        return 0 if raw == "0" else 1
    return None

def parse_rfid_card():
    # format suppose "etat,identifiant"
    parts = str(customRead(PIN_RFID)).split(",")
    if len(parts) == 2:
        return parts[1]
    return None

def write_output(name, value):
    # Retourne True seulement si l'ecriture a pu etre relue et correspond.
    if name == "light.on":
        wanted = "2" if value == "true" else "0"
        customWrite(PIN_LIGHT, wanted)
        sleep(0.5)
        return str(customRead(PIN_LIGHT)) == wanted
    # door.locked et rfid.status : completer apres lecture des Specifications.
    return False
# ----------------------------------------------------------------------------

headers = {"X-Bridge-Token": TOKEN}
reporter = RealHTTPClient()
poller = RealHTTPClient()
acker = RealHTTPClient()
pending_acks = []

def on_report(status, data, reply_header=None):
    if status != 200:
        print("report refuse: " + str(status) + " " + str(data))

def on_commands(status, data, reply_header=None):
    if status != 200:
        print("commands: " + str(status) + " " + str(data))
        return
    for line in str(data).split("\n"):
        parts = line.strip().split("|")
        if len(parts) == 3:
            ok = write_output(parts[1], parts[2])
            pending_acks.append((parts[0], 1 if ok else 0))

def on_ack(status, data, reply_header=None):
    if status != 200:
        print("ack refuse: " + str(status) + " " + str(data))

def send_report():
    door = parse_door()
    values = [("motion", parse_motion()), ("door", door[0]), ("locked", door[1]),
              ("light", parse_light()), ("card", parse_rfid_card())]
    query = "&".join([k + "=" + str(v) for k, v in values if v is not None])
    reporter.getWithHeader(SERVER + "/bridge/" + ROOM + "/report?" + query, headers)

def main():
    pinMode(PIN_MOTION, IN)
    reporter.onDone(on_report)
    poller.onDone(on_commands)
    acker.onDone(on_ack)
    while True:
        if DIAGNOSTIC:
            print("motion=" + str(digitalRead(PIN_MOTION)) +
                  " | door=" + str(customRead(PIN_DOOR)) +
                  " | light=" + str(customRead(PIN_LIGHT)) +
                  " | rfid=" + str(customRead(PIN_RFID)))
        else:
            send_report()
            sleep(1)
            if pending_acks:
                cmd_id, ok = pending_acks.pop(0)
                acker.getWithHeader(SERVER + "/bridge/" + ROOM + "/ack?id=" + cmd_id + "&ok=" + str(ok), headers)
            poller.getWithHeader(SERVER + "/bridge/" + ROOM + "/commands", headers)
        sleep(2)

if __name__ == "__main__":
    main()
