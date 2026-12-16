MODULES RESTAURANT ET PISCINE
=============================

1. EQUIPEMENTS (noms repris tels quels de votre cahier des charges)
   Restaurant : MOTION-RES, LIGHT-REST, TEMP-REST, AC-REST, SMOKE-REST, SIREN-REST
   Piscine    : MOTION-POOL, LIGHT-POOL, TEMP-POOL, LEVEL-POOL, SMOKE-POOL, SIREN-POOL, WARNING-POOL
   Remarque : "LIGHT-REST" (et non LIGHT-RES) est conservé comme demandé.
   Ils sont créés automatiquement au démarrage, y compris sur une base existante. Adresses IP à saisir
   dans "Équipements IoT". Pages : Restaurant, Piscine, Alertes (menu), cloche en haut à droite.

2. REGLES (page de chaque zone, bouton Modifier : administrateur)
   Restaurant
     - Mouvement détecté : lumière ON ; absence de mouvement : lumière OFF.
     - Température > 26 °C : climatisation ON ; <= 24 °C : OFF ; entre 24 et 26 : état conservé.
     - Fumée détectée : alerte + sirène ON ; fumée absente : alerte clôturée, sirène OFF si rien d'autre ne la réclame.
   Piscine
     - Mouvement : éclairage ON / OFF.
     - Fumée : alerte de sécurité + sirène ; fumée absente : alerte clôturée.
     - Niveau < 30 cm : alerte "niveau bas" ; niveau >= 30 cm : alerte clôturée.
     - Température > 30 °C : WARNING-POOL ON ; <= 30 °C : OFF.
   Seuils modifiables. Les règles de fumée sont des règles de sécurité : non désactivables.

3. ALERTES INDEPENDANTES
   Chaque type d'alerte (fumée, niveau bas, température élevée) s'ouvre et se clôture seul, une alerte active à la fois
   par type. Une sortie (sirène, voyant) est pilotée par l'ENSEMBLE des alertes qui la concernent : elle ne
   s'éteint que lorsqu'aucune n'est active. Aujourd'hui seule la fumée pilote la sirène ; si vous voulez que le
   niveau bas la déclenche aussi, un seul réglage dans backend/app/zones/pool.py ("drives": "siren").
   La sirène et le voyant ne peuvent pas être éteints à la main tant qu'une alerte les réclame.
   Un détecteur de fumée hors ligne n'efface jamais une alerte et affiche un bandeau d'avertissement.

4. ARCHITECTURE (backend/app)
   zones/base.py        socle : état, commandes, alertes
   zones/restaurant.py  équipements et règles du restaurant
   zones/pool.py        équipements et règles de la piscine
   zones/service.py     registre, données initiales, mesures, connectivité
   api/zones.py         routes /api/zones, /api/alerts, /api/simulation/zones
   api/bridge_zones.py  pont Packet Tracer /bridge/zones/{restaurant|pool}
   Ajouter une zone = un fichier de module + une ligne dans zones/service.py (MODULES).

5. DONNEES CONSERVEES EN BASE
   Mesures (température, niveau) et états : DeviceStatusHistory. Alertes : table alerts. Événements : events
   (Historique, filtre "Restaurant" ou "Piscine", export CSV/PDF). Simulation et réel sont séparés.

6. PACKET TRACER
   Même principe que les chambres (voir PACKET_TRACER.md) avec packet_tracer/sbc_zone.py, un SBC par zone.
   Ici chaque équipement signale sa présence : un capteur non remonté depuis 15 s est "hors ligne".
   Le script démarre en mode diagnostic ; les conversions (température, fumée, niveau) et l'écriture des
   sorties sont à compléter après lecture des valeurs brutes. NON TESTE dans Packet Tracer.
