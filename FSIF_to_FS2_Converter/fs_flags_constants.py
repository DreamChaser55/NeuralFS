# fs_flags_constants.py
# Contains FS2 format constants, flag definitions, and bitmasks.

# Mission flags support (derived from FSO mission/mission_flags.h Mission::Mission_Flags order)
# IMPORTANT: Keep this list in the exact order of the enum in FSO to preserve bit positions.
MISSION_FLAGS_ORDER = [
    "subspace",
    "no_promotion",
    "fullneb",
    "no_builtin_msgs",
    "no_traitor",
    "toggle_ship_trails",
    "support_repairs_hull",
    "beam_free_all_by_default",
    "unused_1",
    "unused_2",
    "no_briefing",
    "toggle_debriefing",
    "unused_3",
    "unused_4",
    "mission_2d",
    "unused_5",
    "red_alert",                    # index 16 -> 1<<16 = 65536
    "scramble",                     # index 17 -> 1<<17 = 131072
    "no_builtin_command",
    "player_start_ai",
    "all_attack",
    "use_ap_cinematics",
    "deactivate_ap",
    "toggle_showing_goals",
    "end_to_mainhall",
    "override_hashcommand",
    "toggle_start_chase_view",
    "neb2_fog_color_override",
    "fullneb_background_bitmaps",
    "preload_subspace",
]

# Precompute bit values
MISSION_FLAG_BITS = {
    name: 1 << idx for idx, name in enumerate(MISSION_FLAGS_ORDER) if not name.startswith("unused_")
}

# Ship/Object flags mapping
# Maps flag name to the FS2 section ("flags" or "flags2")
# These are the exact canonical string formats expected by FSO.
SHIP_FLAGS_BUCKET = {
    # +Flags (primary object flags)
    "cargo-known": "flags",
    "ignore-count": "flags",
    "protect-ship": "flags",
    "reinforcement": "flags",
    "no-shields": "flags",
    "escort": "flags",
    "no-arrival-music": "flags",
    "invulnerable": "flags",
    "hidden-from-sensors": "flags",
    "scannable": "flags",
    "kamikaze": "flags",
    "no-dynamic": "flags",
    "red-alert-carry": "flags",
    "guardian": "flags",
    "special-warp": "flags",
    "stealth": "flags",
    "friendly-stealth-invisible": "flags",
    "locked": "flags",
    "player-start": "flags",
    "no-arrival-warp": "flags",
    "no-departure-warp": "flags",
    "beam-protect-ship": "flags",
    "flak-protect-ship": "flags",
    "laser-protect-ship": "flags",
    "missile-protect-ship": "flags",
    "vaporize": "flags",
    "don't-collide-invisible": "flags",
    "nav-carry-status": "flags",
    "affected-by-gravity": "flags",
    "targetable-as-bomb": "flags",
    "no-builtin-messages": "flags",
    "no-death-scream": "flags",
    "always-death-scream": "flags",
    "nav-needslink": "flags",
    "set-class-dynamically": "flags",
    "force-shields-on": "flags",
    "immobile": "flags",
    "don't-change-position": "flags",
    "don't-change-orientation": "flags",
    "no-ets": "flags",
    "no-disabled-self-destruct": "flags",
    "hide-in-mission-log": "flags",
    "same-arrival-warp-when-docked": "flags",
    "same-departure-warp-when-docked": "flags",
    "ai-attackable-if-no-collide": "flags",
    "fail-sound-locked-primary": "flags",
    "fail-sound-locked-secondary": "flags",
    "aspect-immune": "flags",
    "cannot-perform-scan": "flags",
    "no-targeting-limits": "flags",

    # +Flags2 (secondary object flags)
    "primitive-sensors": "flags2",
    "no-subspace-drive": "flags2",
    "toggle-subsystem-scanning": "flags2",
    "hide-ship-name": "flags2",
    "cloaked": "flags2",
    "scramble-messages": "flags2",
    "no_collide": "flags2", # Documented with underscore
    "primaries-locked": "flags2",
    "secondaries-locked": "flags2",
    "weapons-locked": "flags2",
    "ship-locked": "flags2",
    "afterburners-locked": "flags2",
    "lock-all-turrets": "flags2",
}

# Wing flags mapping
# Maps flag name to the FS2 section ("flags")
# Wings in FSO generally support +Flags. Some overlap with ships.
WING_FLAGS_BUCKET = {
    "reinforcement": "flags",
    "no-arrival-music": "flags",
    "no-arrival-message": "flags",
    "ignore-count": "flags",
    "no-arrival-warp": "flags",
    "no-departure-warp": "flags",
    "no-dynamic": "flags",
    "no-first-wave-message": "flags",
    "nav-carry-status": "flags",
    "same-arrival-warp-when-docked": "flags",
    "same-departure-warp-when-docked": "flags",
}

# Legacy FSIF spellings accepted for authored ship flags. Always emit canonical tokens.
SHIP_FLAG_ALIASES = {
    "beam-protected": "beam-protect-ship",
    "flak-protected": "flak-protect-ship",
    "laser-protected": "laser-protect-ship",
    "missile-protected": "missile-protect-ship",
    "dont-collide-invis": "don't-collide-invisible",
    "dont-change-position": "don't-change-position",
    "dont-change-orientation": "don't-change-orientation",
    "hide-mission-log": "hide-in-mission-log",
    "attackable-if-no-collide": "ai-attackable-if-no-collide",
    "lock-all-turrets-initially": "lock-all-turrets",
}

# OPF_SHIP_FLAG also reads Object_flag_names, Ship_flag_names and Ai_flag_names
# in FSO's object.cpp, ship.cpp and aicode.cpp. OPF_WING_FLAG reads Wing_flag_names.
SEXP_SHIP_FLAGS = SHIP_FLAGS_BUCKET.keys() | {
    "break-warp",
    "collides",
    "emp-doesn't-scramble-messages",
    "free-afterburner-use",
    "glowmaps-disabled",
    "maneuver-despite-engines",
    "never-warp",
    "no-scanned-cargo",
    "no-secondary-lock-on",
    "no-ship-passive-lightning",
    "no-thrusters",
    "waypoints-no-formation",
}
SEXP_WING_FLAGS = {
    "no-arrival-music",
    "no-arrival-message",
    "no-first-wave-message",
    "no-arrival-warp",
    "no-departure-warp",
    "same-arrival-warp-when-docked",
    "same-departure-warp-when-docked",
    "waypoints-no-formation",
}


def resolve_mission_flag(name: str):
    """Resolve a mission flag token to its canonical form."""
    if not isinstance(name, str):
        return None
    token = name.strip().casefold()
    if token in MISSION_FLAG_BITS:
        return token
    return None
