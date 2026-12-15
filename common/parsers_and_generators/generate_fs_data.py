import re
from pathlib import Path
from typing import Set, Dict, List

if __package__:
    from .parse_tables import FIGHTER_BOMBER_FLAGS, read_ship_specs
else:
    from parse_tables import FIGHTER_BOMBER_FLAGS, read_ship_specs

# Paths
# This script is located in common/parsers_and_generators/
# Root is ../../
ROOT_DIR = Path(__file__).resolve().parent.parent.parent
DOC_DIR = ROOT_DIR / "Documentation"
FSO_DOC_DIR = DOC_DIR / "FSO and fs2 format"
# Output to common/fs_data.py
OUTPUT_FILE = Path(__file__).resolve().parent.parent.parent / "common" / "fs_data.py"

# These models serve a different mission-design role from their engine type.
# For example, the Amazon has fighter targeting behavior and a training loadout.
MODEL_ROLES = {
    "drone01.pof": "training drone",
    "drone02.pof": "training drone",
    "dronev1.pof": "training drone",
    "probe-terran.pof": "probe",
    "vprobe-low.pof": "probe",
    "science01.pof": "science vessel",
    "imhotep.pof": "science vessel",
}
ROLE_FLAGS = (
    "drydock", "sentrygun", "navbuoy", "escapepod", "repair_rearm", "cargo",
    "transport", "freighter", "cruiser", "capital", "fighter", "bomber",
)

def parse_tokens_reference():
    """Parses FSO_Tokens_Reference.md for various lists."""
    path = FSO_DOC_DIR / "FSO_Tokens_Reference.md"
    content = path.read_text(encoding="utf-8")
    
    data = {
        "teams": set(),
        "ship_types": set(),
        "priorities": set(),
        "ai_classes": set(),
        "mission_music": set(),
        "briefing_music": set(),
        "nebula_patterns": set(),
        "nebula_poofs": set(),
        "nebula_storms": set(),
        "suns": set(),
        "planets": set(),
        "nebulae_bitmaps": set(),
        "primary_weapons": set(),
        "secondary_weapons": set(),
        "anchors": set(),
        "arrival_methods": set(),
        "departure_methods": set(),
        "asteroid_field_variants": set(),
        "debris_field_variants": set(),
    }

    # Helper regexes
    # Sections usually start with ### or ####
    
    # Teams
    if match := re.search(r"### Teams\n(.*?)\n\n", content, re.DOTALL):
        for line in match.group(1).splitlines():
            if line.strip().startswith("- "):
                data["teams"].add(line.strip()[2:].strip())

    if match := re.search(r"### Ship Types\n(.*?)\n\n", content, re.DOTALL):
        data["ship_types"].update(line[2:] for line in match.group(1).splitlines() if line.startswith("- "))

    # Priorities
    if match := re.search(r"### Message priorities\n(.*?)\n\n", content, re.DOTALL):
        for line in match.group(1).splitlines():
            if line.strip().startswith("- "):
                val = line.strip()[2:].strip().strip('"')
                data["priorities"].add(val)
    
    # AI Classes
    if match := re.search(r"### AI Class values.*?\n(.*?)\n\n", content, re.DOTALL):
        for line in match.group(1).splitlines():
            if line.strip().startswith("- "):
                data["ai_classes"].add(line.strip()[2:].strip())

    # Music — comma-separated values on single lines under ### headings
    if match := re.search(r"### Mission Music\n(.*?)\n\n", content, re.DOTALL):
        for val in match.group(1).split(","):
            val = val.strip()
            if val:
                data["mission_music"].add(val)

    if match := re.search(r"### Briefing Music\n(.*?)\n\n", content, re.DOTALL):
        for val in match.group(1).split(","):
            val = val.strip()
            if val:
                data["briefing_music"].add(val)

    # Nebula Patterns & Poofs
    if match := re.search(r"## Volumetric \(full\) nebula parameters\n(.*?)\n\n", content, re.DOTALL):
        block = match.group(1)
        for line in block.splitlines():
            if line.startswith("Background Color Patterns:"):
                parts = line.replace("Background Color Patterns:", "").split(",")
                data["nebula_patterns"].update(p.strip() for p in parts if p.strip())
            if line.startswith("Cloud Sprites (Poofs):"):
                parts = line.replace("Cloud Sprites (Poofs):", "").split(",")
                data["nebula_poofs"].update(p.strip() for p in parts if p.strip())
            if line.startswith("Lightning Storm:"):
                parts = line.replace("Lightning Storm:", "").split(",")
                data["nebula_storms"].update(p.strip() for p in parts if p.strip())
                
    # Weapons — ### heading followed by "- Faction: w1, w2, ..." lines
    if match := re.search(r"### Primary Banks \(lasers\)\n(.*?)\n\n", content, re.DOTALL):
        for line in match.group(1).splitlines():
            if line.strip().startswith("-"):
                parts = line.split(":", 1)[1].split(",")
                data["primary_weapons"].update(p.strip() for p in parts if p.strip())
    if match := re.search(r"### Secondary Banks \(missiles\)\n(.*?)\n\n", content, re.DOTALL):
        for line in match.group(1).splitlines():
            if line.strip().startswith("-"):
                parts = line.split(":", 1)[1].split(",")
                data["secondary_weapons"].update(p.strip() for p in parts if p.strip())

    # Background Bitmaps
    # Nebulae
    if match := re.search(r"- Nebulae .*?\n(.*?)\n\n- Planets:", content, re.DOTALL):
        for line in match.group(1).splitlines():
            if line.strip().startswith("-"):
                parts = line.split(":", 1)[1].split(",")
                data["nebulae_bitmaps"].update(p.strip() for p in parts if p.strip())
    
    # Planets
    if match := re.search(r"- Planets:\n(.*?)\n\n", content, re.DOTALL):
         data["planets"].update(p.strip() for p in match.group(1).split(",") if p.strip())

    # Suns
    if match := re.search(r"- Suns:\n(.*?)\n\n", content, re.DOTALL):
         data["suns"].update(p.strip() for p in match.group(1).split(",") if p.strip())

    # Wildcards / Anchors — backtick-wrapped strings directly under ## heading
    if match := re.search(r"## Wildcards and special literals\n\n(.*?)\n\n", content, re.DOTALL):
        for line in match.group(1).splitlines():
            if line.strip().startswith("-"):
                val = line.strip()[2:].strip().strip('`').strip('"')
                data["anchors"].add(val)

    # Asteroid / Debris field variants
    # We parse both sub-sections inside "### Asteroid and debris field object variants"
    ast_match = re.search(
        r"\*\*Asteroid field variants\*\* .*?\n(.*?)\n\*\*Debris field variants\*\*",
        content, re.DOTALL
    )
    if ast_match:
        for line in ast_match.group(1).splitlines():
            if line.strip().startswith("- "):
                data["asteroid_field_variants"].add(line.strip()[2:].strip())

    deb_match = re.search(
        r"\*\*Debris field variants\*\* .*?\n(.*?)\n\n\*\*End",
        content, re.DOTALL
    )
    if deb_match:
        for line in deb_match.group(1).splitlines():
            if line.strip().startswith("- "):
                # Strip parenthetical size descriptors like " (small)", " (medium)", " (large)"
                val = re.sub(r'\s*\(.*?\)', '', line.strip()[2:].strip())
                data["debris_field_variants"].add(val)

    # Arrival / Departure Methods
    # Parse shared (both arrival and departure) methods first.
    # Only collect top-level list entries (exactly "- <token>"), not indented sub-bullets.
    # Stop at the first blank line so that any trailing notes or examples (which may contain
    # "- " bullets) cannot leak spurious tokens into the arrival/departure sets.  The blank
    # line immediately after the last bullet in each section is the natural boundary.
    if match := re.search(r"#### Arrival and Departure\n(.*?)(?=\n\n|\n####|\n###|\Z)", content, re.DOTALL):
        for line in match.group(1).splitlines():
            # Top-level list entry: exactly two chars "- " at start (not indented)
            if re.match(r'^- \S', line):
                token = line[2:].strip()
                data["arrival_methods"].add(token)
                data["departure_methods"].add(token)

    # Arrival-only methods — heading may have a suffix like "(directional)".
    # Note: a YAML example block now lives inline in this section (after the bullet list),
    # so the \n\n stop is important to prevent example lines from leaking into the token set.
    if match := re.search(r"#### Arrival-only.*?\n(.*?)(?=\n\n|\n####|\n###|\Z)", content, re.DOTALL):
        for line in match.group(1).splitlines():
            if re.match(r'^- \S', line):
                token = line[2:].strip()
                data["arrival_methods"].add(token)

    return data

def parse_ship_classes():
    path = FSO_DOC_DIR / "spacecraft-classes.md"
    classes = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip().startswith("- "):
            classes.add(line.strip()[2:].strip())
    return classes

def parse_dockpoints():
    path = FSO_DOC_DIR / "ship-dockpoint-names.md"
    docks = {}
    current_ship = None
    
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith("## "):
            current_ship = line[3:].strip()
            docks[current_ship] = set()
        elif line.startswith("- ") and current_ship:
            docks[current_ship].add(line[2:].strip())
        elif line.startswith("> (No docks)") and current_ship:
            pass # Keep empty set
            
    return docks

def parse_subsystems():
    subs_dir = FSO_DOC_DIR / "Ship subsystems"
    subsystems = {}
    
    for file_path in subs_dir.glob("*.md"):
        current_ship = None
        for line in file_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("## "):
                current_ship = line[3:].strip()
                subsystems[current_ship] = set()
            elif line.startswith("- ") and current_ship:
                subsystems[current_ship].add(line[2:].strip())
            elif line.startswith("> (No subsystems)") and current_ship:
                pass
                
    return subsystems

def parse_voices(doc_dir: Path, provider_folder: str) -> Set[str]:
    """
    Parses voice files from the given provider folder in Documentation directory.
    Supports both Google TTS and ElevenLabs TTS folder structures.
    """
    voices = set()
    tts_dir = doc_dir / provider_folder
    
    if not tts_dir.exists():
        return voices

    # Look for common voice file patterns
    files_to_check = ['male_voices.txt', 'female_voices.txt', 'voices.txt']
    
    for f_name in files_to_check:
        v_path = tts_dir / f_name
        if v_path.exists():
            try:
                with open(v_path, 'r', encoding='utf-8') as f:
                    for line in f:
                        l = line.strip()
                        # Ignore comments and empty lines
                        if l and not l.startswith('#'):
                            # Handle characteristics (e.g. "Charon -- Informative")
                            name = l.split("--")[0].strip()
                            if name:
                                voices.add(name)
            except Exception as e:
                print(f"[Warning] Failed to read voice definition file {v_path}: {e}")
                
    return voices

def parse_weapon_sizes() -> Dict[str, float]:
    path = ROOT_DIR / "FSIF_to_FS2_Converter" / "secondary_weapon_sizes.md"
    sizes = {}
    
    if not path.exists():
        print(f"[Warning] Secondary weapon sizes file not found: {path}")
        return sizes
        
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith("- "):
            parts = line[2:].split(":")
            if len(parts) == 2:
                weapon = parts[0].strip()
                try:
                    size = float(parts[1].strip())
                    sizes[weapon] = size
                except ValueError:
                    pass
    return sizes

def parse_ship_bounding_boxes() -> Dict[str, Dict[str, List[float]]]:
    path = FSO_DOC_DIR / "ship_bounding_boxes.md"
    bounding_boxes = {}
    
    if not path.exists():
        print(f"[Warning] Ship bounding boxes file not found: {path}")
        return bounding_boxes
        
    content = path.read_text(encoding="utf-8")
    lines = content.splitlines()
    
    current_ship = None
    min_coords = None
    
    for line in lines:
        line = line.strip()
        if not line: continue
        
        if line.startswith("## Schema"):
            continue
            
        if line.startswith("## "):
            current_ship = line[3:].strip()
            min_coords = None
        elif current_ship:
            try:
                coords = [float(x.strip()) for x in line.split(",")]
                if len(coords) == 3:
                    if min_coords is None:
                        min_coords = coords
                    else:
                        bounding_boxes[current_ship] = {
                            "min": min_coords,
                            "max": coords
                        }
                        current_ship = None
                        min_coords = None
            except ValueError:
                print(f"[Warning] Invalid coordinate line for {current_ship}: {line}")
                
    return bounding_boxes

def fmt_set(values):
    """Render a deterministic Python set literal."""
    return "{" + ", ".join(repr(value) for value in sorted(values)) + "}" if values else "set()"


def write_ship_metadata(output, specs, docks, subs, bounds):
    output.write("# Ship class properties from ship_tables.txt and its POF model references.\n")
    output.write("SHIP_CLASS_METADATA = {\n")
    for name, spec in sorted(specs.items()):
        flags = spec["flags"]
        role = MODEL_ROLES.get(spec["model"]) or next((flag for flag in ROLE_FLAGS if flag in flags), "other")
        # Ship properties are always present. Model details are present where documented.
        output.write(f"    {name!r}: {{\n")
        output.write(f"        'role': {role!r}, 'playable': {'player_ship' in flags}, ")
        output.write(f"'fighter_bomber': {bool(FIGHTER_BOMBER_FLAGS & flags)},\n")
        output.write(f"        'hardpoints': {spec['hardpoints']!r}, ")
        output.write(f"'secondary_capacities': {spec['secondary_capacities']!r},\n")
        if spec.get("forward_speed"):
            output.write(f"        'forward_speed': {spec['forward_speed']!r},\n")
        if name in bounds:
            output.write(f"        'bounding_box': {bounds[name]!r},\n")
        if docks.get(name):
            output.write(f"        'dockpoints': {fmt_set(docks[name])},\n")
        if subs.get(name):
            output.write(f"        'subsystems': {fmt_set(subs[name])},\n")
        output.write("    },\n")
    output.write("}\n\n")
    output.write("# Lookups shared by the converters and validators.\n")
    for constant, field in (("ALLOWED_DOCKPOINTS", "dockpoints"), ("ALLOWED_SUBSYSTEMS", "subsystems"),
                            ("SHIP_SBANK_CAPACITIES", "secondary_capacities"), ("SHIP_BOUNDING_BOXES", "bounding_box")):
        eligibility = f"data.get({field!r})"
        if field == "secondary_capacities":
            eligibility += " is not None and data['fighter_bomber']"
        output.write(f"{constant} = {{\n")
        output.write(f"    name: data[{field!r}] for name, data in SHIP_CLASS_METADATA.items()\n")
        output.write(f"    if {eligibility}\n}}\n")
    model_only = {name: box for name, box in sorted(bounds.items()) if name not in specs}
    if model_only:
        output.write("# Geometry for mission objects with no ship-table entry.\n")
        output.write(f"SHIP_BOUNDING_BOXES.update({model_only!r})\n")
    output.write("\n")
    output.write("FIGHTER_BOMBER_CLASSES = {name for name, data in SHIP_CLASS_METADATA.items() if data['fighter_bomber']}\n")
    output.write("NUM_OF_HARDPOINTS = {name: SHIP_CLASS_METADATA[name]['hardpoints'] for name in sorted(FIGHTER_BOMBER_CLASSES)}\n")
    output.write("SHIP_CLASSES_WITH_FIGHTERBAY = {\n")
    output.write("    ship_class for ship_class, subsystems in ALLOWED_SUBSYSTEMS.items()\n")
    output.write("    if any('fighterbay' in name.casefold() for name in subsystems)\n}\n\n")


def generate_file():
    print("Parsing documentation...")
    tokens = parse_tokens_reference()
    ships = parse_ship_classes()
    docks = parse_dockpoints()
    subs = parse_subsystems()
    
    voices_google = parse_voices(DOC_DIR, 'Google TTS')
    voices_elevenlabs = parse_voices(DOC_DIR, 'ElevenLabs TTS')
    voices_inworld = parse_voices(DOC_DIR, 'Inworld TTS')
    
    ship_specs = read_ship_specs(ROOT_DIR / "FSIF_to_FS2_Converter" / "ship_tables.txt")
    if missing := ships - ship_specs.keys():
        raise ValueError(f"No ship-table metadata for {', '.join(sorted(missing))}")
    weapon_sizes = parse_weapon_sizes()
    bounding_boxes = parse_ship_bounding_boxes()
    
    # Combined collections
    backgrounds = tokens["suns"] | tokens["planets"] | tokens["nebulae_bitmaps"]
    weapons = tokens["primary_weapons"] | tokens["secondary_weapons"]
    
    print(f"Found {len(ships)} ships, {len(subs)} subsystem entries, "
          f"{len(voices_google)} Google voices, {len(voices_elevenlabs)} ElevenLabs voices, "
          f"{len(voices_inworld)} Inworld voices, {len(ship_specs)} ship-table entries.")
    
    # Write file
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        f.write("# fs_data.py\n")
        f.write("# Central repository for FSO token lists and allowed values.\n")
        f.write("# GENERATED FROM DOCUMENTATION. DO NOT EDIT MANUALLY.\n\n")
        
        f.write("from typing import Set\n\n")
        
        # Teams
        f.write("# Teams\n")
        f.write(f"ALLOWED_TEAMS = {fmt_set(tokens['teams'])}\n\n")
        
        # Priorities
        f.write("# Message Priorities\n")
        f.write(f"ALLOWED_PRIORITIES = {fmt_set(tokens['priorities'])}\n\n")
        
        # AI Classes
        f.write("# AI Classes\n")
        f.write(f"ALLOWED_AI_CLASSES = {fmt_set(tokens['ai_classes'])}\n\n")
        
        # Music
        f.write("# Music\n")
        f.write(f"ALLOWED_MUSIC_MISSION = {fmt_set(tokens['mission_music'])}\n\n")
        f.write(f"ALLOWED_MUSIC_BRIEFING = {fmt_set(tokens['briefing_music'])}\n\n")
        
        # Nebula
        f.write("# Nebula Patterns (Full Nebula)\n")
        f.write(f"ALLOWED_NEBULA_PATTERNS = {fmt_set(tokens['nebula_patterns'])}\n\n")
        f.write("# Nebula Poofs (Full Nebula)\n")
        f.write(f"ALLOWED_NEBULA_POOFS = {fmt_set(tokens['nebula_poofs'])}\n\n")
        f.write("# Nebula Lightning Storm tokens (Full Nebula)\n")
        f.write(f"ALLOWED_NEBULA_STORMS = {fmt_set(tokens['nebula_storms'])}\n\n")

        # Backgrounds
        f.write("# Background Bitmaps - Suns\n")
        f.write(f"ALLOWED_SUNS = {fmt_set(tokens['suns'])}\n\n")
        f.write("# Background Bitmaps - Planets\n")
        f.write(f"ALLOWED_PLANETS = {fmt_set(tokens['planets'])}\n\n")
        f.write("# Background Bitmaps - Nebulae\n")
        f.write(f"ALLOWED_NEBULAE_BITMAPS = {fmt_set(tokens['nebulae_bitmaps'])}\n\n")
        f.write("# Combined Backgrounds\n")
        f.write("ALLOWED_BACKGROUNDS = ALLOWED_SUNS | ALLOWED_PLANETS | ALLOWED_NEBULAE_BITMAPS\n\n")
        
        # Anchors
        f.write("# Anchor Tokens (Wildcards)\n")
        f.write(f"ALLOWED_ANCHORS_TOKENS = {fmt_set(tokens['anchors'])}\n\n")

        # Arrival / Departure Methods
        f.write("# Arrival Methods (arrival_method field on ships and wings)\n")
        f.write(f"ALLOWED_ARRIVAL_METHODS = {fmt_set(tokens['arrival_methods'])}\n\n")
        f.write("# Departure Methods (departure_method field on ships and wings)\n")
        f.write(f"ALLOWED_DEPARTURE_METHODS = {fmt_set(tokens['departure_methods'])}\n\n")

        # Weapons
        f.write("# Weapons - Primary\n")
        f.write(f"ALLOWED_PRIMARY_WEAPONS = {fmt_set(tokens['primary_weapons'])}\n\n")
        f.write("# Weapons - Secondary\n")
        f.write(f"ALLOWED_SECONDARY_WEAPONS = {fmt_set(tokens['secondary_weapons'])}\n\n")
        f.write("# Combined Weapons\n")
        f.write("ALLOWED_WEAPONS = ALLOWED_PRIMARY_WEAPONS | ALLOWED_SECONDARY_WEAPONS\n\n")
        
        # Ship Classes
        f.write("# --- 1. Spacecraft Classes ---\n")
        f.write(f"ALLOWED_SHIP_CLASSES = {fmt_set(ships)}\n\n")
        f.write("# Object types used by SEXPs such as is-ship-type.\n")
        f.write(f"ALLOWED_SHIP_TYPES = {fmt_set(tokens['ship_types'])}\n\n")
        
        write_ship_metadata(f, ship_specs, docks, subs, bounding_boxes)

        # Voices
        f.write("# --- 5. Voices ---\n")
        f.write(f"ALLOWED_VOICES_GOOGLE = {fmt_set(voices_google)}\n")
        f.write(f"ALLOWED_VOICES_ELEVENLABS = {fmt_set(voices_elevenlabs)}\n")
        f.write(f"ALLOWED_VOICES_INWORLD = {fmt_set(voices_inworld)}\n\n")
        
        # Secondary Weapon Sizes
        f.write("# --- 9. Secondary Weapon Sizes ---\n")
        f.write("# Mapping Weapon -> float\n")
        f.write("WEAPON_CARGO_SIZES = {\n")
        for weapon, size in sorted(weapon_sizes.items()):
            f.write(f"    {weapon!r}: {size},\n")
        f.write("}\n\n")

        # Player Wing Names
        f.write("# --- 11. Player Wing Names ---\n")
        f.write("# Canonical player-start and loadout wings.\n")
        f.write("# FSO's loadout screen only covers Alpha, Beta, and Gamma (the first three\n")
        f.write("# Friendly wings). Starting the player in any other wing — or as a standalone\n")
        f.write("# ship — causes the loadout screen to malfunction.\n")
        f.write("PLAYER_START_WING_NAMES = {\"Alpha\", \"Beta\", \"Gamma\"}\n\n")
        f.write("# Broader set of canonical/common FreeSpace wing names drawn from\n")
        f.write("# the FreeSpace Universe Bible (Terran, Vasudan, and Shivan canonical names).\n")
        f.write("# Used ONLY for the advisory standalone ship name-pattern warning.\n")
        f.write("# Does NOT affect conversion logic or loadout validation.\n")
        f.write("COMMON_WING_NAMES = {\n")
        f.write("    # Terran friendly\n")
        f.write("    \"Alpha\", \"Beta\", \"Gamma\", \"Delta\", \"Epsilon\", \"Zeta\", \"Eta\",\n")
        f.write("    # Terran enemy\n")
        f.write("    \"Bragi\", \"Buri\", \"Freki\", \"Geri\", \"Hrid\", \"Roskva\", \"Scald\", \"Skadi\",\n")
        f.write("    # Vasudan friendly\n")
        f.write("    \"Theta\", \"Iota\", \"Kappa\", \"Lambda\", \"Mu\", \"Nu\", \"Xi\", \"Omicron\", \"Pi\", \"Rho\", \"Sigma\",\n")
        f.write("    # Vasudan enemy\n")
        f.write("    \"Aquarius\", \"Aries\", \"Cancer\", \"Capricorn\", \"Gemini\", \"Leo\", \"Libra\",\n")
        f.write("    \"Pisces\", \"Sagittarius\", \"Scorpio\", \"Taurus\", \"Virgo\",\n")
        f.write("    # Shivan enemy\n")
        f.write("    \"Brahma\", \"Vishnu\", \"Durga\", \"Rama\", \"Krishna\", \"Indra\", \"Arjuna\",\n")
        f.write("    \"Deva\", \"Bheema\", \"Kali\", \"Genma\", \"Asura\",\n")
        f.write("}\n\n")

        # Asteroid / Debris Field Variants
        # Emit ordered lists (used for defaults) and sets (used for validation).
        f.write("# --- 12. Asteroid/Debris Field Object Variants ---\n")
        f.write("# Ordered lists preserve canonical display order; sets are used for fast membership checks.\n")
        ast_vars = sorted(tokens['asteroid_field_variants']) if tokens['asteroid_field_variants'] else ['Blue', 'Brown', 'Orange']
        deb_vars = sorted(tokens['debris_field_variants']) if tokens['debris_field_variants'] else [
            'Shivan Debris 1', 'Shivan Debris 2', 'Shivan Debris 3',
            'Terran Debris 1', 'Terran Debris 2', 'Terran Debris 3',
            'Vasudan Debris 1', 'Vasudan Debris 2', 'Vasudan Debris 3',
        ]
        f.write(f"ASTEROID_FIELD_VARIANTS = {ast_vars!r}\n")
        f.write(f"DEBRIS_FIELD_VARIANTS = {deb_vars!r}\n")
        f.write("ALLOWED_ASTEROID_FIELD_VARIANTS = set(ASTEROID_FIELD_VARIANTS)\n")
        f.write("ALLOWED_DEBRIS_FIELD_VARIANTS = set(DEBRIS_FIELD_VARIANTS)\n\n")
    
    print(f"Successfully generated {OUTPUT_FILE}")

if __name__ == "__main__":
    generate_file()
