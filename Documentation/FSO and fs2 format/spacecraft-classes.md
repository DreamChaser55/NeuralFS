NeuralFS accepts the following FreeSpace Port classes for ships, installations and scenery in FSIF missions. Use the exact name on each list item, including any `#` suffix. Only player-flyable classes belong in the player loadout.

The converter generates `ALLOWED_SHIP_CLASSES` from the bullet lines in this file. Keep notes outside the lists. After editing, run `python common/parsers_and_generators/generate_fs_data.py` from the repository root.

# Scenery

- Asteroid

Use `Asteroid` for one stationary, non-colliding rock at a specific position. Use `environment.asteroid_field` for a field of drifting rocks.

# Terran spacecraft classes

## Fighters (prefix GTF)
- GTF Apollo
- GTF Ulysses
- GTF Valkyrie
- GTF Hercules
- GTF Loki
- GTF Angel

## Captured fighters

- SF Dragon#Terrans

The captured Dragon is player-flyable and takes Terran equipment.
	
## Bombers (prefix GTB)
- GTB Athena
- GTB Medusa
- GTB Ursa
- GTB Zeus
	
## Transports (prefix GTT)
- GTT Elysium
- GTT Hunter
	
## Freighters (prefix GTFr)
- GTFr Chronos
- GTFr Poseidon
	
## Cruisers (prefix GTC)
- GTC Fenris
- GTC Leviathan
	
## Destroyers (prefix GTD)
- GTD Orion
	
## Juggernauts (prefix GTD)
- GTD Hades
	
## Installations (prefix GTI)
- GTI Arcadia
- GTI Polaris Pylon
- GTI Polaris Extension

## Asteroid bases

- Terran Asteroid Base

The stock Terran base has two docking bays named `blahblah`. FreeSpace Open warns when it loads the model. Avoid scripted docking that depends on selecting a particular bay by name.
	
## Science Vessels (prefix GTSC)
- GTSC Faustus
	
## Escape Pods (prefix GTEP)
- GTEP Hermes
	
## Support Ships (prefix GTS)
- GTS Centaur
	
## Training Drones (prefix GTDr)
- GTDr Amazon
- GTDr Amazon Advanced
	
## Navigation Buoys (no prefix)
- Terran NavBuoy
- Terran NavBuoy#destroyable

For both factions, the ordinary buoy is a non-colliding navigation marker. The `#destroyable` version uses the cargo object type and can be hit. Use the ordinary class for playtest navigation markers.

## Probes (no prefix)
- Terran Probe

## Sentry Guns (prefix GTSG)
- GTSG Watchdog
- GTSG Cerberus
	
## Cargo Containers (no prefix)
- TC 2
- TSC 2
- TAC 1
- TTC 1

# Vasudan spacecraft classes

## Fighters (prefix PVF)
- PVF Anubis
- PVF Horus
- PVF Seth
- PVF Thoth
	
## Bombers (prefix PVB)
- PVB Amun
- PVB Osiris
- PVB Sekhmet
	
## Transports (prefix PVT)
- PVT Isis
	
## Freighters (prefix PVFr)
- PVFr Bast
- PVFr Ma'at
- PVFr Satis
	
## Cruisers (prefix PVC)
- PVC Aten
	
## Destroyers (prefix PVD)
- PVD Typhon
	
## Installations (prefix PVI)
- PVI Karnak
- PVI Shah Pylon
- PVI Shah Extension

## Station components and bases

- Karnak Reactor
- Vasudan Asteroid Base

## Science vessels (prefix PVSC)

- PVSC Imhotep

## Training drones (prefix PVDr)

- PVDr Jackal

## Navigation buoys

- Vasudan NavBuoy
- Vasudan NavBuoy#destroyable

## Probes

- Vasudan Probe
	
## Escape Pods (prefix PVEP)
- PVEP Ra
	
## Support Ships (prefix PVS)
- PVS Scarab
	
## Sentry Guns (prefix PVSG)
- PVSG Ankh
	
## Cargo Containers (no prefix)
- VC 3
- VAC 4

# Shivan spacecraft classes

## Fighters (prefix SF)
- SF Scorpion
- SF Basilisk
- SF Manticore
- SF Dragon
- SF Gorgon
	
## Bombers (prefix SB)
- SB Shaitan
- SB Nephilim
- SB Seraphim
- SB Nahema
	
## Transports (prefix ST)
- ST Azrael
	
## Freighters (prefix SFr)
- SFr Mephisto
- SFr Asmodeus
	
## Cruisers (prefix SC)
- SC Cain
- SC Lilith
	
## Destroyers (prefix SD)
- SD Demon
	
## Superdestroyers (prefix SD)
- SD Lucifer
	
## Sentry Guns (prefix SSG)
- SSG Trident
	
## Cargo Containers (no prefix)
- SC 5
- SAC 2
