import logging
from pathlib import Path
from typing import Set, Dict, List, Optional
from common import fs_data
from common.sexp import SexpCache
import yaml
from FSIF_to_FS2_Converter.data_models import Mission
from FSIF_to_FS2_Converter import briefing_icon_types
from FSIF_to_FS2_Converter.tts_provider_base import TTS_PROVIDERS
from FSIF_to_FS2_Converter.validate_sexp_scalar_styles import validate_sexp_styles

from .diagnostics import Diagnostic, locate, report
from .event_index import EventIndex
from .ascii_checks import AsciiChecksMixin
from .sexp_checks import SexpChecksMixin
from .spatial import SpatialChecksMixin
from .ship_wing_checks import ShipWingChecksMixin
from .environment import EnvironmentChecksMixin
from .briefing import BriefingChecksMixin
from .misc import MiscChecksMixin
from .balance import BalanceChecksMixin

logger = logging.getLogger(__name__)

class Validator(
    AsciiChecksMixin,
    SexpChecksMixin,
    SpatialChecksMixin,
    ShipWingChecksMixin,
    EnvironmentChecksMixin,
    BriefingChecksMixin,
    MiscChecksMixin,
    BalanceChecksMixin,
):
    """Aggregate FSIF invariant checker.

    Composes all mixin validation passes into a single ``validate()`` call.
    Each mixin enforces a distinct category of FSIF invariants (ASCII content,
    SEXP structure, spatial design guidelines, ship/wing constraints,
    environment tokens, briefing schema, and miscellaneous fields).

    Invariant contract:
    - ``validate()`` returns True when no errors are accumulated, even if
      warnings are present.  A single recorded error causes False.
    - Mixins record diagnostics via ``log_error`` and ``log_warning``.
      The message lists reflect only outstanding findings.
    - Reference data loaded in ``load_reference_data()`` is the sole source
      of truth for canonical token sets used during validation.
    """

    def __init__(
        self,
        mission: Mission,
        root_dir: Path,
        fsif_path: Optional[Path] = None,
        tts_provider: Optional[str] = None,
        fsif_root_node: Optional[yaml.Node] = None,
        fs2_path: Optional[Path] = None,
    ):
        self.mission = mission
        self.root_dir = root_dir
        self.fsif_path = fsif_path
        self.fs2_path = fs2_path
        self.fsif_root_node = fsif_root_node
        self.tts_provider = tts_provider.lower() if tts_provider else None
        self.documentation_dir = root_dir / 'Documentation'
        
        self.diagnostics = []
        self.sexp_cache = SexpCache()
        
        # Reference Data Containers (Dynamic)
        self.non_ship_icon_types = briefing_icon_types.NON_SHIP_ICON_TYPES
        self.ship_icon_types = briefing_icon_types.SHIP_ICON_TYPES
        self.ship_classes: Set[str] = set()
        self.dockpoints: Dict[str, Set[str]] = {} # class -> set of dockpoints
        self.subsystems: Dict[str, Set[str]] = {} # class -> set of subsystems
        self.voices: Set[str] = set()
        self.fighter_bomber_classes: Set[str] = set()
        self.num_hardpoints: Dict[str, Dict[str, int]] = {}
        
        # Static Reference Data (from fs_data)
        self.allowed_teams = fs_data.ALLOWED_TEAMS
        self.allowed_priorities = fs_data.ALLOWED_PRIORITIES
        self.allowed_ai_classes = fs_data.ALLOWED_AI_CLASSES
        
        self.allowed_music_mission = fs_data.ALLOWED_MUSIC_MISSION
        self.allowed_music_briefing = fs_data.ALLOWED_MUSIC_BRIEFING
        
        self.allowed_icons = set(briefing_icon_types.ICON_TYPE_ID_BY_NAME.keys())
        
        self.allowed_nebula_patterns = fs_data.ALLOWED_NEBULA_PATTERNS
        self.allowed_nebula_poofs = fs_data.ALLOWED_NEBULA_POOFS
        self.allowed_nebula_storms = fs_data.ALLOWED_NEBULA_STORMS
        
        self.allowed_suns = fs_data.ALLOWED_SUNS
        self.allowed_planets = fs_data.ALLOWED_PLANETS
        self.allowed_nebulae_bitmaps = fs_data.ALLOWED_NEBULAE_BITMAPS
        
        # Merge all background bitmaps
        self.allowed_backgrounds = fs_data.ALLOWED_BACKGROUNDS

        # Asteroid / Debris field object variant token sets
        self.allowed_asteroid_field_variants = fs_data.ALLOWED_ASTEROID_FIELD_VARIANTS
        self.allowed_debris_field_variants = fs_data.ALLOWED_DEBRIS_FIELD_VARIANTS
        
        self.allowed_anchors_tokens = fs_data.ALLOWED_ANCHORS_TOKENS

        self.allowed_primary_weapons = fs_data.ALLOWED_PRIMARY_WEAPONS
        self.allowed_secondary_weapons = fs_data.ALLOWED_SECONDARY_WEAPONS
        self.allowed_weapons = fs_data.ALLOWED_WEAPONS
        
        self.load_reference_data()

    def load_reference_data(self):
        """Populate all token/reference sets used by the mixin validators.

        This is the single place where canonical data from ``fs_data`` and
        ``briefing_icon_types`` is copied into ``self.*`` attributes that the
        mixin checks use.  Any mixin that needs, for example, the set of valid
        ship classes, reads ``self.ship_classes`` rather than importing
        ``fs_data`` directly.

        Invariant: after this method returns, every reference set attribute
        required by a mixin check is populated; a mixin check must never fail
        with an ``AttributeError`` on a reference-set attribute.
        """
        # 1. Spacecraft Classes
        self.ship_classes = fs_data.ALLOWED_SHIP_CLASSES
        self.ship_metadata = fs_data.SHIP_CLASS_METADATA
        
        # 2. Dockpoints
        self.dockpoints = fs_data.ALLOWED_DOCKPOINTS
        
        # 3. Subsystems
        self.subsystems = fs_data.ALLOWED_SUBSYSTEMS
        
        # 4. Voices (Provider Aware)
        if self.tts_provider == 'elevenlabs':
            self.voices = fs_data.ALLOWED_VOICES_ELEVENLABS
        elif self.tts_provider == 'inworld':
            self.voices = fs_data.ALLOWED_VOICES_INWORLD
        elif self.tts_provider == 'google':
            self.voices = fs_data.ALLOWED_VOICES_GOOGLE
        else:
            # No provider was specified.  Voice-name validation is skipped
            # because there is no provider-specific registry to validate against.
            self.voices = set()

        # 6. Fighter/Bomber classes
        self.fighter_bomber_classes = fs_data.FIGHTER_BOMBER_CLASSES

        # 7. Hardpoints
        self.num_hardpoints = fs_data.NUM_OF_HARDPOINTS

        # 8. Ship bounding boxes
        self.ship_bounding_boxes = fs_data.SHIP_BOUNDING_BOXES

    def _ship_role(self, ship_class: str) -> Optional[str]:
        return self.ship_metadata.get(ship_class, {}).get("role")


    def should_validate_voice_names(self) -> bool:
        """Return True when a real TTS provider was specified for voice validation."""
        return self.tts_provider in TTS_PROVIDERS


    @property
    def errors(self) -> List[str]:
        return [d.message for d in self.diagnostics if d.severity == "error"]

    @property
    def warnings(self) -> List[str]:
        return [d.message for d in self.diagnostics if d.severity == "warning" and not d.acknowledged]

    def _record(self, severity, msg, code, field, subjects, evidence=None, correction=None):
        # A balance waiver covers the whole mission. Point its reader at the force list.
        location = "entities" if code == "MISSION_BALANCE" else field
        record = Diagnostic(code, severity, field, tuple(subjects), msg, evidence, correction,
                            **locate(self.fsif_root_node, location, subjects))
        if record not in self.diagnostics:
            self.diagnostics.append(record)

    def log_error(self, msg, *, code="VALIDATION_ERROR", field="mission", subjects=()):
        self._record("error", msg, code, field, subjects)

    def log_warning(self, msg, *, code="VALIDATION_WARNING", field="mission", subjects=(),
                    evidence=None, correction=None):
        self._record("warning", msg, code, field, subjects, evidence, correction)

    def apply_acknowledgements(self):
        reasons = {(a.code, a.field, subject): a.reason
                   for a in self.mission.acknowledgements for subject in a.subjects}
        if not reasons:
            return
        matched = set()
        for d in self.diagnostics:
            if d.severity != "warning":
                continue
            keys = [(d.code, d.field, s) for s in d.subjects]
            matched.update(k for k in keys if k in reasons)
            if keys and all(k in reasons for k in keys):
                d.acknowledged = True
                d.rationale = " ".join(dict.fromkeys(reasons[k] for k in keys))
                logger.info("[ACKNOWLEDGED] %s %s. %s", d.code, ", ".join(d.subjects), d.rationale)
        for code, field, subject in sorted(reasons.keys() - matched):
            self.log_warning(f"Stale acknowledgement for {code} at {field} '{subject}'. Remove or update it.",
                             code="STALE_ACKNOWLEDGEMENT", field="validation.acknowledgements", subjects=(subject,))

    def diagnostic_report(self):
        return report(self.diagnostics, getattr(self, "debrief_coverage", None))

    def validate(self, *, check_player_outcomes: bool = True) -> bool:
        """Run core checks and report outstanding diagnostics for standalone callers."""
        self.collect(check_player_outcomes=check_player_outcomes)
        return self.finish()

    def collect(self, *, check_player_outcomes=True, loader_diagnostics=(), advanced=False):
        """Start a fresh validation pass, deferring reporting until advanced checks finish."""
        self.diagnostics = list(loader_diagnostics)
        self.sexp_cache = SexpCache()
        self.event_index = EventIndex(self.mission, self.sexp_cache)
        logger.info("[INFO] [Validator] Starting validation...")
        
        self.validate_global_names()
        self.validate_ascii_text_fields()
        self.validate_mission_info()
        self.validate_mission_filename_length()
        self.validate_environment()
        self.validate_mission_scale_recommendations()
        self.validate_3d_mission_design()
        self.validate_spawn_collisions()
        self.validate_waypoint_collisions()
        self.validate_shared_waypoint_orders()
        self.validate_ships()
        self.validate_no_shields_flag_applicability()
        self.validate_cargo_field()
        self.validate_wings()
        self.validate_standalone_wing_name_patterns()
        self.validate_large_ship_escort_recommendation()
        self.validate_large_ship_orientation_defaults()
        self.validate_orientation_ignored_for_nonhyperspace_arrival()
        self.validate_start_ship()
        self.validate_player_setup()
        self.validate_docking()
        self.validate_reinforcements()
        self.validate_anchors()
        self.validate_asteroid_field_object_variants()
        self.validate_asteroid_targets()
        self.validate_messages()
        self.validate_briefing()
        self.validate_debriefing()
        self.validate_command_briefing()
        self.validate_briefing_span_tags()
        self.validate_briefing_text_styling_scope()
        self.validate_mission_has_briefing_text_styling()
        self.validate_sexps(advanced=advanced)
        self.validate_mission_logic()
        self.validate_audio()
        self.validate_goals_and_directives()
        self.validate_directive_text_sexp_compatibility()
        self.validate_ship_vanish_departure_conflicts()
        if check_player_outcomes:
            self.validate_player_ship_outcome_sexps()
        self.validate_message_usage_and_speakers()
        self.validate_mission_balance()

        # Validate SEXP scalar styles (YAML block format check)
        if self.fsif_root_node is not None or self.fsif_path:
            style_errors = validate_sexp_styles(fsif_path=self.fsif_path, root_node=self.fsif_root_node)
            if style_errors:
                for e in style_errors:
                    self.log_error(e)
        
    def finish(self):
        """Apply acknowledgements after all passes and log each outstanding finding once."""
        self.apply_acknowledgements()
        totals = self.diagnostic_report()["totals"]
        logger.info("[Validator] %d errors, %d outstanding warnings, %d acknowledged",
                    totals["errors"], totals["warnings"], totals["acknowledged"])
        if totals["warnings"]:
            logger.warning("\n[WARNING] [Validator] Warnings (%d):", totals["warnings"])
            for d in self.diagnostics:
                if d.severity == "warning" and not d.acknowledged:
                    logger.warning("[WARNING] %s" if d.code == "SEXP_WARNING" else "  - %s", d.message)

        if totals["errors"]:
            logger.error("\n[ERROR] [Validator] Errors (%d):", totals["errors"])
            for d in self.diagnostics:
                if d.severity == "error":
                    logger.error("[FAIL] %s" if d.code == "SEXP_ARGUMENT" else "  - %s", d.message)
            logger.error("\n[FAILED] [Validator] Validation FAILED.")
            return False
            
        logger.info("[SUCCESS] [Validator] Validation PASSED.")
        return True
