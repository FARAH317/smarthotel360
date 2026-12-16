from . import base as b
from .base import ZoneModule


class Restaurant(ZoneModule):
    code, name = "restaurant", "Restaurant"
    devices = [("MOTION-RES", "motion"), ("LIGHT-REST", "light"), ("TEMP-REST", "temp"),
               ("AC-REST", "ac"), ("SMOKE-REST", "smoke"), ("SIREN-REST", "siren")]
    sim_state = {"motion": {"motion": False}, "light": {"on": False}, "temp": {"temp": 22.0},
                 "ac": {"on": False}, "smoke": {"smoke": False}, "siren": {"on": False}}
    rules = [
        dict(code="light_motion", name="Mouvement → lumière", critical=False, params={},
             description="Mouvement détecté : allumer la lumière. Absence de mouvement : l'éteindre."),
        dict(code="ac_temp", name="Température → climatisation", critical=False, params={"high": 26.0, "low": 24.0},
             description="Au-dessus du seuil haut : activer la climatisation. Au seuil bas ou en dessous : la désactiver. "
                         "Entre les deux : état conservé (évite les allers-retours)."),
        dict(code="smoke_siren", name="Fumée → sirène", critical=True, params={},
             description="Fumée détectée : ouvrir l'alerte et activer la sirène. Fumée absente : clôturer l'alerte ; "
                         "la sirène s'arrête seulement si aucune autre alerte ne la réclame. Non désactivable."),
    ]
    alert_kinds = {"smoke": {"label": "Fumée détectée", "severity": "critical", "drives": "siren"}}
    rule_alert = {"smoke_siren": "smoke"}

    def validate_params(self, code, params):
        if code != "ac_temp":
            return super().validate_params(code, params)
        if set(params) != {"high", "low"}:
            raise ValueError("Paramètres attendus : high et low")
        if not (-20 <= params["low"] <= params["high"] <= 60):
            raise ValueError("Il faut -20 ≤ seuil bas ≤ seuil haut ≤ 60 (°C)")

    def reconcile(self, db, ad, zone):
        motion, temp, smoke = (b.value(db, ad, zone, k) for k in ("motion", "temp", "smoke"))
        if b.enabled(db, zone, "light_motion") and motion is not None:
            b.drive(db, ad, zone, "light", bool(motion))
        rule = b.rule_of(db, zone, "ac_temp")
        if rule and rule.enabled and temp is not None:
            if temp > rule.params["high"]:
                b.drive(db, ad, zone, "ac", True)
            elif temp <= rule.params["low"]:
                b.drive(db, ad, zone, "ac", False)
        if smoke is True:
            b.open_alert(db, ad, zone, self, "smoke", True)
        elif smoke is False:  # un capteur hors ligne (None) ne clôture jamais une alerte
            b.close_alert(db, ad, zone, self, "smoke", "fumée absente")
        self.enforce(db, ad, zone)
