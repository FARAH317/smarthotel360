# SmartHotel 360 - script d'un SBC de zone commune (restaurant ou piscine).
# Meme principe que sbc_room.py. Prerequis : Options > Preferences > Miscellaneous >
# "Enable External Network Access from Device Scripts".
#
# ATTENTION : les formats lus/ecrits sur les broches NE SONT PAS VERIFIES.
# DIAGNOSTIC = True : affiche les valeurs brutes, n'envoie rien, ne commande rien.
from realhttp import *
from gpio import *
from time import *

ZONE = "restaurant"          # "restaurant" ou "pool"
SERVER = "http://127.0.0.1:8000"
TOKEN = "COLLER_ICI_PT_BRIDGE_TOKEN"
DIAGNOSTIC = True

# Broche de chaque equipement (a adapter a votre cablage).
PINS = {"motion": 0, "temp": 1, "smoke": 2, "level": 3, "light": 4, "ac": 5, "siren": 6, "warning": 7}


# ---- A COMPLETER apres lecture du mode diagnostic ---------------------------
# Chaque fonction retourne None tant que le format n'est pas verifie :
# la valeur reste alors "Inconnu" dans l'application (rien n'est invente).
def read_sensor(kind):
    if kind == "motion":
        return 1 if digitalRead(PINS["motion"]) == HIGH else 0
    # temp  : analogRead() -> convertir en degres Celsius selon l'onglet Specifications
    # smoke : seuil de detection a determiner
    # level : conversion en centimetres a determiner
    return None


def read_actuator(kind):
    # Etat reel releu de la sortie (relecture), None si impossible.
    return None


def write_actuator(kind, value):
    # Ecrire la sortie PUIS la relire. Retourner True seulement si la relecture correspond.
    return False
# ----------------------------------------------------------------------------

headers = {"X-Bridge-Token": TOKEN}
reporter, poller, acker = RealHTTPClient(), RealHTTPClient(), RealHTTPClient()
pending_acks = []
SENSORS = ["motion", "smoke", "temp", "level"]
ACTUATORS = ["light", "ac", "siren", "warning"]


def on_done(status, data, reply_header=None):
    if status != 200:
        print("serveur: " + str(status) + " " + str(data))


def on_commands(status, data, reply_header=None):
    if status != 200:
        print("commands: " + str(status) + " " + str(data))
        return
    for line in str(data).split("\n"):
        parts = line.strip().split("|")
        if len(parts) == 3:
            kind = parts[1].split(".")[0]
            pending_acks.append((parts[0], 1 if write_actuator(kind, parts[2] == "true") else 0))


def send_report():
    values = []
    for kind in SENSORS:
        v = read_sensor(kind)
        if v is not None:
            values.append(kind + "=" + str(v))
    for kind in ACTUATORS:
        v = read_actuator(kind)
        if v is not None:
            values.append(kind + "=" + str(v))
    reporter.getWithHeader(SERVER + "/bridge/zones/" + ZONE + "/report?" + "&".join(values), headers)


def main():
    reporter.onDone(on_done)
    poller.onDone(on_commands)
    acker.onDone(on_done)
    while True:
        if DIAGNOSTIC:
            for kind in PINS:
                print(kind + "=" + str(analogRead(PINS[kind])) + " / " + str(digitalRead(PINS[kind])) +
                      " / " + str(customRead(PINS[kind])))
        else:
            send_report()
            sleep(1)
            if pending_acks:
                cmd_id, ok = pending_acks.pop(0)
                acker.getWithHeader(SERVER + "/bridge/zones/" + ZONE + "/ack?id=" + cmd_id + "&ok=" + str(ok), headers)
            poller.getWithHeader(SERVER + "/bridge/zones/" + ZONE + "/commands", headers)
        sleep(2)


if __name__ == "__main__":
    main()
