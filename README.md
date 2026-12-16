SMARTHOTEL 360 - Intelligent Hotel Management System
=====================================================

1. DEMARRAGE (Windows 10, Python 3.12)
   powershell -ExecutionPolicy Bypass -File scripts\start.ps1
   Puis ouvrir http://127.0.0.1:8000 (documentation Swagger : /docs).
   La 1re installation des dépendances nécessite Internet ; l'interface fonctionne ensuite hors ligne.

   Compte : admin
   Mot de passe temporaire : data\admin_initial_password.txt (ou ADMIN_TEMP_PASSWORD dans .env,
   à définir AVANT le premier démarrage). Changement obligatoire à la première connexion.

2. TESTS
   .\.venv\Scripts\python.exe -m pytest backend\tests -q

3. LES DEUX MODES (page Réglages)
   SIMULATION (par défaut) : 10 chambres simulées, banc de test dans chaque page chambre.
   PACKET TRACER : données remontées par les SBC. Voir docs\PACKET_TRACER.md.
   Les états et les accès des deux modes sont stockés séparément.

3b. MODE MANUEL / AUTOMATIQUE (bouton en haut de page, mémorisé dans le navigateur)
   MANUEL : boutons de commande (lampe, serrure) et banc de simulation (mouvement, porte, carte, température...).
   AUTOMATIQUE : on saisit seulement l'identifiant RFID (page chambre) ; le scénario joue carte -> déverrouillage ->
   ouverture -> mouvement -> lampe -> fermeture -> extinction, via les règles du backend.
   Restaurant / Piscine : bouton « Lancer le scénario » (mouvement, température, fumée, niveau d'eau).
   Chaque page chambre / zone affiche une scène animée : lampe, porte, serrure, lecteur RFID, détecteur, clim, sirène, bassin.

4. IDENTIFIANTS RFID DE TEST
   101..105 = 1001..1005 ; 201..205 = 2001..2005.
   Seul 1001 vient de votre cahier des charges ; modifiez les autres dans "Accès RFID".

5. REGLES ET PRIORITES
   - "Allumer" l'emporte sur "éteindre" : la lampe reste allumée tant qu'un mouvement OU une porte
     ouverte le demande (résout le conflit C2 / C10).
   - "Verrouiller" l'emporte sur "déverrouiller".
   - Seule une carte valide peut déclencher un déverrouillage automatique (règle non modifiable).
   - Reverrouillage à la fermeture de la porte : option dans Réglages.
   - Une commande manuelle de lampe reste jusqu'au prochain événement de capteur.
   - Commandes manuelles (lampe, serrure) : Administrator et Hotel Manager, toujours journalisées.
   - Hotel Manager : consultation, commandes, occupation, désactivation d'une carte, simulation.
     Administrator : en plus, cartes, règles, équipements, réseau, comptes, réglages.

6. STRUCTURE
   backend/app/adapters   IoTDeviceAdapter, SimulationAdapter, PacketTracerAdapter
   backend/app/services   automatisation, contrôle d'accès, données initiales
   backend/app/api        routes REST et pont /bridge
   backend/migrations     migrations Alembic (appliquées au démarrage)
   backend/app/zones      modules Restaurant et Piscine (voir docs\RESTAURANT_PISCINE.md)
   frontend/              interface web (bibliothèques incluses)
   packet_tracer/         script du SBC

7. RESTAURANT ET PISCINE
   Voir docs\RESTAURANT_PISCINE.md (équipements, règles, alertes indépendantes, architecture).

8. LIMITES CONNUES
   - Restaurant et piscine : les conversions des capteurs Packet Tracer sont à compléter (script en diagnostic).
   - Le mode Packet Tracer n'a PAS été testé dans Packet Tracer (seulement avec un SBC simulé par les tests).
   - Actualisation périodique (3 s), pas de WebSocket.
   - SQLite par défaut. PostgreSQL : changer DATABASE_URL et installer un pilote ; non testé.
   - Heures des exports en UTC.
   - L'application est prévue pour un usage local (127.0.0.1), sans HTTPS.
   - L'infrastructure réseau est affichée "non vérifié" : l'application ne la sonde pas.
   - Consommation : estimation (durée d'allumage x puissance supposée).
