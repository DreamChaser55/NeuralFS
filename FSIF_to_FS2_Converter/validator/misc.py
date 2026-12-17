from pathlib import Path
from typing import Dict
from FSIF_to_FS2_Converter import fs_flags_constants
from common.validation_utils import MAX_FSO_FILENAME_LENGTH

class MiscChecksMixin:
    def validate_global_names(self):
        """
        Validate uniqueness and length of global entity names.
        
        Enforces:
        - Name length < 30 characters (FSO engine limit).
        - Case-insensitive uniqueness within namespaces (Objects, Events, Goals, Messages).
        """
        # Separate namespaces
        objects: Dict[str, tuple[str, str]] = {}
        events: Dict[str, tuple[str, str]] = {}
        goals: Dict[str, tuple[str, str]] = {}
        messages: Dict[str, tuple[str, str]] = {}
        
        def check(name, type_, scope):
            if not name: return
            
            # Length Limit
            if len(name) >= 30:
                self.log_error(f"{type_} '{name}' name length {len(name)} exceeds limit (<30).")
            
            # Duplicates in scope
            key = name.strip().casefold()
            if key in scope:
                existing_type, existing_name = scope[key]
                self.log_error(f"{type_} '{name}' conflicts with existing {existing_type} '{existing_name}'")
            else:
                scope[key] = (type_, name)

        # Objects Scope
        for s in self.mission.ships: check(s.name, "Ship", objects)
        for w in self.mission.wings: check(w.name, "Wing", objects)
        for name in self.mission.waypoints: check(name, "Waypoint", objects)
        for j in self.mission.jump_nodes: check(j.name, "Jump Node", objects)
        
        # Events Scope
        for e in self.mission.events: check(e.name, "Event", events)
        
        # Goals Scope
        for g in self.mission.goals: check(g.name, "Goal", goals)
        
        # Messages Scope
        for m in self.mission.messages: check(m.name, "Message", messages)

    def validate_mission_info(self):
        """
        Validate top-level mission metadata flags.

        Invariant: every flag string in ``mission_info.flags`` must resolve to
        a known FSO mission-flag bit via ``fs_flags_constants.resolve_mission_flag``.
        Unknown flag strings are silently ignored by FSO, which means a typo
        would silently disable the intended behaviour.  Unknown flags are
        reported as warnings (non-fatal) rather than errors because FSO mods
        can introduce custom flags outside the built-in set.
        """
        # Validate flags
        for f in self.mission.mission_info.flags:
            # We check if it maps to a known flag bit
            canon = fs_flags_constants.resolve_mission_flag(f)
            if not canon:
                self.log_warning(f"Unknown mission flag: '{f}'")


    def validate_messages(self):
        """
        Validate message definitions.
        
        Checks that referenced voice names exist in the TTS registry when a
        real TTS provider was explicitly specified.  If no provider is known,
        voice-name validation is skipped because provider voice catalogs differ.
        """
        if not self.should_validate_voice_names():
            return

        for msg in self.mission.messages:
            # Voice Name
            if msg.voice_name and msg.voice_name not in self.voices:
                self.log_error(f"Message '{msg.name}' uses unknown voice_name '{msg.voice_name}'")

    def validate_audio(self):
        """
        Validate mission music selections against allowed tracks.
        """
        audio = self.mission.audio
        if audio.mission_music and audio.mission_music not in self.allowed_music_mission:
            self.log_error(f"Invalid mission_music '{audio.mission_music}'")
        if audio.briefing_music and audio.briefing_music not in self.allowed_music_briefing:
            self.log_error(f"Invalid briefing_music '{audio.briefing_music}'")

    def validate_mission_filename_length(self):
        """Validate that the output .fs2 mission filename does not exceed 30 characters.

        FSO uses the mission filename as an internal token; filenames longer
        than 30 characters (including the ``.fs2`` extension) are not supported
        by the engine. Use the actual destination when provided and otherwise
        infer the filename from the source path.
        """
        destination = self.fs2_path
        if destination is None and self.fsif_path is not None:
            destination = Path(self.fsif_path).with_suffix('.fs2')
        if destination is None:
            return
        fs2_name = Path(destination).name
        if len(fs2_name) > MAX_FSO_FILENAME_LENGTH:
            self.log_error(
                f"Output mission filename '{fs2_name}' is {len(fs2_name)} characters long, "
                f"which exceeds the FSO limit of {MAX_FSO_FILENAME_LENGTH} characters "
                f"(including the .fs2 extension)."
            )

    def validate_goals_and_directives(self):
        """
        Warn if the number of events with hud_directive_text is less than the number of goals.
        """
        num_goals = len(self.mission.goals)
        if num_goals == 0:
            return

        num_directives = sum(1 for event in self.mission.events if event.hud_directive_text)

        if num_directives < num_goals:
            self.log_warning(
                f"Mission has {num_goals} goal(s) but only {num_directives} event(s) with hud_directive_text. "
                f"It is highly recommended that every important mission goal has a corresponding "
                f"event with hud_directive_text so that the objective is visible on the player's HUD.",
                code="MISSING_GOAL_DIRECTIVES", field="mission_flow.goals",
            )
