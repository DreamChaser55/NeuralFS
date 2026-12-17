import argparse
import sys
import yaml
import logging
from collections import defaultdict
from pathlib import Path
from typing import List, Optional
from pydantic import BaseModel, Field, ConfigDict, ValidationError, field_validator, model_validator

if not __package__:  # Direct invocation from a source checkout.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from FCIF_to_FC2_Converter.campaign_missions import MissionFile
from common.text_styling_utils import format_xstr
from common.utils import atomic_text_output, conversion_output, sanitize_path
from common.validation_utils import AsciiStr, FsoIdentifier, MAX_FSO_FILENAME_LENGTH, XstrText
from common.fs_data import ALLOWED_SHIP_CLASSES, ALLOWED_WEAPONS
from common.ship_catalog import player_class_warning
from common.yaml_loader import UniqueKeyLoader

SUCCESS_LEVEL = 25
logging.addLevelName(SUCCESS_LEVEL, "SUCCESS")

logger = logging.getLogger(__name__)

# --- FCIF Data Models ---

class CampaignInfo(BaseModel):
    """Pydantic model for the ``campaign:`` section of an FCIF file.

    Represents the top-level campaign metadata that is emitted into the ``.fc2``
    header.

    Fields:
        name:        Display name of the campaign.  Written verbatim after
                     ``$Name:`` in the generated ``.fc2`` file.
        description: Human-readable campaign description.  Wrapped in an
                     ``XSTR(...)`` block for FSO localization support.

    Constraints (enforced by field validators):
        - Both fields must be pure ASCII (non-ASCII characters raise
          ``ValidationError``).
        - ``description`` must not contain double-quote characters (``"``),
          because it is emitted inside a quoted FSO string; a ``"`` would break
          the ``.fc2`` SEXP parser.

    Unrecognized extra fields are rejected (``extra='forbid'``).
    """
    model_config = ConfigDict(extra='forbid')
    name: FsoIdentifier
    description: XstrText


class StartingLoadout(BaseModel):
    """Pydantic model for the ``starting_loadout:`` section of an FCIF file.

    Specifies the ship classes and weapons that are available to the player at
    campaign start.  In FSO, all ships and weapons are locked by default; only
    items listed here (or unlocked via ``allow-ship``/``allow-weapon`` SEXPs in
    a prior mission) will appear on the loadout screen.

    Fields:
        ships:   List of FSO ship class tokens available at campaign start
                 (e.g. ``"GTF Ulysses"``).  Defaults to an empty list.
        weapons: List of FSO weapon tokens available at campaign start
                 (e.g. ``"ML-16 Laser"``).  Defaults to an empty list.

    Constraints (enforced by field validators):
        - All entries must be pure ASCII.
        - Every ship token must be a recognized FSO ship class
          (checked against ``ALLOWED_SHIP_CLASSES``).
        - Every weapon token must be a recognized FSO weapon token
          (checked against ``ALLOWED_WEAPONS``).

    These lists are written verbatim as ``+Starting Ships:`` and
    ``+Starting Weapons:`` in the generated ``.fc2`` file.

    Unrecognized extra fields are rejected (``extra='forbid'``).
    """
    model_config = ConfigDict(extra='forbid')
    ships: List[AsciiStr] = Field(default_factory=list)
    weapons: List[AsciiStr] = Field(default_factory=list)

    @field_validator('ships', 'weapons', mode='before')
    @classmethod
    def null_as_empty(cls, value):
        return [] if value is None else value

    @field_validator('ships')
    @classmethod
    def validate_ships(cls, v: List[str]) -> List[str]:
        for ship in v:
            if ship not in ALLOWED_SHIP_CLASSES:
                raise ValueError(f"Ship '{ship}' is not a valid FSO ship class token.")
        return v

    @field_validator('weapons')
    @classmethod
    def validate_weapons(cls, v: List[str]) -> List[str]:
        for weapon in v:
            if weapon not in ALLOWED_WEAPONS:
                raise ValueError(f"Weapon '{weapon}' is not a valid FSO weapon token.")
        return v

class CampaignMission(BaseModel):
    """Pydantic model for a single entry in the ``missions:`` list of an FCIF file.

    Each ``CampaignMission`` corresponds to one ``$Mission:`` block written into
    the ``.fc2`` file.  The order of missions in the FCIF list determines
    campaign progression; the first mission is the starting mission and the last
    one targets ``end-of-campaign``.

    Fields:
        filename:      The bare ``.fs2`` filename of the mission
                       (e.g. ``"m01.fs2"``).  Must not include directory
                       components.  Written after ``$Mission:`` in the ``.fc2``
                       file.
        success_goal:  Name of a mission goal that must be *true* (succeeded)
                       to advance to the next mission.  Emits
                       ``is-previous-goal-true`` in the generated SEXP formula.
        success_event: Name of a mission event that must be *true* (fired) to
                       advance.  Emits ``is-previous-event-true``.
        failure_goal:  Name of a mission goal that must be *false* (failed) to
                       advance.  Emits ``is-previous-goal-false``.
        failure_event: Name of a mission event that must be *false* (did not
                       fire) to advance.  Emits ``is-previous-event-false``.

    At most one advance condition field may be set per mission; setting more
    than one is a ``ValidationError``.  If no condition field is set the
    campaign advances unconditionally (the converter will log a warning).

    Constraints (enforced by field validators):
        - ``filename`` must end with ``.fs2``, must not contain path separators
          (``/`` or ``\\``), must be pure ASCII, and must not contain double
          quotes (``"``).
        - All four advance condition fields must not contain double quotes (``"``),
          because they are emitted inside quoted strings in ``.fc2`` SEXP logic.
        - All string fields must be pure ASCII.

    Unrecognized extra fields are rejected (``extra='forbid'``).
    """
    model_config = ConfigDict(extra='forbid')
    filename: FsoIdentifier = Field(max_length=MAX_FSO_FILENAME_LENGTH)
    success_goal: Optional[FsoIdentifier] = None
    success_event: Optional[FsoIdentifier] = None
    failure_goal: Optional[FsoIdentifier] = None
    failure_event: Optional[FsoIdentifier] = None

    @field_validator('filename')
    @classmethod
    def validate_filename(cls, v: str) -> str:
        """Reject filenames that contain path separators, lack the .fs2 extension, or contain double quotes."""
        if '/' in v or '\\' in v:
            raise ValueError(
                f"Mission filename must be only the bare mission file name, such as 'missionname.fs2'; "
                f"it must not contain path separators ('/' or '\\'). Found: '{v}'. "
            )
        if not v.lower().endswith('.fs2'):
            raise ValueError(
                f"Mission filename must end with the '.fs2' extension. Found: '{v}'. "
                f"Example of a correct value: 'missionname.fs2'."
            )
        return v

    @field_validator('success_goal', 'success_event', 'failure_goal', 'failure_event')
    @classmethod
    def validate_condition_name(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and not value.strip():
            raise ValueError("An advance condition name must contain text. Omit the field for unconditional advancement.")
        return value

    @model_validator(mode='after')
    def check_mutual_exclusivity(self) -> 'CampaignMission':
        """Ensure at most one advance condition field is set per mission."""
        condition_fields = {
            'success_goal': self.success_goal,
            'success_event': self.success_event,
            'failure_goal': self.failure_goal,
            'failure_event': self.failure_event,
        }
        set_fields = [name for name, value in condition_fields.items() if value is not None]
        if len(set_fields) > 1:
            raise ValueError(
                f"Mission '{self.filename}': only one advance condition field may be set per mission, "
                f"but found: {', '.join(set_fields)}. "
                f"Use exactly one of: success_goal, success_event, failure_goal, failure_event."
            )
        return self

SUPPORTED_FCIF_VERSIONS = {"1.0"}

class FCIF(BaseModel):
    """Pydantic model for the complete FCIF campaign definition file.

    This is the top-level model that captures the full contents of a ``.fcif``
    YAML file.  It is produced by ``load_fcif()`` and consumed by
    ``process_campaign()`` to generate a ``.fc2`` campaign file for FSO.

    Fields:
        fcif_version:    FCIF format version string.  Must be ``"1.0"``; any
                         other value causes a ``ValidationError``.  Non-string
                         values (e.g. bare YAML numbers such as ``1.0``) are
                         coerced to string before the version check.
        campaign:        Top-level campaign metadata (name, description).
        starting_loadout: Ships and weapons available to the player from the
                         start of the campaign.
        missions:        Ordered list of missions.  The sequence determines
                         campaign progression.

    Unrecognized extra fields are rejected (``extra='forbid'``).
    """
    model_config = ConfigDict(extra='forbid')
    fcif_version: str = "1.0"
    
    @field_validator('fcif_version', mode='before')
    @classmethod
    def cast_version_to_str(cls, v) -> str:
        return str(v)

    campaign: CampaignInfo
    starting_loadout: StartingLoadout
    missions: List[CampaignMission] = Field(min_length=1)

    @field_validator('missions')
    @classmethod
    def validate_unique_missions(cls, missions: List[CampaignMission]) -> List[CampaignMission]:
        seen = set()
        for mission in missions:
            name = mission.filename.casefold()
            if name in seen:
                raise ValueError(
                    f"Duplicate campaign mission filename '{mission.filename}'. "
                    "Mission filenames must be unique regardless of case."
                )
            seen.add(name)
        return missions

    @model_validator(mode='after')
    def check_version(self) -> 'FCIF':
        """Reject unsupported FCIF versions."""
        if self.fcif_version not in SUPPORTED_FCIF_VERSIONS:
            raise ValueError(
                f"Unsupported fcif_version: {self.fcif_version}. "
                f"Supported versions: {sorted(SUPPORTED_FCIF_VERSIONS)}"
            )
        return self

# --- Logic ---

def load_fcif(path: Path) -> Optional[FCIF]:
    """Load and validate an FCIF YAML file, returning the hydrated model.

    Reads the file at *path*, parses it as YAML, and constructs an ``FCIF``
    Pydantic model from the resulting dictionary.  All schema constraints
    (field types, ASCII requirements, version check, mutual exclusivity of
    advance conditions, etc.) are enforced during construction.

    Args:
        path: Filesystem path to the ``.fcif`` file to load.

    Returns:
        A validated ``FCIF`` instance on success, or ``None`` if any of the
        following errors occur:

        - ``yaml.YAMLError``: the file is not valid YAML.
        - ``pydantic.ValidationError``: the YAML data fails schema validation.
        - Any other exception (e.g. ``OSError`` for a missing/unreadable file).

    All errors are logged at ERROR level before returning ``None``.
    """
    try:
        with open(path, 'r', encoding='utf-8') as f:
            data = yaml.load(f, Loader=UniqueKeyLoader)
        return FCIF(**data)
    except yaml.YAMLError as e:
        logger.error(f"Error parsing YAML: {e}")
        return None
    except ValidationError as e:
        logger.error(f"Validation Error:\n{e}")
        return None
    except Exception as e:
        logger.error(f"Error loading file: {e}")
        return None

def quote_string(s: str) -> str:
    """Formats a string for SEXP (quoted)."""
    return f'"{s}"'

def campaign_advance_condition(mission: CampaignMission) -> Optional[str]:
    """
    Determines the advance condition SEXP for a mission based on its condition field.

    Returns the condition SEXP string, or None if the mission advances unconditionally.

    Mapping:
        success_goal  -> ( is-previous-goal-true  "mission" "name" )
        success_event -> ( is-previous-event-true  "mission" "name" )
        failure_goal  -> ( is-previous-goal-false  "mission" "name" )
        failure_event -> ( is-previous-event-false "mission" "name" )
    """
    filename_quoted = quote_string(mission.filename)

    if mission.success_goal:
        return f'( is-previous-goal-true {filename_quoted} {quote_string(mission.success_goal)} )'
    if mission.success_event:
        return f'( is-previous-event-true {filename_quoted} {quote_string(mission.success_event)} )'
    if mission.failure_goal:
        return f'( is-previous-goal-false {filename_quoted} {quote_string(mission.failure_goal)} )'
    if mission.failure_event:
        return f'( is-previous-event-false {filename_quoted} {quote_string(mission.failure_event)} )'

    return None  # Unconditional

def generate_formula(mission: CampaignMission, next_mission_filename: Optional[str]) -> str:
    """
    Generates the mission progression logic (formula).

    Logic:
    - If an advance condition field is present (success_goal, success_event,
      failure_goal, or failure_event):
        ( cond
           ( ( <condition-sexp> ) ( next-mission "next" ) )
           ( ( true ) ( next-mission "current" ) )
        )
    - If no condition field is set (unconditional):
        ( cond
           ( ( true ) ( next-mission "next" ) )
           ( ( true ) ( next-mission "current" ) )
        )
    - If it's the last mission (next_mission_filename is None):
        Target is ( end-of-campaign ) instead of ( next-mission ... )
    """

    filename_quoted = quote_string(mission.filename)

    # Determine the "success" action
    if next_mission_filename:
        next_action = f'( next-mission {quote_string(next_mission_filename)} )'
    else:
        next_action = '( end-of-campaign )'

    # Repeat action (fallback)
    repeat_action = f'( next-mission {filename_quoted} )'

    # Build branches
    branches = []

    # Branch 1: Advance condition check
    condition = campaign_advance_condition(mission)
    if condition:
        branches.append(f'( {condition} {next_action} )')
    else:
        # Unconditional advancement
        branches.append(f'( ( true ) {next_action} )')

    # Branch 2: Fallback (Repeat)
    # Always added for robustness and to match standard format
    branches.append(f'( ( true ) {repeat_action} )')

    # Wrap in cond
    formula_body = "\n   ".join(branches)
    return f"( cond\n   {formula_body}\n)"

def write_fc2(fcif: FCIF, output_path: Path):
    """Write the ``.fc2`` campaign file for the given validated FCIF data.

    Generates the full FSO ``.fc2`` text format and writes it to *output_path*.
    The generated file always uses Unix line endings (``\\n``) and UTF-8
    encoding.

    Output structure:
        - ``$Name:`` / ``$Type: single`` header.
        - ``+Description: XSTR(...)`` block (FSO localization wrapper).
        - ``+Starting Ships: (...)`` and ``+Starting Weapons: (...)`` lines.
        - One ``$Mission:`` block per entry in ``fcif.missions``, each
          containing ``+Flags:``, ``+Main Hall:``, ``+Formula:``, ``+Level:``,
          and ``+Position:`` fields.
        - ``#End`` terminator.

    The ``+Formula:`` for each mission is generated by ``generate_formula()``,
    which encodes the campaign progression logic as a ``( cond ... )`` SEXP.
    The level index (``+Level:``) is zero-based and increments with each
    mission; ``+Position:`` is always ``1`` for linear campaigns.

    Args:
        fcif:        Validated ``FCIF`` model to convert.
        output_path: Filesystem path where the ``.fc2`` file will be written.

    Raises:
        OSError: if the output file cannot be opened or written.
    """
    
    with atomic_text_output(output_path) as f:
        # Header
        f.write(f"$Name: {fcif.campaign.name}\n")
        f.write("$Type: single\n")
        
        # Description with XSTR
        # Using -1 for ID as per standard for non-localized text, or allow tool to handle IDs later
        f.write("+Description:\n")
        f.write(f' {format_xstr(fcif.campaign.description, multiline=True)}\n')
        f.write("$end_multi_text\n\n")
        
        # Starting Loadout
        ships_str = ' '.join([f'"{s}"' for s in fcif.starting_loadout.ships])
        f.write(f'+Starting Ships: ( {ships_str} )\n\n')
        
        weapons_str = ' '.join([f'"{w}"' for w in fcif.starting_loadout.weapons])
        f.write(f'+Starting Weapons: ( {weapons_str} )\n\n')
        
        # Missions
        for i, mission in enumerate(fcif.missions):
            f.write(f"$Mission: {mission.filename}\n")
            
            f.write("+Flags: 0\n")
            f.write("+Main Hall: \n")
            
            # Logic
            next_mission = None
            if i < len(fcif.missions) - 1:
                next_mission = fcif.missions[i+1].filename
            
            formula = generate_formula(mission, next_mission)
            f.write(f"+Formula: {formula}\n")
            
            # Level and Position
            # Level increments, Position is usually 1 in linear campaigns
            f.write(f"\n+Level: {i}\n")
            f.write("+Position: 1\n\n")
            
        f.write("#End\n")

# --- Campaign Loadout Check ---

def check_campaign_player_loadouts(fcif: 'FCIF', input_path: Path, sources=None) -> bool:
    """Check required loadouts against starting equipment and earlier grants.

    A required item with only conditional grants produces a warning. A
    required item without a possible grant produces an error. A missing
    FSIF file yields a warning. A present file must parse successfully.
    """
    for ship in fcif.starting_loadout.ships:
        if warning := player_class_warning(ship):
            logger.warning("Campaign starting_loadout.ships: %s", warning)

    guaranteed = {("allow-ship", ship) for ship in fcif.starting_loadout.ships}
    guaranteed.update(("allow-weapon", weapon) for weapon in fcif.starting_loadout.weapons)
    conditional = defaultdict(list)
    unreachable = defaultdict(list)
    has_conditional_requirements = False

    if sources is None:
        sources = _read_sources(fcif, input_path)
    for source in sources:
        fsif_path = source.path
        if source.unavailable:
            logger.warning("Campaign loadout check: %s. Skipping check for this mission.", source.error)
            continue
        if source.error:
            logger.error("Campaign loadout check failed: %s", source.error)
            return False
        ships, weapons = source.data.player_loadout()
        required = {("allow-ship", ship) for ship in ships}
        required.update(("allow-weapon", weapon) for weapon in weapons)
        unproven = required - guaranteed
        for key in sorted(unproven & conditional.keys()):
            has_conditional_requirements = True
            logger.warning(
                "Campaign loadout check: '%s' needs '%s', which has only conditional grants in %s. "
                "Tie the grant to the advance condition, add it to 'starting_loadout', or verify its "
                "availability on advancing routes in FreeSpace Open.",
                fsif_path.name, key[1], ", ".join(conditional[key]),
            )
        missing = sorted(unproven - conditional.keys())
        missing_ships = [item for op, item in missing if op == "allow-ship"]
        missing_weapons = [item for op, item in missing if op == "allow-weapon"]

        if missing_ships or missing_weapons:
            error_msg = f"Campaign loadout check failed in mission '{fsif_path.name}':\n"
            if missing_ships:
                error_msg += "  The following player ship class(es) were used but not granted:\n"
                for s in missing_ships:
                    error_msg += f"    - \"{s}\"\n"
            if missing_weapons:
                error_msg += "  The following player weapon(s) were used but not granted:\n"
                for w in missing_weapons:
                    error_msg += f"    - \"{w}\"\n"
            for key in missing:
                if key in unreachable:
                    error_msg += (f"  Grant for '{key[1]}' is unreachable on the advance path in "
                                  f"{', '.join(unreachable[key])}.\n")
            error_msg += "Actionable advice: Add them to 'starting_loadout' in the FCIF or grant them via 'allow-ship'/'allow-weapon' SEXP in a previous mission."
            logger.error(error_msg)
            return False

        guaranteed.update(source.guaranteed_unlocks)
        for grant in source.unlocks:
            locations = conditional if grant.reachable else unreachable
            locations[grant.operator, grant.item].append(f"'{fsif_path.name}' event '{grant.event}'")

    if has_conditional_requirements:
        logger.info("Campaign loadout check passed with conditional unlocks to verify.")
    else:
        logger.info("Campaign loadout check passed: all player ships and weapons are covered.")
    return True


def _read_sources(fcif: FCIF, input_path: Path):
    directory = input_path.parent / "fsif"
    return [MissionFile.read(directory / Path(mission.filename).with_suffix(".fsif"),
                             _get_advance_condition_reference(mission)) for mission in fcif.missions]


def _get_advance_condition_reference(mission: 'CampaignMission'):
    """Return the active advance condition for a mission as a structured tuple.

    Inspects the four mutually exclusive advance condition fields on *mission*
    and returns metadata about the one that is set.  If no condition is set,
    all three tuple elements are ``None``.

    The returned ``collection_key`` indicates which FSIF ``mission_flow``
    sub-list to search when verifying the reference (``"goals"`` for goal-based
    conditions, ``"events"`` for event-based conditions).

    Args:
        mission: The ``CampaignMission`` entry to inspect.

    Returns:
        A 3-tuple ``(field_name, referenced_name, collection_key)`` where:

        - *field_name* is the FCIF field that is set (e.g. ``"success_goal"``).
        - *referenced_name* is the goal or event name string that was authored.
        - *collection_key* is ``"goals"`` or ``"events"``.

        Returns ``(None, None, None)`` when no advance condition is set.
    """
    if mission.success_goal is not None:
        return ("success_goal", mission.success_goal, "goals")
    if mission.failure_goal is not None:
        return ("failure_goal", mission.failure_goal, "goals")
    if mission.success_event is not None:
        return ("success_event", mission.success_event, "events")
    if mission.failure_event is not None:
        return ("failure_event", mission.failure_event, "events")
    return (None, None, None)


def check_campaign_advance_condition_references(fcif: 'FCIF', input_path: Path, sources=None) -> bool:
    """Verify that every advance condition references an existing goal or event.

    For each mission that has an advance condition field set
    (``success_goal``, ``failure_goal``, ``success_event``, or
    ``failure_event``), this function:

    1. Infers the path to the corresponding ``.fsif`` file from the campaign directory.
    2. Reads and parses the FSIF file as raw YAML.
    3. Extracts every goal/event ``name`` from
       ``mission_flow.goals`` or ``mission_flow.events`` (depending on the
       condition type).
    4. Checks that the referenced name is present in the extracted set.

    Missions without any advance condition field are silently skipped.

    All failures in this function are **fatal** — the function accumulates
    errors across all missions and returns ``False`` if any reference check
    fails.  Unlike the loadout check, a missing or unparseable FSIF for a
    mission *with* an advance condition is also a fatal error (not a warning),
    because the reference cannot be verified.

    When all references are valid, a confirmation INFO message is logged.

    Args:
        fcif:       Validated ``FCIF`` model containing the ordered missions.
        input_path: Path to the ``.fcif`` file being converted; used to
                    resolve the sibling ``fsif/`` directory.

    Returns:
        ``True`` if every advance condition reference resolves to a defined
        goal or event in the corresponding FSIF file (or if no missions have
        advance conditions).  ``False`` if any reference cannot be resolved.
    """
    ok = True

    if sources is None:
        sources = _read_sources(fcif, input_path)
    for mission, source in zip(fcif.missions, sources):
        field_name, referenced_name, collection_key = _get_advance_condition_reference(mission)
        if referenced_name is None:
            continue
        fsif_path = source.path
        if source.error:
            logger.error("Campaign advance condition reference check failed in mission '%s', field '%s': %s",
                         mission.filename, field_name, source.error)
            ok = False
            continue
        flow = source.data.mission_flow
        collection = getattr(flow, collection_key, None) or []
        defined_items = {item.name: item for item in collection if item.name}

        if referenced_name not in defined_items:
            if defined_items:
                available = ", ".join(f"'{n}'" for n in sorted(defined_items))
                available_hint = f"\n  Available {collection_key}: {available}"
            else:
                available_hint = f"\n  No {collection_key} are defined in mission_flow.{collection_key} of '{fsif_path.name}'."

            logger.error(
                f"Campaign advance condition reference check failed in mission '{mission.filename}':\n"
                f"  Field '{field_name}' references {collection_key[:-1]} '{referenced_name}', "
                f"but no {collection_key[:-1]} with that name exists in '{fsif_path}'."
                f"{available_hint}\n"
                f"  Actionable advice: Fix the FCIF condition name to match an existing "
                f"{collection_key[:-1]} in mission_flow.{collection_key}, or define the referenced "
                f"{collection_key[:-1]} in the FSIF mission file."
            )
            ok = False
            continue

        reference = defined_items[referenced_name]
        if collection_key == "events" and reference.formula:
            roots = source.sexp_cache.parse(reference.formula).roots
            if roots and field_name == "success_event":
                from FSIF_to_FS2_Converter.validator.event_checks import pending_at_end
                event_roots = {item.name: tree for item in flow.events or [] if item.formula
                               for tree in source.sexp_cache.parse(item.formula).roots}
                for goal in flow.goals or []:
                    if not goal.formula or not goal.name or (goal.type or "").lower() != "primary":
                        continue
                    tests = source.sexp_cache.parse(goal.formula).roots
                    if tests and any(pending_at_end(referenced_name, roots[0], goal.name, tests[0], event_roots)):
                        logger.warning("[WARNING] GOAL_PENDING_AT_END %s advances on '%s' before '%s' may be credited. "
                                       "Guard a separate ending event with goal success.",
                                       mission.filename, referenced_name, goal.name)
            if roots and roots[0].text.casefold() in {"every-time", "every-time-argument"}:
                logger.error(
                    "Mission '%s' uses repeating event '%s' (%s) for '%s'. Choose a one-shot event or a goal.",
                    mission.filename, referenced_name, roots[0].text, field_name,
                )
                ok = False

    if ok:
        logger.info("Campaign advance condition reference check passed: all referenced goals and events exist.")

    return ok


def check_campaign_advance_conditions(fcif: 'FCIF'):
    """Warn about missions that will advance unconditionally.

    Iterates over all missions in the campaign and logs a WARNING for each
    mission that has none of the four advance condition fields set
    (``success_goal``, ``success_event``, ``failure_goal``,
    ``failure_event``).  Such missions always advance to the next mission
    regardless of outcome, which is often unintentional.

    This check is **non-fatal** — it only logs warnings and does not affect
    the conversion result.  It is called by ``process_campaign()`` before the
    heavier reference and loadout checks.

    Args:
        fcif: Validated ``FCIF`` model whose missions are inspected.
    """
    for mission in fcif.missions:
        if not any([mission.success_goal, mission.success_event, mission.failure_goal, mission.failure_event]):
            logger.warning(f"Advance conditions check: Mission '{mission.filename}' has no advance conditions (success or failure goals/events) defined. It will advance unconditionally.")


def check_campaign_consistency(fcif: FCIF, input_path: Path, sources=None):
    """Report mixed providers, unlock events and inherited red-alert ship names."""
    if sources is None:
        sources = _read_sources(fcif, input_path)
    providers_by_type: dict[str, list[str]] = {}
    for index, source in enumerate(sources):
        if source.data is None:
            continue
        if index == 0 and source.data.is_red_alert():
            logger.warning(
                "Campaign consistency check: first mission '%s' has red_alert and no preceding mission to carry from.",
                source.path.name,
            )
        audio = source.data.audio
        if audio and audio.tts_provider:
            provider = audio.tts_provider.strip().lower()
            if provider in {"google", "elevenlabs", "inworld"}:
                providers_by_type.setdefault(provider, []).append(source.path.name)
        by_event = defaultdict(list)
        for grant in source.unlocks:
            if not grant.reachable:
                coverage = "unreachable on advancement"
            elif (grant.operator, grant.item) in source.guaranteed_unlocks:
                coverage = "item covered on advancement"
            else:
                coverage = "conditional on advancement"
            by_event[grant.event, coverage].append(f"{grant.operator}: {grant.item}")
        for (event, coverage), grants in by_event.items():
            logger.info("Campaign unlock audit: '%s' event '%s' grants %s (%s).",
                        source.path.name, event, ", ".join(grants), coverage)

    # Emit TTS provider mismatch warning if multiple real providers are mixed
    if len(providers_by_type) > 1:
        summary = "; ".join(
            f"{prov}: {', '.join(files)}"
            for prov, files in sorted(providers_by_type.items())
        )
        logger.warning(
            f"Campaign consistency check: multiple TTS providers are mixed across campaign missions ({summary}). "
            f"Use a single consistent audio.tts_provider across all missions in a campaign."
        )

    # 2. Check red_alert + red-alert-carry parity between adjacent missions
    for previous, current in zip(sources, sources[1:]):
        if previous.data is None or current.data is None:
            continue
        if not current.data.is_red_alert():
            continue
        curr_name, prev_name = current.path.name, previous.path.name
        curr_carry = current.data.carry_names()
        prev_carry = previous.data.carry_names()

        if not curr_carry:
            logger.warning(
                f"Campaign consistency check: red_alert mission '{curr_name}' has no ships or wings "
                f"with the 'red-alert-carry' flag. Verify whether carried ships/wings should be flagged "
                f"in both '{prev_name}' and '{curr_name}'."
            )
        else:
            missing_in_prev = sorted(curr_carry - prev_carry)
            if missing_in_prev:
                missing_str = ", ".join(f"'{n}'" for n in missing_in_prev)
                logger.warning(
                    f"Campaign consistency check: red_alert mission '{curr_name}' marks {missing_str} "
                    f"with 'red-alert-carry', but they are not flagged with 'red-alert-carry' in the "
                    f"preceding mission '{prev_name}'. Ensure carried ship/wing names match verbatim in both missions."
                )


def process_campaign(
    input_file: str,
    output_file: Optional[str] = None,
    validate_only: bool = False,
) -> bool:
    """Convert an FCIF campaign file to the FSO ``.fc2`` format.

    This is the main entry point for the conversion pipeline.  It orchestrates
    the following steps in order:

    1. **Input validation** — checks that *input_file* exists and has a
       ``.fcif`` extension.
    2. **FCIF loading** — calls ``load_fcif()`` to parse and schema-validate
       the YAML, including all Pydantic field constraints.
    3. **Advance condition warnings** — calls
       ``check_campaign_advance_conditions()`` to warn about missions that
       lack advance conditions and will advance unconditionally.
    4. **Advance condition reference check** (fatal) — calls
       ``check_campaign_advance_condition_references()`` to verify every
       referenced goal/event name exists in the corresponding FSIF file.
    5. **Player loadout check** (fatal) — calls
       ``check_campaign_player_loadouts()`` to verify that all player ships
       and weapons are unlocked before they are first used.
    6. **FC2 generation** — calls ``write_fc2()`` to emit the ``.fc2`` output
       file.  Skipped when ``validate_only=True``.

    Steps 3–5 are only executed when the campaign has at least one mission.
    The output file defaults to *input_file* with the extension replaced by
    ``.fc2`` when *output_file* is not supplied.

    Args:
        input_file:    Path to the ``.fcif`` source file.  May contain
                       surrounding quotes (handled by ``sanitize_path()``).
        output_file:   Optional path for the generated ``.fc2`` file.  When
                       ``None``, the output is written next to the input file
                       with the ``.fc2`` extension.  Ignored when
                       ``validate_only=True``.
        validate_only: When ``True``, run the full validation pipeline (steps
                       1–5) and return without writing a ``.fc2`` file.  Exit
                       status semantics are preserved: ``True`` on clean
                       validation, ``False`` on any validation failure.
                       Defaults to ``False`` (normal conversion behavior).

    Returns:
        ``True`` on success (the ``.fc2`` file was written, or validation
        passed in validate-only mode).
        ``False`` on any fatal error (file not found, validation failure,
        missing FSIF references, loadout violations, or write errors); the
        specific cause is logged at ERROR level before returning.
    """
    input_path = Path(sanitize_path(input_file))

    if not input_path.exists() or not input_path.is_file():
        logger.error(f"Input file not found at '{input_path}'")
        return False

    if input_path.suffix.lower() != '.fcif':
        logger.error("Input file must have a .fcif extension.")
        return False

    logger.info(f"Loading FCIF: {input_path}")
    fcif_data = load_fcif(input_path)
    
    if not fcif_data:
        return False

    sources = _read_sources(fcif_data, input_path)
    check_campaign_advance_conditions(fcif_data)
    if not check_campaign_advance_condition_references(fcif_data, input_path, sources):
        return False
    if not check_campaign_player_loadouts(fcif_data, input_path, sources):
        return False
    check_campaign_consistency(fcif_data, input_path, sources)

    # Validation-only / log-only mode: return here without writing FC2.
    if validate_only:
        logger.log(SUCCESS_LEVEL, f"Validation successful; no FC2 file written (validation-only mode).")
        return True

    try:
        output_path = conversion_output(input_path, output_file, '.fc2')
        logger.info(f"Converting '{fcif_data.campaign.name}' ({len(fcif_data.missions)} missions)...")
        write_fc2(fcif_data, output_path)
        logger.log(SUCCESS_LEVEL, f"Successfully wrote: {output_path}")
        return True
    except Exception as e:
        logger.error(f"Error writing output: {e}")
        return False


def main():
    parser = argparse.ArgumentParser(description="Convert FCIF (Freespace Campaign Intermediate Format) to FC2 format.")
    parser.add_argument("input", type=str, help="Input .fcif file")
    parser.add_argument("-o", "--output", type=str, help="Output .fc2 file (optional, defaults to input filename with .fc2 extension)")
    parser.add_argument("--validate-only", dest="validate_only", action="store_true", default=False,
                        help="Run all validation checks and exit without writing an FC2 file.")

    args = parser.parse_args()

    # Configure root logger for CLI
    logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(message)s")

    if args.validate_only and args.output:
        logging.info("[INFO] --validate-only is active: the -o/--output path will be ignored (no FC2 file will be written).")

    success = process_campaign(args.input, args.output, validate_only=args.validate_only)
    if not success:
        sys.exit(1)

if __name__ == "__main__":
    main()
