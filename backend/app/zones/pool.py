from . import base as b
from .base import ZoneModule


class Pool(ZoneModule):
    code, name = "pool", "Piscine"
    devices = [("MOTION-POOL", "motion"), ("LIGHT-POOL", "light"), ("TEMP-POOL", "temp"), ("LEVEL-POOL", "level"),
               ("SMOKE-POOL", "smoke"), ("SIREN-POOL", "siren"), ("WARNING-POOL", "warning")]
    sim_state = {"motion": {"motion": False}, "light": {"on": False}, "temp": {"temp": 27.0},
                 "level": {"level": 100.0}, "smoke": {"smoke": False}, "siren": {"on": False},
                 "warning": {"on": False}}
    rules = [
        dict(code="light_motion", name="Mouvement → éclairage", critical=False, params={},
             description="Mouvement détecté : allumer l'éclairage. Absence de mouvement : l'éteindre."),
        dict(code="smoke_alert", name="Fumée → alerte de sécurité", critical=True, params={},
             description="Fumée détectée : ouvrir l'alerte de sécurité et activer la sirène. Fumée absente : clôturer "
                         "cette alerte. Non désactivable."),
        dict(code="level_alert", name="Niveau d'eau bas → alerte", critical=False, params={"min_cm": 30.0},
             description="Niveau strictement inférieur au seuil : créer l'alerte de niveau bas. "
                         "Niveau supérieur ou égal : la clôturer. Sans effet sur la sirène."),
        dict(code="temp_warning", name="Température élevée → voyant", critical=False, params={"max_c": 30.0},
             description="Température strictement supérieure au seuil : allumer WARNING-POOL. "
                         "Inférieure ou égale : l'éteindre."),
    ]
    alert_kinds = {
        "smoke": {"label": "Fumée détectée : alerte de sécurité", "severity": "critical", "drives": "siren"},
        "low_level": {"label": "Niveau d'eau bas", "severity": "warning", "drives": None},
        "high_temp": {"label": "Température de l'eau élevée", "severity": "warning", "drives": "warning"},
    }
    rule_alert = {"smoke_alert": "smoke", "level_alert": "low_level", "temp_warning": "high_temp"}

    def validate_params(self, code, params):
        if code == "level_alert":
            if set(params) != {"min_cm"} or not (0 < params["min_cm"] <= 1000):
                raise ValueError("min_cm doit être compris entre 0 et 1000")
        elif code == "temp_warning":
            if set(params) != {"max_c"} or not (0 <= params["max_c"] <= 100):
                raise ValueError("max_c doit être compris entre 0 et 100")
        else:
            super().validate_params(code, params)

    def reconcile(self, db, ad, zone):
        motion, temp, smoke, level = (b.value(db, ad, zone, k) for k in ("motion", "temp", "smoke", "level"))
        if b.enabled(db, zone, "light_motion") and motion is not None:
            b.drive(db, ad, zone, "light", bool(motion))
        # Chaque type d'alerte est évalué seul : aucun ne clôture ni n'ouvre un autre.
        if smoke is True:
            b.open_alert(db, ad, zone, self, "smoke", True)
        elif smoke is False:
            b.close_alert(db, ad, zone, self, "smoke", "fumée absente")
        rule = b.rule_of(db, zone, "level_alert")
        if rule and rule.enabled and level is not None:
            if level < rule.params["min_cm"]:
                b.open_alert(db, ad, zone, self, "low_level", level, f"Niveau d'eau bas : {level:g} cm")
            else:
                b.close_alert(db, ad, zone, self, "low_level", f"niveau {level:g} cm")
        rule = b.rule_of(db, zone, "temp_warning")
        if rule and rule.enabled and temp is not None:
            if temp > rule.params["max_c"]:
                b.open_alert(db, ad, zone, self, "high_temp", temp, f"Température de l'eau élevée : {temp:g} °C")
            else:
                b.close_alert(db, ad, zone, self, "high_temp", f"température {temp:g} °C")
        self.enforce(db, ad, zone)
