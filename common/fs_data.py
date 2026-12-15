# fs_data.py
# Central repository for FSO token lists and allowed values.
# GENERATED FROM DOCUMENTATION. DO NOT EDIT MANUALLY.

from typing import Set

# Teams
ALLOWED_TEAMS = {'Friendly', 'Hostile', 'Unknown'}

# Message Priorities
ALLOWED_PRIORITIES = {'High', 'Low', 'Normal'}

# AI Classes
ALLOWED_AI_CLASSES = {'Captain', 'Colonel', 'Coward', 'General', 'Lieutenant', 'Major'}

# Music
ALLOWED_MUSIC_MISSION = {'1: Genesis', '2: Exodus', '3: Leviticus', '4: Numbers', '5: Deuteronomy', '6: Joshua', '7: Revelation', 'FS1-10: Darkside', 'FS1-1: Fortress', 'FS1-2: March', 'FS1-3: Chaser', 'FS1-4: Worlds Apart', 'FS1-5: Spook', 'FS1-6: Haunted', 'FS1-7: Marauder', 'FS1-8: Strike', 'FS1-9: Monolith', 'None'}

ALLOWED_MUSIC_BRIEFING = {'Brief1', 'Brief2', 'Brief3', 'Brief4', 'Brief5', 'Brief6', 'Brief7', 'FS1-BRIEF1', 'FS1-BRIEF2', 'FS1-BRIEF3', 'FS1-BRIEF4', 'FS1-BRIEF5', 'FS1-BRIEF6', 'FS1-BRIEF7', 'None'}

# Nebula Patterns (Full Nebula)
ALLOWED_NEBULA_PATTERNS = {'nbackblue', 'nbackblue1', 'nbackblue2', 'nbackcyan', 'nbackgreen', 'nbackorange', 'nbackpurp1', 'nbackpurp2', 'nbackred', 'nbackyellow', 'nblackblack'}

# Nebula Poofs (Full Nebula)
ALLOWED_NEBULA_POOFS = {'PoofGreen01', 'PoofGreen02', 'PoofPurp01', 'PoofPurp02', 'PoofRed01', 'PoofRed02'}

# Nebula Lightning Storm tokens (Full Nebula)
ALLOWED_NEBULA_STORMS = {'none', 's_active', 's_emp', 's_medium', 's_standard'}

# Background Bitmaps - Suns
ALLOWED_SUNS = {'SunAdharaA', 'SunAdharaB', 'SunAlbireoAa', 'SunAlbireoAb', 'SunAlbireoB', 'SunAldebaranA', 'SunAldebaranB', 'SunAlphaAquilae', 'SunAlphaCentauriA', 'SunAlphaCentauriB', 'SunAlphaCrucisAa', 'SunAlphaCrucisAb', 'SunAlphardA', 'SunAlphardB', 'SunAntaresB', 'SunBetaAquilaeA', 'SunBetaAquilaeBa', 'SunBetaAquilaeBb', 'SunBetaHydri', 'SunBetelgeuse', 'SunBlue', 'SunCapellaA', 'SunCapellaB', 'SunCapellaC', 'SunDeltaSerpentis', 'SunGammaDraconis', 'SunGold', 'SunGreen', 'SunMintakaB', 'SunMintakaCa', 'SunMintakaCb', 'SunMirfak', 'SunNaos', 'SunPhiEridaniA', 'SunPhiEridaniB', 'SunPolarisAa', 'SunPolarisAb', 'SunPolarisB', 'SunProcyonA', 'SunProcyonB', 'SunRed', 'SunSiriusA', 'SunSiriusB', 'SunSol', 'SunVega', 'SunViolet', 'SunWhite'}

# Background Bitmaps - Planets
ALLOWED_PLANETS = {'Capella1', 'Capella1-1', 'Capella1-1b', 'Capella1b', 'Capella2', 'Capella2-1', 'Capella2-1b', 'Capella2b', 'Capella3', 'Capella3-1', 'Capella4', 'Capella4-1', 'planeta1', 'planetb', 'planetc', 'planetd', 'planete', 'planetf', 'planetg', 'planeth'}

# Background Bitmaps - Nebulae
ALLOWED_NEBULAE_BITMAPS = {'dneb01', 'dneb02', 'dneb03', 'dneb04', 'dneb05', 'dneb06', 'dneb07', 'dneb08', 'dneb09', 'dneb10', 'dneb11', 'dneb12', 'dneb13', 'dneb14', 'dneb15', 'dneb16', 'dneb17', 'dneb18', 'neb01', 'neb02', 'neb03', 'neb04', 'neb05', 'neb06', 'neb07', 'neb08', 'neb09', 'neb10', 'neb11', 'neb12', 'neb13', 'neb14', 'neb15', 'neb16', 'neb17', 'neb18'}

# Combined Backgrounds
ALLOWED_BACKGROUNDS = ALLOWED_SUNS | ALLOWED_PLANETS | ALLOWED_NEBULAE_BITMAPS

# Anchor Tokens (Wildcards)
ALLOWED_ANCHORS_TOKENS = {'<any friendly player>', '<any friendly>', '<any hostile>', '<any unknown>', '<any wingman>'}

# Arrival Methods (arrival_method field on ships and wings)
ALLOWED_ARRIVAL_METHODS = {'Above ship', 'Below ship', 'Docking Bay', 'Hyperspace', 'In back of ship', 'In front of ship', 'Near Ship', 'To left of ship', 'To right of ship'}

# Departure Methods (departure_method field on ships and wings)
ALLOWED_DEPARTURE_METHODS = {'Docking Bay', 'Hyperspace'}

# Weapons - Primary
ALLOWED_PRIMARY_WEAPONS = {'Avenger', 'Banshee', 'D-Advanced', 'Disruptor', 'Flail', 'ML-16 Laser', 'Prometheus', 'Shivan Heavy Laser', 'Shivan Light Laser', 'Shivan Mega Laser', 'Shivan Uber Laser', 'Training', 'Vasudan Light Laser'}

# Weapons - Secondary
ALLOWED_SECONDARY_WEAPONS = {'Barracuda', 'D-Missile', 'D-Missile#Shivan', 'Enemy MX-50', 'Fang', 'Fury', 'Fury#Shivan', 'Harbinger', 'Harbinger#Shivan', 'Hornet', 'Hornet#Shivan', 'Interceptor', 'Interceptor#Shivan', 'MX-50', 'MX-50#Shivan', 'Phoenix V', 'Phoenix V#Shivan', 'Stiletto', 'Stiletto#Shivan', 'Synaptic', 'Synaptic#Shivan', 'Tsunami', 'Tsunami#Shivan', 'Unknown Bomb', 'Unknown Megabomb'}

# Combined Weapons
ALLOWED_WEAPONS = ALLOWED_PRIMARY_WEAPONS | ALLOWED_SECONDARY_WEAPONS

# --- 1. Spacecraft Classes ---
ALLOWED_SHIP_CLASSES = {'Asteroid', 'GTB Athena', 'GTB Medusa', 'GTB Ursa', 'GTB Zeus', 'GTC Fenris', 'GTC Leviathan', 'GTD Hades', 'GTD Orion', 'GTDr Amazon', 'GTDr Amazon Advanced', 'GTEP Hermes', 'GTF Angel', 'GTF Apollo', 'GTF Hercules', 'GTF Loki', 'GTF Ulysses', 'GTF Valkyrie', 'GTFr Chronos', 'GTFr Poseidon', 'GTI Arcadia', 'GTI Polaris Extension', 'GTI Polaris Pylon', 'GTS Centaur', 'GTSC Faustus', 'GTSG Cerberus', 'GTSG Watchdog', 'GTT Elysium', 'GTT Hunter', 'Karnak Reactor', 'PVB Amun', 'PVB Osiris', 'PVB Sekhmet', 'PVC Aten', 'PVD Typhon', 'PVDr Jackal', 'PVEP Ra', 'PVF Anubis', 'PVF Horus', 'PVF Seth', 'PVF Thoth', 'PVFr Bast', "PVFr Ma'at", 'PVFr Satis', 'PVI Karnak', 'PVI Shah Extension', 'PVI Shah Pylon', 'PVS Scarab', 'PVSC Imhotep', 'PVSG Ankh', 'PVT Isis', 'SAC 2', 'SB Nahema', 'SB Nephilim', 'SB Seraphim', 'SB Shaitan', 'SC 5', 'SC Cain', 'SC Lilith', 'SD Demon', 'SD Lucifer', 'SF Basilisk', 'SF Dragon', 'SF Dragon#Terrans', 'SF Gorgon', 'SF Manticore', 'SF Scorpion', 'SFr Asmodeus', 'SFr Mephisto', 'SSG Trident', 'ST Azrael', 'TAC 1', 'TC 2', 'TSC 2', 'TTC 1', 'Terran Asteroid Base', 'Terran NavBuoy', 'Terran NavBuoy#destroyable', 'Terran Probe', 'VAC 4', 'VC 3', 'Vasudan Asteroid Base', 'Vasudan NavBuoy', 'Vasudan NavBuoy#destroyable', 'Vasudan Probe'}

# Object types used by SEXPs such as is-ship-type.
ALLOWED_SHIP_TYPES = {'AWACS', 'Bomber', 'Capital', 'Cargo', 'Corvette', 'Cruiser', 'Drydock', 'Escape Pod', 'Fighter', 'Fighter/Bomber', 'Freighter', 'Gas Miner', 'Knossos Device', 'Navbuoy', 'Sentry Gun', 'Super Cap', 'Support', 'Transport'}

# Ship class properties from ship_tables.txt and its POF model references.
SHIP_CLASS_METADATA = {
    'Asteroid': {
        'role': 'navbuoy', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
    },
    'GTB Athena': {
        'role': 'bomber', 'playable': True, 'fighter_bomber': True,
        'hardpoints': {'primary': 2, 'secondary': 2}, 'secondary_capacities': [80, 80],
        'forward_speed': 60.0,
        'bounding_box': {'min': [-8.6, -2.6, -15.0], 'max': [8.6, 4.6, 8.5]},
        'dockpoints': {'rearming dock'},
        'subsystems': {'communications', 'engine 1', 'engine 2', 'navigation', 'sensors', 'weapons'},
    },
    'GTB Medusa': {
        'role': 'bomber', 'playable': True, 'fighter_bomber': True,
        'hardpoints': {'primary': 1, 'secondary': 3}, 'secondary_capacities': [40, 80, 80],
        'forward_speed': 50.0,
        'dockpoints': {'bomber dock'},
        'subsystems': {'communications', 'engine', 'navigation', 'sensors', 'turret01a', 'weapons'},
    },
    'GTB Ursa': {
        'role': 'bomber', 'playable': True, 'fighter_bomber': True,
        'hardpoints': {'primary': 2, 'secondary': 3}, 'secondary_capacities': [80, 80, 80],
        'forward_speed': 45.0,
        'dockpoints': {'bomber dock'},
        'subsystems': {'b05-turreta', 'communications', 'engine', 'navigation', 'sensors', 'weapons'},
    },
    'GTB Zeus': {
        'role': 'bomber', 'playable': True, 'fighter_bomber': True,
        'hardpoints': {'primary': 2, 'secondary': 3}, 'secondary_capacities': [40, 40, 40],
        'forward_speed': 55.0,
        'dockpoints': {'bomber dock'},
        'subsystems': {'communications', 'engine', 'navigation', 'sensors', 'weapons'},
    },
    'GTC Fenris': {
        'role': 'cruiser', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 20.0,
        'bounding_box': {'min': [-35.1, -99.8, -115.5], 'max': [35.2, 79.5, 132.4]},
        'dockpoints': {'Docking bay 1', 'Docking bay 2'},
        'subsystems': {'communication', 'engine', 'navigation', 'radar01a-dish', 'sensors', 'turret01', 'turret02', 'turret03', 'turret04', 'turret05', 'turret06', 'turret07', 'turret08', 'turret09a-01-main', 'weapons'},
    },
    'GTC Leviathan': {
        'role': 'cruiser', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 10.0,
        'bounding_box': {'min': [-35.1, -99.8, -115.5], 'max': [35.2, 79.5, 132.4]},
        'dockpoints': {'Docking bay 1', 'Docking bay 2'},
        'subsystems': {'communication', 'engine', 'navigation', 'radar01a-dish', 'sensors', 'turret01', 'turret02', 'turret03', 'turret04', 'turret05', 'turret06', 'turret07', 'turret08', 'turret09a-01-main', 'weapons'},
    },
    'GTD Hades': {
        'role': 'capital', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 15.0,
        'bounding_box': {'min': [-609.7, -836.8, -1691.8], 'max': [609.7, 893.1, 1691.8]},
        'dockpoints': {'topside docking'},
        'subsystems': {'Enginesdownright', 'communication', 'engines', 'enginesdownleft', 'enginesupleft', 'enginesupright', 'fighterbay', 'navigation', 'sensors', 'turret01a', 'turret02a', 'turret03a', 'turret04a', 'turret05a', 'turret06a', 'turret07a', 'turret08', 'turret09', 'turret10', 'turret11', 'turret12', 'turret13', 'turret14', 'turret15', 'turret16', 'turret17', 'turret18', 'turret19', 'turret20', 'turret21', 'turret22', 'weapons'},
    },
    'GTD Hades#scan': {
        'role': 'other', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 15.0,
    },
    'GTD Hades#scancapital': {
        'role': 'capital', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 15.0,
    },
    'GTD Orion': {
        'role': 'capital', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 15.0,
        'bounding_box': {'min': [-249.9, -362.6, -819.9], 'max': [357.2, 372.2, 1194.2]},
        'dockpoints': {'front docking bay'},
        'subsystems': {'RadarDish01', 'RadarDish02', 'RadarDish03', 'communication', 'engines', 'fighterbay', 'navigation', 'sensors', 'turret01a', 'turret02a', 'turret03a', 'turret04a', 'turret05a', 'turret06', 'turret07', 'turret08', 'turret09', 'turret10', 'turret11', 'turret12', 'turret13', 'turret14', 'turret15', 'turret16', 'weapons'},
    },
    'GTD Orion#Amadeus': {
        'role': 'capital', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 15.0,
    },
    'GTD Orion#Bastion': {
        'role': 'capital', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 15.0,
    },
    'GTD Orion#Eisenhower': {
        'role': 'capital', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 15.0,
    },
    'GTD Orion#Galatea': {
        'role': 'capital', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 15.0,
    },
    'GTD Orion#Goliath': {
        'role': 'capital', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 15.0,
    },
    'GTD Orion#Intrepid': {
        'role': 'capital', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 15.0,
    },
    'GTD Orion#Krios': {
        'role': 'capital', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 15.0,
    },
    'GTD Orion#Legion': {
        'role': 'capital', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 15.0,
    },
    'GTD Orion#Minnow': {
        'role': 'capital', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 15.0,
    },
    'GTD Orion#Myrmidon': {
        'role': 'capital', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 15.0,
    },
    'GTD Orion#Orion': {
        'role': 'capital', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 15.0,
    },
    'GTD Orion#Repulse': {
        'role': 'capital', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 15.0,
    },
    'GTD Orion#Soyakaze': {
        'role': 'capital', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 15.0,
    },
    'GTDr Amazon': {
        'role': 'training drone', 'playable': False, 'fighter_bomber': True,
        'hardpoints': {'primary': 1, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 70.0,
        'dockpoints': {'blahblah'},
        'subsystems': {'communications', 'engine', 'navigation', 'sensors', 'weapons'},
    },
    'GTDr Amazon Advanced': {
        'role': 'training drone', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 50.0,
        'dockpoints': {'bridge dock', 'cargo dockpoint'},
        'subsystems': {'communication', 'engine', 'sensors', 'weapons'},
    },
    'GTEP Hermes': {
        'role': 'escapepod', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 40.0,
        'dockpoints': {'blahblah'},
        'subsystems': {'engine'},
    },
    'GTF Angel': {
        'role': 'fighter', 'playable': True, 'fighter_bomber': True,
        'hardpoints': {'primary': 1, 'secondary': 1}, 'secondary_capacities': [40],
        'forward_speed': 65.0,
        'dockpoints': {'fighter dock'},
        'subsystems': {'communication', 'engine', 'navigation', 'sensors', 'weapons'},
    },
    'GTF Apollo': {
        'role': 'fighter', 'playable': True, 'fighter_bomber': True,
        'hardpoints': {'primary': 2, 'secondary': 2}, 'secondary_capacities': [40, 40],
        'forward_speed': 60.0,
        'bounding_box': {'min': [-7.5, -2.7, -9.4], 'max': [7.5, 4.1, 12.0]},
        'dockpoints': {'rearming dock'},
        'subsystems': {'communications', 'engine', 'navigation', 'sensors', 'weapons'},
    },
    'GTF Hercules': {
        'role': 'fighter', 'playable': True, 'fighter_bomber': True,
        'hardpoints': {'primary': 2, 'secondary': 2}, 'secondary_capacities': [60, 60],
        'forward_speed': 50.0,
        'dockpoints': {'fighter dock'},
        'subsystems': {'communications', 'engine', 'navigation', 'sensors', 'weapons'},
    },
    'GTF Loki': {
        'role': 'fighter', 'playable': True, 'fighter_bomber': True,
        'hardpoints': {'primary': 2, 'secondary': 1}, 'secondary_capacities': [20],
        'forward_speed': 75.0,
        'dockpoints': {'fighter dock'},
        'subsystems': {'communications', 'engine', 'navigation', 'sensors', 'weapons'},
    },
    'GTF Loki#stealth': {
        'role': 'fighter', 'playable': True, 'fighter_bomber': True,
        'hardpoints': {'primary': 2, 'secondary': 1}, 'secondary_capacities': [20],
        'forward_speed': 75.0,
    },
    'GTF Ulysses': {
        'role': 'fighter', 'playable': True, 'fighter_bomber': True,
        'hardpoints': {'primary': 2, 'secondary': 1}, 'secondary_capacities': [40],
        'forward_speed': 70.0,
        'dockpoints': {'rearming dock'},
        'subsystems': {'communication', 'engines', 'navigation', 'sensors', 'weapons'},
    },
    'GTF Valkyrie': {
        'role': 'fighter', 'playable': True, 'fighter_bomber': True,
        'hardpoints': {'primary': 2, 'secondary': 1}, 'secondary_capacities': [60],
        'forward_speed': 85.0,
        'dockpoints': {'fighter dock'},
        'subsystems': {'communication', 'engine', 'navigation', 'sensors', 'weapons'},
    },
    'GTFr Chronos': {
        'role': 'freighter', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 40.0,
        'bounding_box': {'min': [-24.2, -6.6, -92.0], 'max': [24.2, 35.6, 67.5]},
        'dockpoints': {'bridge dock', 'cargo dockpoint', 'topside dock'},
        'subsystems': {'bridge', 'communication', 'engine 1', 'engine 2', 'engine 3', 'navigation', 'sensors', 'turreta', 'weapons'},
    },
    'GTFr Chronos#medical': {
        'role': 'freighter', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 40.0,
    },
    'GTFr Poseidon': {
        'role': 'freighter', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 50.0,
        'dockpoints': {'cargo dock', 'standard dockpoint'},
        'subsystems': {'communication', 'engine', 'navigation', 'sensors', 'turret01', 'turret02', 'turret03', 'turret04', 'weapons'},
    },
    'GTI Arcadia': {
        'role': 'capital', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'bounding_box': {'min': [-1299.8, -996.2, -917.0], 'max': [1402.0, 942.1, 924.3]},
        'dockpoints': {'Bigship docking', 'topside docking'},
        'subsystems': {'RadarDish01', 'communication', 'fighterbay', 'sensors', 'turret01', 'turret02', 'turret03', 'turret04', 'turret05', 'turret06', 'turret07', 'turret08', 'turret09', 'turret10', 'turret11', 'turret12', 'turret13', 'turret14', 'turret15', 'turret16', 'turret17', 'turret18', 'turret19', 'turret20', 'turret21', 'turret22', 'turret23', 'turret24', 'weapons'},
    },
    'GTI Polaris Extension': {
        'role': 'drydock', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
    },
    'GTI Polaris Pylon': {
        'role': 'drydock', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
    },
    'GTS Centaur': {
        'role': 'repair_rearm', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 70.0,
        'bounding_box': {'min': [-3.7, -5.6, -12.6], 'max': [3.7, 6.2, 11.8]},
        'dockpoints': {'lower ring', 'upper ring'},
        'subsystems': {'communication', 'engines', 'sensors'},
    },
    'GTS Centaur#Charon': {
        'role': 'freighter', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 70.0,
    },
    'GTSC Faustus': {
        'role': 'science vessel', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 25.0,
        'bounding_box': {'min': [-64.3, -64.5, -74.9], 'max': [62.3, 62.8, 86.3]},
        'dockpoints': {'port docking', 'starboard docking'},
        'subsystems': {'communication', 'engine', 'navigation', 'science01a-solar1', 'sensors', 'turret01', 'turret02', 'turret03', 'turret04', 'turret05', 'turret06', 'weapons'},
    },
    'GTSC Faustus#bigblast': {
        'role': 'science vessel', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 25.0,
    },
    'GTSC Faustus#medical': {
        'role': 'cruiser', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 25.0,
    },
    'GTSG Cerberus': {
        'role': 'sentrygun', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'subsystems': {'turret01a', 'turret02a'},
    },
    'GTSG Watchdog': {
        'role': 'sentrygun', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'subsystems': {'turret01a', 'turret02a'},
    },
    'GTT Elysium': {
        'role': 'transport', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 40.0,
        'bounding_box': {'min': [-9.1, -14.0, -16.3], 'max': [9.1, 17.0, 10.4]},
        'dockpoints': {'topside docking'},
        'subsystems': {'communication', 'engine', 'navigation', 'sensors', 'turret01', 'weapons'},
    },
    'GTT Elysium#medical': {
        'role': 'transport', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 40.0,
    },
    'GTT Hunter': {
        'role': 'transport', 'playable': True, 'fighter_bomber': False,
        'hardpoints': {'primary': 2, 'secondary': 3}, 'secondary_capacities': [10, 20, 20],
        'forward_speed': 60.0,
        'dockpoints': {'left dock', 'rearming dock', 'right dock'},
        'subsystems': {'communication', 'engine', 'navigation', 'sensors', 'turret01', 'turret02', 'weapons'},
    },
    'Karnak Reactor': {
        'role': 'capital', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
    },
    'Karnak Reactor#cargo': {
        'role': 'cargo', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
    },
    'PVB Amun': {
        'role': 'bomber', 'playable': True, 'fighter_bomber': True,
        'hardpoints': {'primary': 2, 'secondary': 3}, 'secondary_capacities': [60, 60, 80],
        'forward_speed': 40.0,
        'bounding_box': {'min': [-9.5, -5.2, -17.5], 'max': [9.5, 5.2, 14.9]},
        'dockpoints': {'rearming dock'},
        'subsystems': {'communication', 'engine', 'navigation', 'sensors', 'turret01', 'turret02', 'weapons'},
    },
    'PVB Osiris': {
        'role': 'bomber', 'playable': True, 'fighter_bomber': True,
        'hardpoints': {'primary': 1, 'secondary': 3}, 'secondary_capacities': [40, 40, 20],
        'forward_speed': 50.0,
        'dockpoints': {'dock_1', 'dock_2'},
        'subsystems': {'communication', 'engine', 'navigation', 'sensors', 'turret01', 'turret02', 'weapons'},
    },
    'PVB Sekhmet': {
        'role': 'bomber', 'playable': True, 'fighter_bomber': True,
        'hardpoints': {'primary': 1, 'secondary': 3}, 'secondary_capacities': [60, 60, 80],
        'forward_speed': 60.0,
        'dockpoints': {'Fighter Dock'},
        'subsystems': {'communications', 'engine', 'navigation', 'sensors', 'weapons'},
    },
    'PVC Aten': {
        'role': 'cruiser', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 25.0,
        'bounding_box': {'min': [-60.2, -25.9, -123.0], 'max': [60.2, 35.0, 106.9]},
        'dockpoints': {'main dock'},
        'subsystems': {'communications', 'engine', 'navigation', 'sensors', 'turret01a', 'turret02a', 'turret03', 'turret04', 'turret05', 'turret06', 'weapons'},
    },
    'PVD Typhon': {
        'role': 'capital', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 15.0,
        'bounding_box': {'min': [-504.0, -263.4, -1086.5], 'max': [504.0, 269.1, 1065.9]},
        'dockpoints': {'topside dock'},
        'subsystems': {'communication', 'engine', 'fighterbay 1', 'fighterbay 2', 'navigation', 'sensors', 'turret01', 'turret02', 'turret03', 'turret04', 'turret05', 'turret06', 'turret07', 'turret08', 'turret09', 'turret10', 'turret11', 'turret12', 'turret13', 'turret14', 'turret15', 'weapons'},
    },
    'PVDr Jackal': {
        'role': 'training drone', 'playable': False, 'fighter_bomber': True,
        'hardpoints': {'primary': 1, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 60.0,
        'dockpoints': {'Rearm Dock'},
        'subsystems': {'communication', 'engine', 'navigation', 'sensors', 'weapons'},
    },
    'PVEP Ra': {
        'role': 'escapepod', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 40.0,
        'dockpoints': {'blahblah'},
        'subsystems': {'engine'},
    },
    'PVF Anubis': {
        'role': 'fighter', 'playable': True, 'fighter_bomber': True,
        'hardpoints': {'primary': 1, 'secondary': 1}, 'secondary_capacities': [60],
        'forward_speed': 75.0,
        'dockpoints': {'Reload'},
        'subsystems': {'communication', 'engine', 'navigation', 'sensors', 'weapons'},
    },
    'PVF Horus': {
        'role': 'fighter', 'playable': True, 'fighter_bomber': True,
        'hardpoints': {'primary': 2, 'secondary': 2}, 'secondary_capacities': [40, 40],
        'forward_speed': 90.0,
        'dockpoints': {'Rearming Dock'},
        'subsystems': {'communications', 'engine', 'navigation', 'sensors', 'weapons'},
    },
    'PVF Seth': {
        'role': 'fighter', 'playable': True, 'fighter_bomber': True,
        'hardpoints': {'primary': 2, 'secondary': 2}, 'secondary_capacities': [40, 80],
        'forward_speed': 55.0,
        'dockpoints': {'Rearming dock'},
        'subsystems': {'communications', 'engine 1', 'navigation', 'sensors', 'weapons'},
    },
    'PVF Thoth': {
        'role': 'fighter', 'playable': True, 'fighter_bomber': True,
        'hardpoints': {'primary': 1, 'secondary': 1}, 'secondary_capacities': [80],
        'forward_speed': 65.0,
        'dockpoints': {'blahblah'},
        'subsystems': {'communications', 'engine', 'navigation', 'sensors', 'weapons'},
    },
    'PVF Ulysses': {
        'role': 'fighter', 'playable': True, 'fighter_bomber': True,
        'hardpoints': {'primary': 2, 'secondary': 1}, 'secondary_capacities': [40],
        'forward_speed': 70.0,
        'dockpoints': {'rearming dock'},
        'subsystems': {'communication', 'engines', 'navigation', 'sensors', 'weapons'},
    },
    'PVFr Bast': {
        'role': 'freighter', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 50.0,
        'bounding_box': {'min': [-5.7, -5.7, -21.5], 'max': [5.7, 5.7, 14.9]},
        'dockpoints': {'cargo dock', 'dock_1'},
        'subsystems': {'communication', 'engines', 'navigation', 'sensors'},
    },
    "PVFr Ma'at": {
        'role': 'freighter', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 50.0,
        'dockpoints': {'bridge dock', 'cargo dock'},
        'subsystems': {'communication', 'engine', 'navigation', 'sensors', 'turret01', 'turret02', 'turret03', 'weapons'},
    },
    'PVFr Satis': {
        'role': 'freighter', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 50.0,
        'bounding_box': {'min': [-24.8, -18.7, -57.3], 'max': [24.8, 11.4, 39.8]},
        'dockpoints': {'docking point'},
        'subsystems': {'communication', 'engine', 'navigation', 'sensors', 'turret01-main', 'turret02', 'turret03', 'turret04', 'turret05', 'weapons'},
    },
    'PVI Karnak': {
        'role': 'capital', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'bounding_box': {'min': [-2090.2, -1395.7, -2632.1], 'max': [3006.2, 1395.7, 2636.6]},
        'dockpoints': {'dock-bottom1', 'dock-bottom2', 'dock-bottom3', 'dock-top1', 'dock-top2', 'dock-top3'},
        'subsystems': {'Door-in1', 'Door-in2', 'Door-in3', 'Door-out1', 'Door-out2', 'Door-out3', 'bridge', 'communications', 'fighterbay01', 'fighterbay02', 'fighterbay03', 'sensors', 'turret01', 'turret02', 'turret03', 'turret04', 'turret05', 'turret06', 'turret07', 'turret08', 'turret09', 'turret10', 'turret11', 'turret12', 'turret13', 'turret14', 'turret15', 'turret16', 'turret17', 'turret18', 'turret19', 'turret20', 'turret21', 'turret22', 'turret23', 'turret24', 'turret25', 'turret26', 'turret27', 'turret28', 'turret29', 'turret30', 'turret31', 'turret32', 'turret33', 'turret34', 'turret35', 'turret36', 'turret37', 'turret38', 'weapons'},
    },
    'PVI Shah Extension': {
        'role': 'drydock', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
    },
    'PVI Shah Pylon': {
        'role': 'drydock', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
    },
    'PVS Scarab': {
        'role': 'repair_rearm', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 70.0,
        'dockpoints': {'lower ring'},
        'subsystems': {'communication', 'engines', 'sensors'},
    },
    'PVSC Imhotep': {
        'role': 'science vessel', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 30.0,
        'bounding_box': {'min': [-40.3, -46.8, -92.5], 'max': [40.3, 36.1, 108.7]},
        'dockpoints': {'main dock'},
        'subsystems': {'communications', 'engine', 'fighterbay', 'navigation', 'sensors', 'turret01', 'turret02', 'turret03', 'turret04', 'turret05', 'weapons'},
    },
    'PVSG Ankh': {
        'role': 'sentrygun', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'subsystems': {'turret01a', 'turret02a'},
    },
    'PVT Isis': {
        'role': 'transport', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 35.0,
        'bounding_box': {'min': [-6.5, -3.0, -15.1], 'max': [6.4, 2.6, 9.8]},
        'dockpoints': {'main dock'},
        'subsystems': {'communication', 'engine', 'navigation', 'sensors', 'turret01', 'turret02', 'weapons'},
    },
    'SAC 2': {
        'role': 'cargo', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'dockpoints': {'cargo dock01'},
    },
    'SB Nahema': {
        'role': 'bomber', 'playable': False, 'fighter_bomber': True,
        'hardpoints': {'primary': 2, 'secondary': 3}, 'secondary_capacities': [40, 40, 20],
        'forward_speed': 90.0,
        'dockpoints': {'Bomber Dock'},
        'subsystems': {'communications', 'engine', 'navigation', 'sensors', 'weapons'},
    },
    'SB Nephilim': {
        'role': 'bomber', 'playable': False, 'fighter_bomber': True,
        'hardpoints': {'primary': 1, 'secondary': 4}, 'secondary_capacities': [40, 40, 40, 40],
        'forward_speed': 60.0,
        'dockpoints': {'dock_1'},
        'subsystems': {'communication', 'engine', 'navigation', 'sensors', 'turret01', 'turret02', 'weapons'},
    },
    'SB Seraphim': {
        'role': 'bomber', 'playable': False, 'fighter_bomber': True,
        'hardpoints': {'primary': 3, 'secondary': 4}, 'secondary_capacities': [40, 40, 80, 80],
        'forward_speed': 60.0,
        'dockpoints': {'dock_1'},
        'subsystems': {'communication', 'engine', 'navigation', 'sensors', 'turret01', 'turret02', 'weapons'},
    },
    'SB Shaitan': {
        'role': 'bomber', 'playable': False, 'fighter_bomber': True,
        'hardpoints': {'primary': 2, 'secondary': 1}, 'secondary_capacities': [40],
        'forward_speed': 60.0,
        'bounding_box': {'min': [-10.5, -2.0, -14.1], 'max': [7.5, 4.1, 12.3]},
        'dockpoints': {'rearming dock'},
        'subsystems': {'communication', 'engine', 'navigation', 'sensors', 'weapons'},
    },
    'SC 5': {
        'role': 'cargo', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'dockpoints': {'cargo dock'},
    },
    'SC Cain': {
        'role': 'cruiser', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 30.0,
        'bounding_box': {'min': [-42.3, -42.7, -96.0], 'max': [42.1, 36.9, 97.9]},
        'dockpoints': {'main dock'},
        'subsystems': {'communication', 'engine', 'navigation', 'sensors', 'turret01', 'turret02', 'turret03', 'turret04', 'turret05', 'turret06', 'turret07', 'turret08', 'turret09', 'weapons'},
    },
    'SC Lilith': {
        'role': 'cruiser', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 20.0,
        'bounding_box': {'min': [-42.3, -42.7, -96.0], 'max': [42.1, 36.9, 97.9]},
        'dockpoints': {'main dock'},
        'subsystems': {'communication', 'engine', 'navigation', 'sensors', 'turret01', 'turret02', 'turret03', 'turret04', 'turret05', 'turret06', 'turret07', 'turret08', 'turret09', 'weapons'},
    },
    'SD Demon': {
        'role': 'capital', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 20.0,
        'bounding_box': {'min': [-504.5, -573.6, -1044.0], 'max': [504.5, 625.8, 1052.6]},
        'subsystems': {'communication', 'engine', 'fighterbay 1', 'fighterbay 2', 'navigation', 'sensors', 'turret01-base', 'turret02-base', 'turret03a-base', 'turret04-base', 'turret05-base', 'turret06a-base', 'turret07a-base', 'turret08-base', 'turret09-base', 'turret10-base', 'turret11-base', 'turret12-base', 'turret13-base', 'turret14-base', 'turret15-base', 'turret16-base', 'turret17-base', 'turret18-base', 'turret19-base', 'turret20-base', 'turret21-base', 'turret22', 'turret23', 'turret24', 'turret25', 'turret26', 'weapons'},
    },
    'SD Demon#scan': {
        'role': 'other', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 20.0,
    },
    'SD Demon#scancapital': {
        'role': 'capital', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 20.0,
    },
    'SD Lucifer': {
        'role': 'capital', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 15.0,
        'bounding_box': {'min': [-621.9, -537.9, -1475.8], 'max': [623.7, 306.6, 1263.9]},
        'subsystems': {'communication', 'engine 1', 'engine 2', 'fighterbay 1', 'fighterbay 2', 'navigation', 'reactor 1', 'reactor 2', 'reactor 3', 'reactor 4', 'reactor 5', 'sensors', 'turret01', 'turret02', 'turret03', 'turret04', 'turret05', 'turret06', 'turret07', 'turret08', 'turret09', 'turret10', 'turret11', 'turret12', 'turret13', 'turret14', 'turret15', 'turret16', 'turret17', 'weapons'},
    },
    'SD Lucifer#scan': {
        'role': 'other', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 15.0,
    },
    'SD Lucifer#scancapital': {
        'role': 'capital', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 15.0,
    },
    'SF Basilisk': {
        'role': 'fighter', 'playable': False, 'fighter_bomber': True,
        'hardpoints': {'primary': 2, 'secondary': 2}, 'secondary_capacities': [80, 80],
        'forward_speed': 65.0,
        'dockpoints': {'fighter dock'},
        'subsystems': {'communications', 'engine', 'navigation', 'sensors', 'weapons'},
    },
    'SF Dragon': {
        'role': 'fighter', 'playable': False, 'fighter_bomber': True,
        'hardpoints': {'primary': 2, 'secondary': 1}, 'secondary_capacities': [20],
        'forward_speed': 75.0,
        'dockpoints': {'dock_1'},
        'subsystems': {'communication', 'engine', 'navigation', 'sensors', 'weapons'},
    },
    'SF Dragon#Terrans': {
        'role': 'fighter', 'playable': True, 'fighter_bomber': True,
        'hardpoints': {'primary': 2, 'secondary': 1}, 'secondary_capacities': [20],
        'forward_speed': 75.0,
        'dockpoints': {'dock_1'},
        'subsystems': {'communication', 'engine', 'navigation', 'sensors', 'weapons'},
    },
    'SF Dragon#weakened': {
        'role': 'fighter', 'playable': False, 'fighter_bomber': True,
        'hardpoints': {'primary': 2, 'secondary': 1}, 'secondary_capacities': [20],
        'forward_speed': 75.0,
    },
    'SF Gorgon': {
        'role': 'fighter', 'playable': False, 'fighter_bomber': True,
        'hardpoints': {'primary': 2, 'secondary': 2}, 'secondary_capacities': [80, 80],
        'forward_speed': 87.0,
        'dockpoints': {'rearming dock'},
        'subsystems': {'communications', 'engine', 'navigation', 'sensors', 'weapons'},
    },
    'SF Manticore': {
        'role': 'fighter', 'playable': False, 'fighter_bomber': True,
        'hardpoints': {'primary': 1, 'secondary': 2}, 'secondary_capacities': [40, 40],
        'forward_speed': 87.0,
        'dockpoints': {'rearming dock'},
        'subsystems': {'communications', 'engine', 'navigation', 'sensors', 'weapons'},
    },
    'SF Scorpion': {
        'role': 'fighter', 'playable': False, 'fighter_bomber': True,
        'hardpoints': {'primary': 2, 'secondary': 1}, 'secondary_capacities': [40],
        'forward_speed': 70.0,
        'dockpoints': {'rearming dock'},
        'subsystems': {'communication', 'engine', 'navigation', 'sensors', 'weapons'},
    },
    'SFr Asmodeus': {
        'role': 'freighter', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 50.0,
        'bounding_box': {'min': [-33.7, -47.9, -56.9], 'max': [33.7, 12.9, 56.4]},
        'dockpoints': {'blahblah', 'cargo dock01', 'dock_2', 'dock_3', 'dock_4'},
        'subsystems': {'a-turret01', 'a-turret02', 'a-turret03', 'a-turret04', 'communications', 'engine', 'navigation', 'sensors', 'weapons'},
    },
    'SFr Mephisto': {
        'role': 'freighter', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 50.0,
        'bounding_box': {'min': [-8.4, -8.2, -24.6], 'max': [8.4, 9.2, 24.5]},
        'dockpoints': {'cargo dock01', 'cargo dock02', 'cargo dock03', 'cargo dock04'},
        'subsystems': {'communication', 'engine', 'navigation', 'sensors', 'turret01', 'turret02', 'turret03', 'turret04', 'weapons'},
    },
    'SSG Trident': {
        'role': 'sentrygun', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'subsystems': {'turret01a', 'turret02a'},
    },
    'ST Azrael': {
        'role': 'transport', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 55.0,
        'bounding_box': {'min': [-12.8, -12.5, -19.1], 'max': [12.8, 8.6, 19.8]},
        'dockpoints': {'dockpoint 1'},
        'subsystems': {'communications', 'engine', 'navigation', 'sensors', 'turret01a', 'turret02a', 'turret03a', 'weapons'},
    },
    'TAC 1': {
        'role': 'cargo', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'dockpoints': {'cargo dockpoint'},
    },
    'TAC 1#medical': {
        'role': 'cargo', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
    },
    'TC 2': {
        'role': 'cargo', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'dockpoints': {'cargo dock'},
    },
    'TSC 2': {
        'role': 'cargo', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'dockpoints': {'cargo dock'},
    },
    'TTC 1': {
        'role': 'cargo', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'dockpoints': {'cargo dock01'},
    },
    'Terran Asteroid Base': {
        'role': 'capital', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 35.0,
        'bounding_box': {'min': [-461.6, -332.6, -708.9], 'max': [467.5, 896.2, 858.8]},
        'dockpoints': {'blahblah'},
        'subsystems': {'Asteroid01a', 'Asteroid02a', 'bunker01a', 'bunker02a', 'communications', 'comtowera', 'engine01a', 'engine02a', 'engine03', 'engine04', 'engine05', 'fighterbaya', 'navigation', 'sensors', 'turret01', 'turret02', 'turret03', 'turret04', 'turret05', 'turret06', 'turret07', 'turret08', 'turret09', 'turret10', 'turret11', 'turret12', 'turret13', 'turret14', 'turret15', 'turret16', 'turret17', 'turret18', 'turret19', 'turret20', 'turret21a', 'turret22a', 'turret23a', 'turret24a', 'turret25a', 'turret26a', 'turret27a', 'turret28', 'turret29', 'turret30', 'turret31', 'turret32', 'turret33', 'turret34', 'turret35', 'turret36', 'turret37', 'turret38', 'turret39', 'turret40', 'weapons'},
    },
    'Terran NavBuoy': {
        'role': 'navbuoy', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
    },
    'Terran NavBuoy#destroyable': {
        'role': 'cargo', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
    },
    'Terran Probe': {
        'role': 'probe', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 120.0,
    },
    'VAC 4': {
        'role': 'cargo', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'dockpoints': {'cargo dock'},
    },
    'VC 3': {
        'role': 'cargo', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'dockpoints': {'cargo dock'},
    },
    'Vasudan Asteroid Base': {
        'role': 'capital', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'bounding_box': {'min': [-908.4, -460.1, -1025.4], 'max': [895.0, 457.4, 1029.9]},
        'dockpoints': {'bottom dock', 'topside docking'},
        'subsystems': {'array', 'communications', 'fighterbay', 'sensors', 'turret01', 'turret02', 'turret03', 'turret04', 'turret05', 'turret06', 'turret07', 'turret08', 'turret09', 'turret10', 'turret11', 'turret12', 'weapons'},
    },
    'Vasudan NavBuoy': {
        'role': 'navbuoy', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
    },
    'Vasudan NavBuoy#destroyable': {
        'role': 'cargo', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
    },
    'Vasudan Probe': {
        'role': 'probe', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 40.0,
        'dockpoints': {'dock_1'},
        'subsystems': {'communication', 'engine', 'navigation', 'sensors'},
    },
    'Volition Bravos': {
        'role': 'other', 'playable': False, 'fighter_bomber': False,
        'hardpoints': {'primary': 0, 'secondary': 0}, 'secondary_capacities': [],
        'forward_speed': 60.0,
    },
}

# Lookups shared by the converters and validators.
ALLOWED_DOCKPOINTS = {
    name: data['dockpoints'] for name, data in SHIP_CLASS_METADATA.items()
    if data.get('dockpoints')
}
ALLOWED_SUBSYSTEMS = {
    name: data['subsystems'] for name, data in SHIP_CLASS_METADATA.items()
    if data.get('subsystems')
}
SHIP_SBANK_CAPACITIES = {
    name: data['secondary_capacities'] for name, data in SHIP_CLASS_METADATA.items()
    if data.get('secondary_capacities') is not None and data['fighter_bomber']
}
SHIP_BOUNDING_BOXES = {
    name: data['bounding_box'] for name, data in SHIP_CLASS_METADATA.items()
    if data.get('bounding_box')
}
# Geometry for mission objects with no ship-table entry.
SHIP_BOUNDING_BOXES.update({'Subspace Node': {'min': [-669.6, -669.6, -669.6], 'max': [669.6, 669.6, 669.6]}})

FIGHTER_BOMBER_CLASSES = {name for name, data in SHIP_CLASS_METADATA.items() if data['fighter_bomber']}
NUM_OF_HARDPOINTS = {name: SHIP_CLASS_METADATA[name]['hardpoints'] for name in sorted(FIGHTER_BOMBER_CLASSES)}
SHIP_CLASSES_WITH_FIGHTERBAY = {
    ship_class for ship_class, subsystems in ALLOWED_SUBSYSTEMS.items()
    if any('fighterbay' in name.casefold() for name in subsystems)
}

# --- 5. Voices ---
ALLOWED_VOICES_GOOGLE = {'Achernar', 'Achird', 'Algenib', 'Algieba', 'Alnilam', 'Aoede', 'Autonoe', 'Callirrhoe', 'Charon', 'Despina', 'Enceladus', 'Erinome', 'Fenrir', 'Gacrux', 'Iapetus', 'Kore', 'Laomedeia', 'Leda', 'Orus', 'Puck', 'Pulcherrima', 'Rasalgethi', 'Sadachbia', 'Sadaltager', 'Schedar', 'Sulafat', 'Umbriel', 'Vindemiatrix', 'Zephyr', 'Zubenelgenubi'}
ALLOWED_VOICES_ELEVENLABS = {'Adam', 'Arnold', 'Bella', 'Brian', 'Callum', 'Charlie', 'Charlotte', 'Daniel', 'Dorothy', 'Elli', 'Emily', 'Freya', 'George', 'Harry', 'James', 'Josh', 'Lily', 'Matilda', 'Nicole', 'Rachel', 'Ryan', 'Sam', 'Sarah', 'Serena', 'Thomas'}
ALLOWED_VOICES_INWORLD = {'Abby', 'Alex', 'Amina', 'Anjali', 'Arjun', 'Ashley', 'Avery', 'Bianca', 'Blake', 'Brandon', 'Brian', 'Callum', 'Carter', 'Cedric', 'Celeste', 'Chloe', 'Claire', 'Clive', 'Conrad', 'Craig', 'Damon', 'Darlene', 'Deborah', 'Dennis', 'Derek', 'Dominus', 'Duncan', 'Edward', 'Eleanor', 'Elizabeth', 'Elliot', 'Ethan', 'Evan', 'Evelyn', 'Felix', 'Gareth', 'Graham', 'Grant', 'Hades', 'Hamish', 'Hana', 'Hank', 'Jake', 'James', 'Jason', 'Jessica', 'Jonah', 'Julia', 'Kayla', 'Kelsey', 'Lauren', 'Levi', 'Liam', 'Loretta', 'Lucian', 'Luna', 'Malcolm', 'Marcus', 'Mark', 'Marlene', 'Mia', 'Miranda', 'Mortimer', 'Nadia', 'Naomi', 'Nate', 'Oliver', 'Olivia', 'Pippa', 'Pixie', 'Priya', 'Reed', 'Riley', 'Ronald', 'Rupert', 'Saanvi', 'Sarah', 'Sebastian', 'Selene', 'Serena', 'Shaun', 'Simon', 'Snik', 'Sophie', 'Tessa', 'Theodore', 'Timothy', 'Trevor', 'Tristan', 'Tyler', 'Veronica', 'Victor', 'Victoria', 'Vinny', 'Wendy'}

# --- 9. Secondary Weapon Sizes ---
# Mapping Weapon -> float
WEAPON_CARGO_SIZES = {
    'Barracuda': 10.0,
    'Cluster Baby': 2.0,
    'Cluster Baby Weak': 2.0,
    'Cluster Bomb': 15.0,
    'Cluster Bomb Baby': 2.0,
    'Cluster Bomb#Shivan': 15.0,
    'D-Missile': 8.0,
    'D-Missile#Shivan': 8.0,
    'EM Pulse': 4.0,
    'EM Pulse#Shivan': 4.0,
    'Enemy MX-50': 4.0,
    'Enemy MX-50#Shivan': 4.0,
    'Fang': 0.25,
    'FighterKiller': 4.0,
    'FighterKiller#Shivan': 4.0,
    'Fury': 0.5,
    'Fury#Shivan': 0.5,
    'Fusion Mortar': 1.0,
    'Harbinger': 40.0,
    'Harbinger#End': 40.0,
    'Harbinger#Shivan': 40.0,
    'Havoc': 2.0,
    'Hornet': 1.0,
    'Hornet#Shivan': 1.0,
    'Hornet#Weak': 1.0,
    'Hornet#Weak#Shivan': 1.0,
    'Interceptor': 4.0,
    'Interceptor#Shivan': 4.0,
    'Interceptor#Weak': 2.66,
    'Interceptor#Weak#Shivan': 2.66,
    'MX-50': 4.0,
    'MX-50#Shivan': 4.0,
    'Phoenix V': 8.0,
    'Phoenix V#Shivan': 8.0,
    'S_Cluster Baby': 2.0,
    'S_Cluster Baby Weak': 2.0,
    'S_Cluster Bomb Baby': 2.0,
    'Serkr': 15.0,
    'Serkr#short': 15.0,
    'Shivan Cluster': 15.0,
    'Shrapnel': 2.0,
    'Stiletto': 8.0,
    'Stiletto#Shivan': 8.0,
    'Swarmer': 4.0,
    'Synaptic': 15.0,
    'Synaptic#Shivan': 15.0,
    'Tsunami': 15.0,
    'Tsunami#Shivan': 15.0,
    'Unknown Bomb': 15.0,
    'Unknown Megabomb': 40.0,
    'Vasudan Flux Cannon': 1.0,
}

# --- 11. Player Wing Names ---
# Canonical player-start and loadout wings.
# FSO's loadout screen only covers Alpha, Beta, and Gamma (the first three
# Friendly wings). Starting the player in any other wing — or as a standalone
# ship — causes the loadout screen to malfunction.
PLAYER_START_WING_NAMES = {"Alpha", "Beta", "Gamma"}

# Broader set of canonical/common FreeSpace wing names drawn from
# the FreeSpace Universe Bible (Terran, Vasudan, and Shivan canonical names).
# Used ONLY for the advisory standalone ship name-pattern warning.
# Does NOT affect conversion logic or loadout validation.
COMMON_WING_NAMES = {
    # Terran friendly
    "Alpha", "Beta", "Gamma", "Delta", "Epsilon", "Zeta", "Eta",
    # Terran enemy
    "Bragi", "Buri", "Freki", "Geri", "Hrid", "Roskva", "Scald", "Skadi",
    # Vasudan friendly
    "Theta", "Iota", "Kappa", "Lambda", "Mu", "Nu", "Xi", "Omicron", "Pi", "Rho", "Sigma",
    # Vasudan enemy
    "Aquarius", "Aries", "Cancer", "Capricorn", "Gemini", "Leo", "Libra",
    "Pisces", "Sagittarius", "Scorpio", "Taurus", "Virgo",
    # Shivan enemy
    "Brahma", "Vishnu", "Durga", "Rama", "Krishna", "Indra", "Arjuna",
    "Deva", "Bheema", "Kali", "Genma", "Asura",
}

# --- 12. Asteroid/Debris Field Object Variants ---
# Ordered lists preserve canonical display order; sets are used for fast membership checks.
ASTEROID_FIELD_VARIANTS = ['Blue', 'Brown', 'Orange']
DEBRIS_FIELD_VARIANTS = ['Shivan Debris 1', 'Shivan Debris 2', 'Shivan Debris 3', 'Terran Debris 1', 'Terran Debris 2', 'Terran Debris 3', 'Vasudan Debris 1', 'Vasudan Debris 2', 'Vasudan Debris 3']
ALLOWED_ASTEROID_FIELD_VARIANTS = set(ASTEROID_FIELD_VARIANTS)
ALLOWED_DEBRIS_FIELD_VARIANTS = set(DEBRIS_FIELD_VARIANTS)

