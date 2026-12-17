import re
from dataclasses import dataclass
from enum import IntEnum
from typing import List, Set, Dict, Any, Iterator, Optional, Union

from common import fs_data
from common.ship_catalog import class_hint
from common.sexp import (
    SexpCache, SexpNode, SexpParser, argument_provider_for, argument_values,
    boolean_literal, integer_literal,
)
from FSIF_to_FS2_Converter import fs_flags_constants
from .generated_code.sexp_definitions import SEXP_DEFINITIONS, INT_MAX
from .generated_code.opf_definitions import *
from .generated_code.sexp_argument_logic import get_argument_type

# =============================================================================
# HELPER DATA (Derived from fs_data)
# =============================================================================

def is_fighter_bomber(ship_class: str) -> bool:
    """
    Determine if a ship class is a Fighter or Bomber.
    First checks fs_data.FIGHTER_BOMBER_CLASSES, which is generated from ship
    table fighter/bomber flags via fighter_bomber_hardpoints.md. Falls back to
    the older compatibility/prefix logic only when generated data is unavailable.
    """
    if not ship_class:
        return False

    fighter_bomber_classes = getattr(fs_data, 'FIGHTER_BOMBER_CLASSES', None)
    if fighter_bomber_classes:
        return ship_class in fighter_bomber_classes

    try:
        from FSIF_to_FS2_Converter.weapons_compatibility_data import WEAPON_COMPATIBILITY
        if ship_class in WEAPON_COMPATIBILITY:
            return True
    except ImportError:
        pass
        
    sc = ship_class.upper()
    return any(sc.startswith(p) for p in ["GTF", "GTB", "PVF", "PVB", "SF", "SB", "GVF", "GVB"])

# OPF types that resolve to a Ship or Wing name, used for subsystem context
SHIP_TYPE_OPFS = {
    OPF_SHIP,
    OPF_WING,
    OPF_SHIP_WING,
    OPF_SHIP_WING_WHOLETEAM,
    OPF_SHIP_WING_SHIPONTEAM_POINT,
    OPF_SHIP_WING_POINT,
    OPF_SHIP_WING_POINT_OR_NONE,
    OPF_SHIP_OR_NONE,
    OPF_SHIP_WITH_BAY,
    OPF_SHIP_NOT_PLAYER
}
AI_GOAL_SUBJECT_OPERATORS = {"add-goal", "add-ship-goal", "add-wing-goal", "remove-goal"}
MAX_AI_GOALS = 5  # ai/ai.h, per ship or wing

# Variadic operators whose trailing arguments form records. The generated
# signatures check individual positions but cannot detect a truncated record.
_MESSAGE_FIELDS = ("sender", "priority", "message", "delay in milliseconds")
_ARGUMENT_GROUPS = {
    "send-message-list": (0, _MESSAGE_FIELDS),
    "send-message-chain": (1, _MESSAGE_FIELDS),  # cancellation event first
    "set-sound-environment": (1, ("option", "value")),
    "update-sound-environment": (0, ("option", "value")),
    "set-explosion-option": (1, ("option", "value")),
    "tech-add-intel-xstr": (0, ("intel entry", "XSTR ID")),
    "tech-remove-intel-xstr": (0, ("intel entry", "XSTR ID")),
    "add-to-map": (1, ("key", "value")),
}

GUARD_OPERATORS = {"ai-guard", "ai-guard-wing"}
ATTACK_OPERATORS = {
    "ai-chase", "ai-chase-wing", "ai-destroy-subsystem",
    "ai-disable-ship", "ai-disable-ship-tactical", "ai-disarm-ship", "ai-disarm-ship-tactical",
}

# NeuralFS gameplay restriction. These orders have produced erratic behavior
# on non-fighters/non-bombers, especially large ships. Keep this independent
# of FRED's valid goals, which include fly-to-ship and chase-wing for capitals.
FIGHTER_BOMBER_ONLY_OPERATORS = GUARD_OPERATORS | {
    "ai-destroy-subsystem", "ai-disable-ship", "ai-disable-ship-tactical",
    "ai-disarm-ship", "ai-disarm-ship-tactical", "ai-evade-ship", "ai-ignore", "ai-ignore-new",
    "ai-chase-any", "ai-chase-ship-class", "ai-chase-ship-type", "ai-chase-wing",
    "ai-fly-to-ship", "ai-form-on-wing",
}

# FRED compatibility advice based on FSO 25.0.0 objecttypes.tbl and FreeSpace Port ship flags.
_COMMON_GOALS = {
    "ai-fly-to-ship", "ai-stay-near-ship", "ai-stay-still", "ai-play-dead",
    "ai-play-dead-persistent", "ai-waypoints", "ai-waypoints-once",
}
_CAPITAL_GOALS = _COMMON_GOALS | {"ai-chase", "ai-chase-wing", "ai-warp-out", "ai-warp"}
_DOCKING_GOALS = {"ai-dock", "ai-undock"}
_FIGHTER_GOALS = _CAPITAL_GOALS | FIGHTER_BOMBER_ONLY_OPERATORS | {"ai-keep-safe-distance"}
_SUPPORT_GOALS = _COMMON_GOALS | _DOCKING_GOALS | {"ai-keep-safe-distance", "ai-rearm-repair"}
_TRANSPORT_GOALS = _CAPITAL_GOALS | _DOCKING_GOALS

# Wing goals are copied to arriving ships without the direct assignment's
# name check. These AI routines assert or abort on a self-target. Guard
# explicitly skips the member, so it must not be added here.
_UNSAFE_MEMBER_TARGETS = {
    "ai-form-on-wing", "ai-stay-near-ship", "ai-fly-to-ship",
    "ai-evade-ship", "ai-ignore", "ai-ignore-new",
}
_FIRST_TARGET_GOALS = _UNSAFE_MEMBER_TARGETS | GUARD_OPERATORS | ATTACK_OPERATORS | {
    "ai-dock", "ai-rearm-repair", "ai-stay-still",
}


def _fred_goals(ship_class: str) -> Optional[Set[str]]:
    if is_fighter_bomber(ship_class):
        return _FIGHTER_GOALS
    role = fs_data.SHIP_CLASS_METADATA.get(ship_class, {}).get("role")
    if role == "repair_rearm":
        return _SUPPORT_GOALS
    if role in {"capital", "drydock"}:  # FSP drydocks have capital as their final type flag.
        return _CAPITAL_GOALS
    if role in {"cruiser", "transport", "freighter", "escapepod", "science vessel", "probe", "training drone"}:
        return _TRANSPORT_GOALS
    if role in {"cargo", "navbuoy", "sentrygun"}:
        return set()
    return None  # No reliable object type for this class.

# =============================================================================
# ARGUMENT-PROVIDER GUARD DATA
# =============================================================================

# OPF classes that expect a concrete, literal domain token (ship name, weapon name,
# message name, waypoint path, etc.).  Placing a dynamic argument-provider operator
# (such as for-players, any-of, random-of, for-ship-class …) in one of these slots
# is a type error in FSO/FRED because those operators supply <argument> expansion
# values, not concrete domain objects.
#
# This set should stay in sync with the OPF types that have explicit validators in
# SexpValidator._atom_validators, plus closely related ship/wing/point OPFs.
DOMAIN_LITERAL_OPFS = frozenset({
    OPF_SHIP,
    OPF_WING,
    OPF_SHIP_WING,
    OPF_SHIP_WING_WHOLETEAM,
    OPF_SHIP_WING_SHIPONTEAM_POINT,
    OPF_SHIP_WING_POINT,
    OPF_SHIP_WING_POINT_OR_NONE,
    OPF_SHIP_OR_NONE,
    OPF_SHIP_WITH_BAY,
    OPF_SHIP_NOT_PLAYER,
    OPF_POINT,
    OPF_SHIP_POINT,
    OPF_WAYPOINT_PATH,
    OPF_JUMP_NODE_NAME,
    OPF_MESSAGE,
    OPF_WHO_FROM,
    OPF_PRIORITY,
    OPF_AI_CLASS,
    OPF_IFF,
    OPF_WEAPON_NAME,
    OPF_SHIP_CLASS_NAME,
    OPF_SHIP_TYPE,
    OPF_SUBSYSTEM,
    OPF_SUBSYS_OR_GENERIC,
    OPF_DOCKER_POINT,
    OPF_DOCKEE_POINT,
    OPF_EVENT_NAME,
    OPF_GOAL_NAME,
    OPF_SHIP_FLAG,
    OPF_WING_FLAG,
    OPF_BACKGROUND_BITMAP,
    OPF_SUN_BITMAP,
    OPF_NEBULA_PATTERN,
    OPF_NEBULA_POOF,
    OPF_NEBULA_STORM_TYPE,
    OPF_SOUNDTRACK_NAME,
    OPF_AI_ORDER,
})

# Operators whose purpose is to supply dynamic argument values for the <argument>
# special data item used with when-argument / every-time-argument.  These operators
# are NOT valid as nested expressions in domain-literal argument slots and must be
# rejected there.
ARGUMENT_PROVIDER_OPERATORS = frozenset({
    "any-of",
    "every-of",
    "random-of",
    "random-multiple-of",
    "number-of",
    "first-of",
    "in-sequence",
    "for-counter",
    "for-ship-class",
    "for-ship-type",
    "for-ship-team",
    "for-ship-species",
    "for-players",
    "for-subsystems",
    "for-container-data",
    "for-map-container-keys",
})

DATA_ONLY_OPFS = frozenset({OPF_ANYTHING, OPF_CONTAINER_VALUE, OPF_DATA_OR_STR_CONTAINER})
STRING_OR_INDEX_OPFS = frozenset({OPF_GAME_SND, OPF_FIREBALL, OPF_WEAPON_BANK_NUMBER})
PLAYER_OUTCOME_OPERATORS = {
    "is-destroyed": 0,
    "is-destroyed-delay": 1,
    "has-departed": 0,
    "has-departed-delay": 1,
}
TEAM_NAMES = frozenset(team.casefold() for team in fs_data.ALLOWED_TEAMS)
SHIP_TYPE_NAMES = frozenset(ship_type.casefold() for ship_type in fs_data.ALLOWED_SHIP_TYPES)
_POINT_COMPONENT = r"(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)"
_POINT_VECTOR = re.compile(rf"\([ \t]?{_POINT_COMPONENT}(?:[ \t]{_POINT_COMPONENT}){{2}}[ \t]?\)")

# Reverse map from OPF integer constant to a human-readable name string, built
# lazily at module load time from the imported OPF_* constants.
OPF_NAMES: Dict[int, str] = {}
def _build_opf_names():
    import sys as _sys
    _mod = _sys.modules.get(__name__) or _sys.modules.get('advanced_sexp_validator')
    source = vars(_mod) if _mod else {}
    for _name, _val in source.items():
        if _name.startswith("OPF_") and isinstance(_val, int) and _val not in OPF_NAMES:
            OPF_NAMES[_val] = _name

# Build the OPF reverse map now that all OPF_* constants are in scope.
_build_opf_names()

# Construct a set of all known subsystem names (from all ships) for validation
# This allows checking if a subsystem name is at least valid for *some* ship,
# even if we can't determine the specific ship context.
ALL_KNOWN_SUBSYSTEMS = set()
for s_set in fs_data.ALLOWED_SUBSYSTEMS.values():
    ALL_KNOWN_SUBSYSTEMS.update(s_set)
ALL_KNOWN_SUBSYSTEMS.add("pilot") # Virtual subsystem always available
ALL_KNOWN_SUBSYSTEMS.add("hull") # Special target
ALL_KNOWN_SUBSYSTEMS.add("shields") # Special target

# Construct a set of all known dockpoints
ALL_KNOWN_DOCKPOINTS = set()
for d_set in fs_data.ALLOWED_DOCKPOINTS.values():
    ALL_KNOWN_DOCKPOINTS.update(d_set)

# =============================================================================
# CONSTANTS & ENUMS
# =============================================================================

# Return Types (What an operator produces) - From sexp.h/sexp_opr_t
class SexpReturnType(IntEnum):
    NONE = 0
    NUMBER = 4
    BOOL = 3
    NULL = 2  # Returns nothing (Action)
    AI_GOAL = 11
    POSITIVE = 14
    STRING = 12
    AMBIGUOUS = 17
    FLEXIBLE_ARGUMENT = 18 # Goober5000



# =============================================================================
# DATA STRUCTURES
# =============================================================================

class OperatorDef:
    """
    Metadata definition for a SEXP operator.
    Mirrors the 'sexp_oper' structure from FreeSpace Open's C++ engine.
    """
    def __init__(self, op_id: str, text: str, min_args: int, max_args: int, return_type: int):
        """
        Initialize an operator definition.
        :param op_id: The internal FSO operator ID constant (e.g., 'OP_WHEN').
        :param text: The string literal used in mission files (e.g., 'when').
        :param min_args: Minimum number of arguments required.
        :param max_args: Maximum number of arguments allowed.
        :param return_type: The return type of this operator (OPR_* constants).
        """
        self.id = op_id
        self.text = text
        self.min_args = min_args
        self.max_args = max_args
        self.return_type = return_type

class MissionContext:
    """
    Stores mission-specific entity names for reference validation.
    Enables checking if a ship, wing, event, or waypoint mentioned in a SEXP actually exists.
    """
    def __init__(self):
        """Initialize an empty mission context."""
        self.ships: Set[str] = set()
        self.wings: Set[str] = set()
        self.wing_members: Dict[str, Set[str]] = {}
        self.ship_to_class: Dict[str, str] = {} # ship name -> class name
        self.wing_to_template_class: Dict[str, str] = {} # wing name -> template class name
        self.ship_to_team: Dict[str, str] = {} # ship name -> team name
        self.wing_to_team: Dict[str, str] = {} # wing name -> team name
        self.variables: Dict[str, int] = {}
        self.events: Set[str] = set()
        self.goals: Set[str] = set()
        self.messages: Set[str] = set()
        self.waypoints: Dict[str, int] = {}
        self.jump_nodes: Set[str] = set()
        # The player start ship name, derived from player_setup.start_ship.
        # Used to detect the anti-pattern of checking the player ship with
        # has-departed-delay or is-destroyed-delay (the mission ends immediately
        # when the player departs or is destroyed, so these SEXPs can never trigger).
        self.player_start_ship: Optional[str] = None

    @classmethod
    def from_mission(cls, mission: Any) -> 'MissionContext':
        """
        Factory method to create a MissionContext from a converter's Mission object.
        :param mission: The hydrated data_models.Mission object.
        :return: A populated MissionContext instance.
        """
        ctx = cls()
        
        # 1. Ships (Standalone + Wing members)
        for s in mission.ships:
            ctx.ships.add(s.name)
            ctx.ship_to_class[s.name] = s.ship_class
            ctx.ship_to_team[s.name] = s.team
            
        # 2. Wings
        for w in mission.wings:
            ctx.wings.add(w.name)
            ctx.wing_members[w.name] = {member.name for member in w.ships}
            # Find class and team from template or ships
            if w.ships:
                ctx.wing_to_template_class[w.name] = w.ships[0].ship_class
                ctx.wing_to_team[w.name] = w.ships[0].team
            
        # 3. Events
        for e in mission.events:
            if e.name:
                ctx.events.add(e.name)
                
        # 4. Goals
        for g in mission.goals:
            ctx.goals.add(g.name)
            
        # 5. Messages
        for m in mission.messages:
            ctx.messages.add(m.name)
            
        # 6. Waypoints
        for wp_name, wp_list in mission.waypoints.items():
            ctx.waypoints[wp_name] = len(wp_list)

        # 7. Jump Nodes
        for jn in mission.jump_nodes:
            ctx.jump_nodes.add(jn.name)

        # 8. Variables (TODO: FSIF doesn't explicitly define variables yet)
        # ctx.variables["mission_time"] = SexpReturnType.NUMBER

        # 9. Player start ship (used to detect terminal-state SEXP anti-patterns)
        player_setup = getattr(mission, 'player_setup', None)
        if player_setup is not None:
            start_ship = getattr(player_setup, 'start_ship', None)
            if start_ship:
                ctx.player_start_ship = start_ship
        
        return ctx

    def is_declared_name(self, name: str) -> bool:
        return name in self.ships or name in self.wings or name in self.waypoints

    def known_name(self, node: SexpNode) -> Optional[str]:
        """A runtime choice is conclusive only if all possible values agree."""
        names = set(argument_values(node, is_declared_name=self.is_declared_name))
        return names.pop() if len(names) == 1 else None

    def teams_at_order(self, name: str, changes: List[SexpNode]) -> Set[str]:
        """Apply known changes to each member separately. A wing may now have mixed teams."""
        members = self.wing_members.get(name) or {name}
        teams = {member: self.ship_to_team.get(member, self.wing_to_team.get(name)) for member in members}
        for action in changes:
            new_team = self.known_name(action.children[0])
            if new_team not in fs_data.ALLOWED_TEAMS:
                continue
            for arg in action.children[1:]:
                target = self.known_name(arg)
                if target is None:
                    continue
                if target in self.wing_members:
                    for member in members.intersection(self.wing_members[target]):
                        teams[member] = new_team
                elif target in members:
                    teams[target] = new_team
                elif target.casefold() in TEAM_NAMES:
                    for member, team in teams.items():
                        if team and team.casefold() == target.casefold():
                            teams[member] = new_team
        return {team for team in teams.values() if team}

# =============================================================================
# OPERATOR DATABASE
# =============================================================================

OPERATORS = {}

def register_op(op_id, text, min_args, max_args, return_type):
    OPERATORS[text] = OperatorDef(op_id, text, min_args, max_args, return_type)

# Load definitions from generated file
for text, data in SEXP_DEFINITIONS.items():
    register_op(data["id"], text, data["min_args"], data["max_args"], data["return_type"])

# =============================================================================
# HELPER FUNCTIONS
# =============================================================================

OPF_RETURN_TYPES = {
    OPF_BOOL: SexpReturnType.BOOL,
    OPF_NUMBER: SexpReturnType.NUMBER,
    OPF_POSITIVE: SexpReturnType.POSITIVE,
    OPF_NULL: SexpReturnType.NULL,
    OPF_AI_GOAL: SexpReturnType.AI_GOAL,
    OPF_AMBIGUOUS: SexpReturnType.AMBIGUOUS,
    OPF_FLEXIBLE_ARGUMENT: SexpReturnType.FLEXIBLE_ARGUMENT,
}


def map_opf_to_opr(opf_type: int) -> SexpReturnType:
    """Map an argument slot to its expected type for a nested expression."""
    if opf_type in DATA_ONLY_OPFS:
        return SexpReturnType.NONE
    if opf_type in STRING_OR_INDEX_OPFS:
        return SexpReturnType.POSITIVE
    return OPF_RETURN_TYPES.get(opf_type, SexpReturnType.STRING)


def player_outcome_checks(nodes, player_ship):
    """Yield operators that test the player's departure or destruction."""
    if not player_ship:
        return
    player_name = player_ship.casefold()
    for node in nodes:
        if not node.is_list or node.text not in PLAYER_OUTCOME_OPERATORS:
            continue
        start = PLAYER_OUTCOME_OPERATORS[node.text]
        if any(not arg.is_list and arg.text.casefold() == player_name for arg in node.children[start:]):
            yield node.text


def _preceding_team_changes(node: SexpNode) -> Iterator[SexpNode]:
    """Only direct earlier actions on the path to this order can override authored IFFs."""
    parent = node.parent
    if parent is None:
        return
    yield from _preceding_team_changes(parent)
    if parent.text in {
        "when", "every-time", "when-argument", "every-time-argument", "do-for-valid-arguments",
        "perform-actions-bool-first", "perform-actions-bool-last",
    }:
        for sibling in parent.children:
            if sibling is node:
                break
            if sibling.is_list and sibling.text == "change-iff" and len(sibling.children) >= 2:
                yield sibling

# =============================================================================
# VALIDATOR (Mirrors sexp.cpp logic)
# =============================================================================

class SexpValidator:
    """
    Validator for Symbolic Expression (SEXP) trees.
    Performs recursive semantic analysis, type checking, and reference validation
    using rules transpiled from FreeSpace Open's C++ source code.
    """
    def __init__(self, context: MissionContext):
        """
        Initialize the validator with a mission context.
        :param context: MissionContext containing valid entity names for this validation run.
        """
        self.context = context
        self.current_subject: Optional[str] = None # Name of ship/wing being validated
        self.warnings: List[str] = []
        
        # Dispatch table for atom validation
        self._atom_validators = {
            OPF_BOOL: self._validate_bool,
            OPF_SHIP: self._validate_ship,
            OPF_SHIP_OR_NONE: self._validate_ship_or_none,
            OPF_SHIP_NOT_PLAYER: self._validate_ship_not_player,
            OPF_SHIP_WITH_BAY: self._validate_ship_with_bay,
            OPF_WING: self._validate_wing,
            OPF_SHIP_WING: self._validate_ship_wing,
            OPF_SHIP_WING_WHOLETEAM: self._validate_ship_wing_whole_team,
            OPF_SHIP_WING_POINT: self._validate_ship_wing_point,
            OPF_SHIP_WING_POINT_OR_NONE: self._validate_ship_wing_point_or_none,
            OPF_SHIP_WING_SHIPONTEAM_POINT: self._validate_ship_wing_ship_on_team_point,
            OPF_POINT: self._validate_point,
            OPF_SHIP_POINT: self._validate_ship_point,
            OPF_WHO_FROM: self._validate_who_from,
            OPF_PRIORITY: self._validate_priority,
            OPF_AI_CLASS: self._validate_ai_class,
            OPF_IFF: self._validate_iff,
            OPF_WEAPON_NAME: self._validate_weapon_name,
            OPF_SHIP_CLASS_NAME: self._validate_ship_class_name,
            OPF_SHIP_TYPE: self._validate_ship_type_name,
            OPF_SUBSYSTEM: self._validate_subsystem,
            OPF_SUBSYS_OR_GENERIC: self._validate_subsystem,
            OPF_DOCKER_POINT: self._validate_dockpoint,
            OPF_DOCKEE_POINT: self._validate_dockpoint,
            OPF_WAYPOINT_PATH: self._validate_waypoint_path,
            OPF_JUMP_NODE_NAME: self._validate_jump_node_name,
            OPF_EVENT_NAME: self._validate_event_name,
            OPF_GOAL_NAME: self._validate_goal_name,
            OPF_MESSAGE: self._validate_message,
            OPF_POSITIVE: self._validate_positive,
            OPF_NUMBER: self._validate_number,
            OPF_SHIP_FLAG: self._validate_ship_flag,
            OPF_WING_FLAG: self._validate_wing_flag,
            OPF_BACKGROUND_BITMAP: self._validate_background_bitmap,
            OPF_SUN_BITMAP: self._validate_sun_bitmap,
            OPF_NEBULA_PATTERN: self._validate_nebula_pattern,
            OPF_NEBULA_POOF: self._validate_nebula_poof,
            OPF_NEBULA_STORM_TYPE: self._validate_nebula_storm,
            OPF_SOUNDTRACK_NAME: self._validate_soundtrack_name,
            OPF_AI_ORDER: self._validate_ai_order,
        }

    def validate(
        self, node: SexpNode, expected_type: SexpReturnType = SexpReturnType.NULL,
        recursive: bool = True, context: str = "", *, post_mission: bool = False,
    ) -> List[str]:
        """
        Recursively validates the node.
        
        :param node: The current node to check.
        :param expected_type: The return type expected by the parent (OPR_*).
        :param recursive: Whether to validate children.
        :param context: Context string for error messages (e.g. "Argument 1 of 'when'")
        :return: A list of error messages found during validation.
        """
        self.warnings.clear()
        errors = self._validate_recursive(node, expected_type, recursive, context)
        if not post_mission:
            nodes = node.walk() if recursive else (node,)
            for operator in dict.fromkeys(player_outcome_checks(nodes, self.context.player_start_ship)):
                errors.append(self._format_error(
                    f"Invalid mission-end logic: operator '{operator}' checks the player "
                    f"start ship '{self.context.player_start_ship}'. FreeSpace ends the mission "
                    f"when the player ship departs or is destroyed. Use this check in a debriefing stage.",
                    context,
                ))
        return errors

    def _validate_recursive(self, node: SexpNode, expected_type: SexpReturnType, recursive: bool, context: str = "") -> List[str]:
        """
        Core recursive type-checking and semantic validation pass.

        This is the central implementation of the validator.  It is called by
        ``validate()`` and calls itself when descending into child nodes.

        **Phase 1 — Return-type resolution:**
        The actual return type of *node* is determined:
        - If *node* is a list (operator), its ``OperatorDef.return_type`` is used.
          Unknown operators produce an error and abort further descent.
          Only ``cond`` handles anonymous clause lists before ordinary descent.
        - If *node* is an atom, ``_get_atom_return_type()`` classifies it as
          ``NUMBER``, ``BOOL``, ``STRING``, or a named variable type.

        **Phase 2 — Type compatibility check:**
        ``_sexp_query_type_match()`` compares *expected_type* (the OPR requirement
        imposed by the parent argument slot) with the resolved actual type.
        A mismatch appends a ``Type Mismatch`` error.

        **Phase 3 — Operator argument validation** (list nodes with a known def):
        - Argument count is checked against ``OperatorDef.min_args`` /
          ``max_args``.
        - **AI-goal applicability**: check the recipient's ship class and goal parameters.
        - **AI targeting**: check assigned orders for self-targets and team conflicts.
        - **Recursive child descent** (when *recursive* is True):
          For each child argument, the expected OPF type is resolved using the
          generated ``_query_operator_argument_type()`` logic, converted to an OPR
          type via ``map_opf_to_opr()``, and passed into the recursive call.
          The argument-provider guard is applied before descending.
          Atom children additionally run ``_validate_atom_content()`` for
          domain-specific string validation (ship names, weapon names, etc.).
        - Goal assignment and removal use the target ship or wing as the
          subject for their AI goal argument.

        :param node: The ``SexpNode`` to validate (list operator or atom).
        :param expected_type: The ``SexpReturnType`` the caller expects this node
            to produce.
        :param recursive: If ``False``, only the root node is checked and children
            are skipped.  Normally ``True``.
        :param context: Human-readable context label for error messages (e.g.
            ``"Argument 2 of 'when'"``).
        :return: A list of error strings found during this call and all recursive
            descendant calls.
        """
        errors: List[str] = []
        
        # 1. Determine Actual Return Type
        op_def = None
        actual_type = SexpReturnType.AMBIGUOUS

        if node.is_list:
            if node.text in OPERATORS:
                op_def = OPERATORS[node.text]
                actual_type = op_def.return_type
            elif node.text == "<container>":
                errors.append(self._format_error(f"Unexpected nested list (container). Expected an operator.", context))
                actual_type = SexpReturnType.NONE  # Force type mismatch if expected type is strict
            else:
                errors.append(self._format_error(f"Unknown operator: '{node.text}'", context))
                # Treat as AMBIGUOUS if unknown, allowing it to pass type check
                # but we cannot validate its arguments
                return errors
        else:
            if node.text == "<argument>":
                if argument_provider_for(node) is None:
                    return [self._format_error(
                        "<argument> requires a surrounding when-argument or every-time-argument "
                        "condition or action.", context,
                    )]
                if expected_type not in {
                    SexpReturnType.NULL, SexpReturnType.AI_GOAL, SexpReturnType.FLEXIBLE_ARGUMENT,
                }:
                    return []
            actual_type = self._get_atom_return_type(node)

        # 2. Check Type Match (Actual vs Expected)
        if not self._sexp_query_type_match(expected_type, actual_type):
             errors.append(self._format_error(
                f"Type Mismatch: Expected {self._opr_name(expected_type)}, "
                f"Got {self._opr_name(actual_type)} ('{node.text}')",
                context
            ))

        # 3. If it's a list (Operator), validate arguments structure and types
        if node.is_list and op_def:
            num_args = len(node.children)
            
            if num_args < op_def.min_args:
                errors.append(self._format_error(f"Operator '{node.text}' needs at least {op_def.min_args} arguments, found {num_args}.", context))
            elif num_args > op_def.max_args:
                errors.append(self._format_error(f"Operator '{node.text}' accepts at most {op_def.max_args} arguments, found {num_args}.", context))
            elif node.text in _ARGUMENT_GROUPS:
                prefix, fields = _ARGUMENT_GROUPS[node.text]
                complete, remainder = divmod(num_args - prefix, len(fields))
                if remainder:
                    errors.append(self._format_error(
                        f"Operator '{node.text}' has an incomplete argument group {complete + 1}. "
                        f"Add the missing {', '.join(fields[remainder:])} or remove the partial group "
                        f"starting at argument {num_args - remainder + 1}.", context,
                    ))

            if node.text == "goals" and num_args > MAX_AI_GOALS:
                self.warnings.append(self._format_error(
                    f"Found {num_args} initial orders. FSO stores only {MAX_AI_GOALS} at once "
                    "and can replace earlier orders. Assign later orders in events.", context,
                ))

            if op_def.min_args <= num_args <= op_def.max_args:
                warning = self._numeric_warning(node)
                if warning:
                    self.warnings.append(self._format_error(warning, context))

            # Removal needs the subject for dockpoint lookup, but issues no order.
            if actual_type == SexpReturnType.AI_GOAL and not (node.parent and node.parent.text == "remove-goal"):
                if node.text in {"ai-waypoints", "ai-waypoints-once"}:
                    errors.extend(self._validate_waypoint_order(node, context))
                errors.extend(self._validate_ai_logic(node, context))

            if recursive:
                for i, child in enumerate(node.children):
                    if node.text == "cond":
                        # The generated signature applies inside each clause.
                        label = f"Clause {i+1} of 'cond'"
                        if child.text != "<container>" or len(child.children) < 2:
                            errors.append(self._format_error(
                                "Expected a list containing a Boolean expression and at least one action.", label))
                            continue
                        for j, expression in enumerate(child.children):
                            expected = SexpReturnType.BOOL if j == 0 else SexpReturnType.NULL
                            errors.extend(self._validate_recursive(expression, expected, True, label))
                        continue
                    # Determine what OPF type the operator expects for this argument
                    arg_opf_type = self._query_operator_argument_type(op_def, i)
                    
                    # Map OPF (Argument Type) -> OPR (Return Type) for the child
                    child_expected_opr = map_opf_to_opr(arg_opf_type)
                    if not child.is_list:
                        if arg_opf_type in DATA_ONLY_OPFS:
                            child_expected_opr = SexpReturnType.AMBIGUOUS
                        elif (arg_opf_type in STRING_OR_INDEX_OPFS
                              and self._get_atom_return_type(child) == SexpReturnType.STRING):
                            child_expected_opr = SexpReturnType.STRING
                        elif arg_opf_type == OPF_BOOL and not child.is_quoted and self._is_number(child.text):
                            child_expected_opr = SexpReturnType.NUMBER
                    
                    # Context for child
                    child_context = f"Argument {i+1} of '{node.text}'"

                    # Argument-provider guard: reject dynamic <argument>-expansion
                    # operators (any-of, for-players, random-of, etc.) when placed
                    # in a domain-literal slot (ship, message, weapon, waypoint …).
                    # These operators supply <argument> expansion values and are not
                    # valid as concrete domain tokens in ordinary expression contexts.
                    slot_errors = self._validate_nested_expression_allowed_for_opf(
                        child, arg_opf_type, child_context
                    )
                    old_subject = self.current_subject
                    if node.text in AI_GOAL_SUBJECT_OPERATORS and i == 1:
                        self.current_subject = self.context.known_name(node.children[0])
                    try:
                        errors.extend(slot_errors or self._validate_recursive(
                            child, child_expected_opr, recursive, child_context
                        ))
                    finally:
                        self.current_subject = old_subject

                    # If the child is an atom, we also perform specific content validation
                    # (e.g. is "Alpha 1" actually a valid Ship name in this context?)
                    if not child.is_list and child.text != "<argument>":
                        errors.extend(self._validate_atom_content(child, arg_opf_type, child_context))
        
        return errors

    def _format_error(self, msg: str, context: str = "") -> str:
        if context:
            return f"[{context}] {msg}"
        return msg

    @staticmethod
    def _numeric_warning(node: SexpNode) -> Optional[str]:
        """Flag literal arguments for which FSO substitutes a result or skips an action."""
        op, args = node.text, node.children
        if op in {"/", "mod"}:
            if node.parent and node.parent.text in {"is-nan", "nan-to-number"}:
                return None
            for index, divisor in enumerate(args[1:], 2):
                if integer_literal(divisor) == 0:
                    return f"'{op}' has a zero divisor at argument {index}. FSO returns NaN."
        elif op in {"rand", "rand-multiple"}:
            low, high = integer_literal(args[0]), integer_literal(args[1])
            if low is not None and high is not None and low > high:
                return f"'{op}' range {low} to {high} is reversed. FSO returns {low} every time."
        elif op == "subsys-set-random":
            low, high = integer_literal(args[1]), integer_literal(args[2])
            if low is not None and high is not None and max(0, low) > min(100, high):
                return f"'{op}' range {low} to {high} has no valid percentage. FSO skips the action."
        elif op in {"switch", "functional-switch"}:
            choice = integer_literal(args[0])
            if choice is not None and not 0 <= choice < len(args) - 1:
                effect = "takes no action" if op == "switch" else "returns zero"
                return f"'{op}' index {choice} is outside 0..{len(args) - 2}. FSO {effect}."
        elif op == "set-wing-formation" and integer_literal(args[1]) == 0:
            return "'set-wing-formation' uses a zero multiplier. FSO substitutes 100 percent."
        return None

    def _validate_waypoint_order(self, node: SexpNode, context: str) -> List[str]:
        if not node.children:
            return []
        path = self.context.known_name(node.children[0])
        if path is None:
            return []
        count = self.context.waypoints.get(path)
        if count == 0:
            return [self._format_error(
                f"'{node.text}' cannot follow empty path '{path}'. Add a waypoint.", context,
            )]
        if count and len(node.children) >= 4:
            index = integer_literal(node.children[3])
            if index is not None and not 1 <= index <= count:
                self.warnings.append(self._format_error(
                    f"'{node.text}' starts at {index} on '{path}', outside 1..{count}. "
                    "FSO will fall back to the start of the route in the selected direction.", context,
                ))
        return []

    def _validate_ai_choices(self, node: SexpNode, target: SexpNode, context: str) -> List[str]:
        """Check conflicts that hold for every possible value of a scoped argument."""
        assignment = node.parent
        if not assignment or assignment.text not in AI_GOAL_SUBJECT_OPERATORS:
            return []
        recipient = assignment.children[0]
        if recipient.is_list or target.is_list or "<argument>" not in (recipient.text, target.text):
            return []

        # A provider need not enumerate names to prove that these slots agree.
        # Single literal recipients are checked by the ordinary name comparison.
        if self.current_subject is None and recipient.text == target.text == "<argument>":
            provider = argument_provider_for(recipient)
            if provider is not None and provider is argument_provider_for(target):
                return [self._format_error(
                    f"Self-targeting error: '{node.text}' uses the same <argument> from {provider} "
                    "for recipient and target. Each selected unit would target itself. "
                    "Assign a different target.", context,
                )]

        if node.text != "ai-form-on-wing":
            return []
        source = recipient if recipient.text == "<argument>" else target
        choices = set(argument_values(source, is_declared_name=self.context.is_declared_name))
        if None in choices or len(choices) < 2:
            return []  # _validate_ai_logic already handles a unique literal.

        conflicts = []
        for choice in sorted(choices):
            subject = choice if recipient.text == "<argument>" else recipient.text
            leader = choice if target.text == "<argument>" else target.text
            if leader not in self.context.ships:
                return []
            if subject != leader and leader not in self.context.wing_members.get(subject, ()):
                return []
            conflicts.append(f"'{subject}' on '{leader}'")
        return [self._format_error(
            f"Every choice for 'ai-form-on-wing' orders a ship to form on itself "
            f"({', '.join(conflicts)}). Assign the order to the other members individually.", context,
        )]

    def _validate_ai_recipient(self, node: SexpNode, subject: str, context: str) -> List[str]:
        """Use the authored FSIF class for every order, regardless of change-ship-class."""
        ship_class = self._subject_class(subject)
        if not ship_class:
            return []
        op = node.text
        if op in FIGHTER_BOMBER_ONLY_OPERATORS and not is_fighter_bomber(ship_class):
            reason = (
                "FSO ignores this order. Use 'ai-stay-near-ship' instead."
                if op == "ai-form-on-wing" else
                "This order can cause erratic behavior in play. Assign it to a fighter or bomber."
            )
            return [self._format_error(
                f"Operator '{op}' is invalid for non-fighter/non-bomber ship '{subject}' "
                f"(class {ship_class}). {reason}", context,
            )]
        listed = _fred_goals(ship_class)
        if listed is not None and op not in listed:
            self.warnings.append(self._format_error(
                f"FRED does not list '{op}' for '{subject}' (class {ship_class}). "
                "Check that the recipient follows this order in play.", context,
            ))
        return []

    def _validate_ai_logic(self, node: SexpNode, context: str) -> List[str]:
        """Check the recipient and target of an assigned goal independently."""
        subject_name = self.current_subject
        errors = self._validate_ai_recipient(node, subject_name, context) if subject_name else []
        op = node.text
        if (subject_name and op in {"ai-dock", "ai-rearm-repair"}
                and len(self.context.wing_members.get(subject_name, ())) > 1):
            self.warnings.append(self._format_error(
                f"'{op}' for wing '{subject_name}' can assign multiple ships to the same dock. "
                "Assign the order to an individual ship.", context,
            ))

        if op not in _FIRST_TARGET_GOALS and op != "ai-undock":
            return errors
        index = 1 if op == "ai-undock" else 0
        if len(node.children) <= index:
            return errors
        target_node = node.children[index]
        errors.extend(self._validate_ai_choices(node, target_node, context))
        if not subject_name:
            return errors
        target = self.context.known_name(target_node)
        if target is None or (self._is_valid_special_token(target) and not self.context.is_declared_name(target)):
            return errors
        if subject_name == target:
            # ai_add_goal_sub_sexp resets a direct self-order, regardless of team.
            errors.append(self._format_error(
                f"Self-targeting error: '{op}' orders '{subject_name}' to target itself. "
                "Assign a different target.", context,
            ))
        elif op in _UNSAFE_MEMBER_TARGETS and target in self.context.wing_members.get(subject_name, ()):
            action = "form on" if op == "ai-form-on-wing" else "target"
            message = self._format_error(
                f"'{op}' for wing '{subject_name}' can order member '{target}' to {action} itself. "
                "Assign the order to the other members individually.", context,
            )
            # Live wing assignments skip an exact self-match. Stored orders
            # are copied verbatim at arrival. Always protect formation leaders.
            if op == "ai-form-on-wing" or (node.parent and node.parent.text == "goals"):
                errors.append(message)
            else:
                self.warnings.append(message)
        elif op in GUARD_OPERATORS or op in ATTACK_OPERATORS:
            errors.extend(self._validate_ai_teams(node, subject_name, target, context))
        return errors

    def _validate_ai_teams(self, node: SexpNode, subject: str, target: str, context: str) -> List[str]:
        changes = list(_preceding_team_changes(node))
        teams = self.context.teams_at_order(subject, changes)
        others = self.context.teams_at_order(target, changes)
        if node.text in GUARD_OPERATORS:
            for team, other in (("Friendly", "Hostile"), ("Hostile", "Friendly")):
                if team in teams and other in others:
                    return [self._format_error(
                        f"IFF Logic error: '{node.text}' orders {team} '{subject}' to guard {other} "
                        f"'{target}'. Choose a guard on the same team.", context,
                    )]
        elif teams & others:
            # The optional target-own-team flag precedes the afterburner flag.
            index = 3 if node.text == "ai-destroy-subsystem" else 2
            if len(node.children) > index and boolean_literal(node.children[index]) is True:
                return []
            shared = ", ".join(sorted(teams & others))
            return [self._format_error(
                f"IFF Logic error: '{node.text}' orders '{subject}' to attack '{target}' "
                f"on its own team ({shared}). Choose an opponent or set argument {index + 1} "
                "to (true) to allow attacking the same team.", context,
            )]
        return []

    def _opf_name(self, opf_type: int) -> str:
        """
        Return the symbolic name string for an OPF_* integer constant.

        Looks up the constant in the ``OPF_NAMES`` reverse-map that is built at
        module load time from all ``OPF_*`` names imported from
        ``opf_definitions.py``.  Used in error messages to identify domain-literal
        argument slots (e.g. ``"OPF_SHIP"``, ``"OPF_MESSAGE"``).  Falls back to a
        raw ``OPF(n)`` string for values not present in the map.

        :param opf_type: The integer OPF_* constant to look up.
        :return: The symbolic name string (e.g. ``"OPF_SHIP"``), or
            ``"OPF(<n>)"`` if the constant is not recognised.
        """
        return OPF_NAMES.get(opf_type, f"OPF({opf_type})")

    def _validate_nested_expression_allowed_for_opf(
        self,
        child: SexpNode,
        expected_opf: int,
        context: str,
    ) -> List[str]:
        """Report expression errors specific to the argument's domain."""
        if not child.is_list:
            return []
        opf_label = self._opf_name(expected_opf)
        if expected_opf in DOMAIN_LITERAL_OPFS and child.text in ARGUMENT_PROVIDER_OPERATORS:
            return [self._format_error(
                f"Invalid argument-provider operator '{child.text}' in domain-literal "
                f"argument slot ({opf_label}). Use a literal value or a scoped <argument>.",
                context,
            )]
        if expected_opf in DATA_ONLY_OPFS:
            return [self._format_error(
                f"Argument slot {opf_label} requires data. Found operator '{child.text}'.",
                context,
            )]
        return []

    def _query_operator_argument_type(self, op: OperatorDef, arg_index: int):
        """
        Return the FSO OPF_* argument type constant for the given argument position.

        Delegates to the auto-generated ``get_argument_type()`` function from
        ``sexp_argument_logic.py``, which was transpiled from the FSO C++ source
        ``query_operator_argument_type`` function.  The result is an integer
        ``OPF_*`` constant that describes the semantic domain expected at position
        *arg_index* (e.g. ``OPF_SHIP``, ``OPF_BOOL``, ``OPF_POSITIVE``).

        For variadic or out-of-range indices, the generated logic returns a
        suitable catch-all type (usually ``OPF_ANYTHING``).

        :param op: The ``OperatorDef`` for the parent operator being validated.
        :param arg_index: Zero-based index of the child argument being queried.
        :return: An integer OPF_* constant.
        """
        return get_argument_type(op.id, arg_index)

    def _sexp_query_type_match(self, expected_opr: SexpReturnType, actual_opr: SexpReturnType) -> bool:
        """
        Return ``True`` if *actual_opr* satisfies the *expected_opr* requirement.

        Mirrors the ``sexp_query_type_match`` function in FSO's ``sexp.cpp``.
        Compatibility rules:
        - ``FLEXIBLE_ARGUMENT`` requires an exact match in either direction.
        - ``AMBIGUOUS`` on either side accepts an ordinary value or expression.
        - ``NUMBER`` expected: accepts both ``NUMBER`` and ``POSITIVE`` (a
          non-negative number is a valid number).
        - ``POSITIVE`` expected: accepts both ``POSITIVE`` and ``NUMBER`` (FSO
          relaxes this check in practice — a numeric expression satisfies a
          positive-numeric slot).
        - All other types require an exact match (``BOOL``, ``NULL``, ``AI_GOAL``,
          ``STRING``, etc.).

        :param expected_opr: The return type required by the parent argument slot.
        :param actual_opr: The return type produced by the child node or atom.
        :return: ``True`` if the types are compatible, ``False`` otherwise.
        """
        if SexpReturnType.FLEXIBLE_ARGUMENT in (expected_opr, actual_opr):
            return expected_opr == actual_opr
        if expected_opr == SexpReturnType.AMBIGUOUS or actual_opr == SexpReturnType.AMBIGUOUS:
            return True
            
        if expected_opr == SexpReturnType.NUMBER:
            return actual_opr in [SexpReturnType.NUMBER, SexpReturnType.POSITIVE]
            
        if expected_opr == SexpReturnType.POSITIVE:
            # FSO allows Number where Positive is expected (relaxed)
            return actual_opr in [SexpReturnType.POSITIVE, SexpReturnType.NUMBER]
            
        # Strict matches for others (Bool, Null, Goal, String)
        return expected_opr == actual_opr

    def _get_atom_return_type(self, node: SexpNode) -> SexpReturnType:
        """
        Classify a bare (non-list) atom node into its ``SexpReturnType``.

        Classification precedence:
        1. Quoted atoms are strings. An unquoted integer is a number.
        2. If the text is the literal string ``"true"`` or ``"false"``, the atom
           is classified as ``BOOL``.
        3. If the text matches a key in ``self.context.variables``, the stored
           ``SexpReturnType`` value is returned (e.g. a numeric variable yields
           ``NUMBER``).
        4. Everything else (ship names, wing names, message names, operator
           literals, etc.) is treated as ``STRING`` — a generic string atom.

        :param node: The atom ``SexpNode`` to classify.
        :return: The inferred ``SexpReturnType`` for this atom.
        """
        if node.is_quoted:
            return SexpReturnType.STRING
        if self._is_number(node.text):
            return SexpReturnType.NUMBER
        if node.text in ["true", "false"]:
            return SexpReturnType.BOOL
        if node.text in self.context.variables:
            # Assuming variables are stored with SexpReturnType values
            # but providing a fallback to AMBIGUOUS or cast if they are raw ints
            val = self.context.variables[node.text]
            return SexpReturnType(val)
        
        # Everything else is treated as a String
        return SexpReturnType.STRING

    def _validate_atom_content(self, node: SexpNode, expected_opf, context: str = "") -> List[str]:
        """
        Dispatch domain-specific semantic validation for a literal atom node.

        When the parent operator expects a concrete domain token — a ship name,
        weapon name, message name, waypoint path, subsystem name, etc. — this
        method looks up the corresponding per-OPF validator in
        ``self._atom_validators`` and delegates to it.

        Only *literal atom* nodes (``node.is_list == False``) are passed here;
        the caller (``_validate_recursive``) already filters for that.  Nested
        list expressions in string-like argument slots receive only the coarser
        return-type check via ``_sexp_query_type_match()``, not the domain-
        specific content check.

        If no validator is registered for *expected_opf* (e.g. for
        ``OPF_ANYTHING`` or other unconstrained types), no errors are produced.

        :param node: The literal atom node whose text content is being validated.
        :param expected_opf: The OPF_* integer constant describing what kind of
            value is expected in this argument slot.
        :param context: Human-readable context label for error messages.
        :return: A list of error strings, empty if content is valid or no
            domain-specific validator is registered for *expected_opf*.
        """
        if node.text.casefold() == "#command" and (
            expected_opf in SHIP_TYPE_OPFS or expected_opf in {
                OPF_POINT, OPF_SHIP_POINT, OPF_WAYPOINT_PATH, OPF_ARRIVAL_ANCHOR_ALL, OPF_ORDER_RECIPIENT,
            }
        ):
            return [self._format_error("'#Command' is a message sender.", context)]
        validator = self._atom_validators.get(expected_opf)
        if validator:
            return validator(node.text, context, node)
        return []

    # --- Helpers ---

    def _is_number(self, s):
        """Check the syntax of an FSO integer atom."""
        return re.fullmatch(r"[+-]?[0-9]+", s) is not None

    def _opr_name(self, t: Union[SexpReturnType, int]) -> str:
        """
        Return a human-readable label for a ``SexpReturnType`` (OPR_*) value.

        Used in error messages to describe expected or actual return types (e.g.
        ``"Boolean"``, ``"Action/Void"``, ``"AI Goal"``).  Falls back to a raw
        ``Type(n)`` string for unrecognised enum values so that errors are always
        printable even for future FSO extensions.

        :param t: A ``SexpReturnType`` enum member or raw integer OPR_* value.
        :return: A short human-readable type name string.
        """
        try:
            enum_val = SexpReturnType(t)
        except ValueError:
            return f"Type({t})"

        names = {
            SexpReturnType.BOOL: "Boolean",
            SexpReturnType.NUMBER: "Number",
            SexpReturnType.POSITIVE: "Non-negative Number",
            SexpReturnType.STRING: "String",
            SexpReturnType.NULL: "Action/Void",
            SexpReturnType.AMBIGUOUS: "Any",
            SexpReturnType.AI_GOAL: "AI Goal",
            SexpReturnType.NONE: "None",
            SexpReturnType.FLEXIBLE_ARGUMENT: "Flexible Argument"
        }
        return names.get(enum_val, f"Type({enum_val.value})")

    def _is_valid_special_token(self, text: str) -> bool:
        """Checks if text is a valid special token (starts with # or <)."""
        if text == "<none>" or text == "<default>": return True
        return text in fs_data.ALLOWED_ANCHORS_TOKENS

    # --- Atom Validators ---

    def _validate_bool(self, text: str, context: str, node: SexpNode) -> List[str]:
        if text in ["true", "false"]: return []
        if self._is_number(text): return []
        if not node.is_list:
            return [self._format_error(f"Invalid boolean value: '{text}'. Expected 'true', 'false', or a number.", context)]
        return []

    def _validate_ship(self, text: str, context: str, node: SexpNode, *, allow_wildcard=True) -> List[str]:
        if allow_wildcard and self._is_valid_special_token(text): return []
        if text in self.context.ships: return []
        if text in self.context.wings:
            return [self._format_error(f"Argument '{text}' is a Wing, but Operator expects a Ship.", context)]
        return [self._format_error(f"Invalid Ship name: '{text}'", context)]

    def _validate_ship_or_none(self, text: str, context: str, node: SexpNode) -> List[str]:
        if text.casefold() == "<none>":
            return []
        return self._validate_ship(text, context, node, allow_wildcard=False)

    def _validate_ship_not_player(self, text: str, context: str, node: SexpNode) -> List[str]:
        if self.context.player_start_ship and text.casefold() == self.context.player_start_ship.casefold():
            return [self._format_error(f"Expected a non-player ship. '{text}' is the player ship.", context)]
        return self._validate_ship(text, context, node, allow_wildcard=False)

    def _validate_ship_with_bay(self, text: str, context: str, node: SexpNode) -> List[str]:
        if text.casefold() == "<no anchor>":
            return []
        errors = self._validate_ship(text, context, node, allow_wildcard=False)
        if errors:
            return errors
        ship_class = self.context.ship_to_class.get(text)
        if ship_class and ship_class not in fs_data.SHIP_CLASSES_WITH_FIGHTERBAY:
            return [self._format_error(f"Ship '{text}' (class '{ship_class}') has no fighter bay.", context)]
        return []

    def _validate_wing(self, text: str, context: str, node: SexpNode) -> List[str]:
        if self._is_valid_special_token(text): return []
        if text in self.context.wings: return []
        if text in self.context.ships:
            return [self._format_error(f"Argument '{text}' is a Ship, but Operator expects a Wing.", context)]
        return [self._format_error(f"Invalid Wing name: '{text}'", context)]

    def _validate_ship_wing(self, text: str, context: str, node: SexpNode) -> List[str]:
        if self._is_valid_special_token(text): return []
        if text in self.context.ships: return []
        if text in self.context.wings: return []
        return [self._format_error(f"Invalid Ship/Wing name: '{text}'", context)]

    def _validate_ship_wing_whole_team(self, text: str, context: str, node: SexpNode) -> List[str]:
        if text in self.context.ships or text in self.context.wings or text.casefold() in TEAM_NAMES:
            return []
        return [self._format_error(f"Invalid Ship/Wing/Team name: '{text}'", context)]

    def _validate_specific_point(self, text: str, context: str) -> List[str]:
        """
        Validate a ``PathName:N`` waypoint-point reference string.

        FSO SEXP operators that accept a specific waypoint point use the syntax
        ``"PathName:N"`` where *PathName* is a key in ``MissionContext.waypoints``
        and *N* is a 1-based integer index into that path.

        Checks performed:
        1. The text must contain exactly one ``":"`` separator, splitting it into
           exactly two parts.
        2. The path name before the colon must exist in
           ``self.context.waypoints``.
        3. The index after the colon must parse as an integer.
        4. The index must be in the range ``[1, len(path)]`` (1-based, inclusive).

        :param text: The raw atom text to validate (e.g. ``"MyPath:2"``).
        :param context: Human-readable context label for error messages.
        :return: A list containing a single error string if validation fails,
            or an empty list on success.
        """
        parts = text.split(':')
        if len(parts) != 2:
            return [self._format_error(f"Invalid waypoint syntax: '{text}'. Expected format 'PathName:Index'.", context)]
        
        base_name, index_str = parts
        if base_name not in self.context.waypoints:
            return [self._format_error(f"Invalid waypoint path: '{base_name}' in '{text}'.", context)]
            
        try:
            index = int(index_str)
        except ValueError:
            return [self._format_error(f"Invalid waypoint point index '{index_str}' in '{text}'. Must be an integer.", context)]
            
        # Point indices are 1-based in FSO SEXPs
        count = self.context.waypoints[base_name]
        if index < 1 or index > count:
            return [self._format_error(f"Waypoint point index {index} out of bounds for path '{base_name}' (has {count} points).", context)]
            
        return []

    def _validate_ship_wing_point(self, text: str, context: str, node: SexpNode) -> List[str]:
        if text in self.context.ships or text in self.context.wings or _POINT_VECTOR.fullmatch(text):
            return []
        
        # Check waypoint path reference (PathName:Index)
        if ":" in text:
            return self._validate_specific_point(text, context)
            
        return [self._format_error(f"Invalid Ship/Wing/Point name: '{text}'", context)]

    def _validate_ship_wing_point_or_none(self, text: str, context: str, node: SexpNode) -> List[str]:
        if text.casefold() == "<none>":
            return []
        return self._validate_ship_wing_point(text, context, node)

    def _validate_ship_wing_ship_on_team_point(self, text: str, context: str, node: SexpNode) -> List[str]:
        token = text.casefold()
        if token.startswith("<any ") and token.endswith(">") and token[5:-1] in TEAM_NAMES:
            return []
        return self._validate_ship_wing_point(text, context, node)

    def _validate_point(self, text: str, context: str, node: SexpNode) -> List[str]:
        if self._is_valid_special_token(text): return []
        
        # Whole waypoint path
        if text in self.context.waypoints: return []
        
        # Specific waypoint point Path:N
        if ":" in text:
            return self._validate_specific_point(text, context)

        return [self._format_error(f"Invalid Point/Waypoint name: '{text}'", context)]

    def _validate_ship_point(self, text: str, context: str, node: SexpNode) -> List[str]:
        if self._is_valid_special_token(text): return []
        if text in self.context.ships: return []
        
        # Point (Waypoint/Specific Point)
        if text in self.context.waypoints: return []
        if ":" in text:
            return self._validate_specific_point(text, context)
            
        return [self._format_error(f"Invalid Ship/Point name: '{text}'", context)]

    def _validate_who_from(self, text: str, context: str, node: SexpNode) -> List[str]:
        if text.casefold() == "#command":
            return []

        # 1. Check if it's a known Ship
        if text in self.context.ships: return []
        
        # 2. Check if it's a known Wing
        if text in self.context.wings: return []
        
        # 3. If it starts with special chars, it MUST be a valid special token
        if text.startswith("#") or text.startswith("<"):
            if self._is_valid_special_token(text): return []
            return [self._format_error(f"Invalid Special Message Sender: '{text}' (Unknown token)", context)]
            
        # 4. Otherwise invalid
        return [self._format_error(f"Invalid Message Sender (WHO_FROM): '{text}'", context)]

    def _validate_priority(self, text: str, context: str, node: SexpNode) -> List[str]:
        if text not in fs_data.ALLOWED_PRIORITIES:
            return [self._format_error(f"Invalid Priority: '{text}'. Expected one of {fs_data.ALLOWED_PRIORITIES}.", context)]
        return []

    def _validate_ai_class(self, text: str, context: str, node: SexpNode) -> List[str]:
        if text not in fs_data.ALLOWED_AI_CLASSES:
            return [self._format_error(f"Invalid AI Class: '{text}'", context)]
        return []

    def _validate_iff(self, text: str, context: str, node: SexpNode) -> List[str]:
        if text not in fs_data.ALLOWED_TEAMS:
            return [self._format_error(f"Invalid Team (IFF): '{text}'. Expected one of {fs_data.ALLOWED_TEAMS}.", context)]
        return []

    def _validate_weapon_name(self, text: str, context: str, node: SexpNode) -> List[str]:
        if text not in fs_data.ALLOWED_WEAPONS:
            return [self._format_error(f"Invalid Weapon: '{text}'", context)]
        return []

    def _validate_ship_class_name(self, text: str, context: str, node: SexpNode) -> List[str]:
        if text not in fs_data.ALLOWED_SHIP_CLASSES:
            return [self._format_error(f"Invalid Ship Class: '{text}'. {class_hint(text)}", context)]
        return []

    def _validate_ship_type_name(self, text: str, context: str, node: SexpNode) -> List[str]:
        if text.casefold() not in SHIP_TYPE_NAMES:
            return [self._format_error(f"Invalid Ship Type: '{text}'", context)]
        return []

    def _get_associated_ship_node(self, node: SexpNode) -> Optional[SexpNode]:
        """
        Heuristically find the sibling argument node that names the ship or wing
        associated with a subsystem or dockpoint atom.

        Used by ``_validate_subsystem()`` and ``_validate_dockpoint()`` to provide
        class-specific validation: once we know which ship is referenced, we can
        check the subsystem or dockpoint against that ship's canonical list rather
        than only against the global union of all known names.

        Heuristic search order:
        1. **Immediate predecessor** (index − 1): check if the argument immediately
           before the current node has a ship-type OPF (``OPF_SHIP``, ``OPF_WING``,
           ``OPF_SHIP_WING``, etc.).  This covers the common pattern
           ``( op ShipName SubsystemName ... )`` where the ship precedes the
           subsystem in the argument list.
        2. **First argument** (index 0): if the predecessor check fails, check
           whether the first argument of the parent operator has a ship-type OPF.
           This is a fallback for operators where the ship is listed before
           non-ship arguments that appear between the ship and the subsystem slot.

        Returns ``None`` if:
        - The node has no parent, or the parent is not a list node.
        - The parent operator is not in the ``OPERATORS`` registry.
        - Neither the predecessor nor the first argument has a ship-type OPF.

        :param node: The subsystem or dockpoint atom node being validated.
        :return: The sibling ``SexpNode`` that names the associated ship/wing, or
            ``None`` if the association cannot be determined.
        """
        if not node.parent or not node.parent.is_list:
            return None
        
        # Determine current node's index
        try:
            current_index = node.parent.children.index(node)
        except ValueError:
            return None
            
        op_name = node.parent.text
        if op_name not in OPERATORS:
            return None
            
        op_def = OPERATORS[op_name]
        
        # 1. Check predecessor
        if current_index > 0:
            pred_type = self._query_operator_argument_type(op_def, current_index - 1)
            if pred_type in SHIP_TYPE_OPFS:
                return node.parent.children[current_index - 1]
                
        # 2. Check first argument
        if current_index != 0:
            first_type = self._query_operator_argument_type(op_def, 0)
            if first_type in SHIP_TYPE_OPFS:
                return node.parent.children[0]
                
        return None

    def _subject_class(self, name: Optional[str]) -> Optional[str]:
        if name is None:
            return None
        return self.context.ship_to_class.get(name) or self.context.wing_to_template_class.get(name)

    def _validate_subsystem(self, text: str, context: str, node: SexpNode) -> List[str]:
        if text.casefold() in {"pilot", "hull", "shields"}:
            return []
        if text not in ALL_KNOWN_SUBSYSTEMS:
            return [self._format_error(f"Invalid Subsystem: '{text}'. (Not found in any known ship class)", context)]

        ship_node = self._get_associated_ship_node(node)
        ship_name = ship_node.text if ship_node and not ship_node.is_list else None
        ship_class = self._subject_class(ship_name)
        allowed = fs_data.ALLOWED_SUBSYSTEMS.get(ship_class)
        if (allowed is not None or ship_class in fs_data.ALLOWED_SHIP_CLASSES) and text not in (allowed or ()):
            return [self._format_error(
                f"Ship '{ship_name}' (class {ship_class}) does not have a subsystem named '{text}'.", context,
            )]
        return []

    def _validate_dockpoint(self, text: str, context: str, node: SexpNode) -> List[str]:
        if text not in ALL_KNOWN_DOCKPOINTS:
            return [self._format_error(f"Invalid Dockpoint: '{text}'. (Not found in any known ship class)", context)]

        parent = node.parent
        if parent and parent.text == "ai-dock":
            dockee = parent.children[0]
            if len(parent.children) > 1 and parent.children[1] is node:
                ship_name = self.current_subject
            else:
                ship_name = dockee.text if not dockee.is_list else None
        else:
            ship_node = self._get_associated_ship_node(node)
            ship_name = ship_node.text if ship_node and not ship_node.is_list else None

        ship_class = self._subject_class(ship_name)
        allowed = fs_data.ALLOWED_DOCKPOINTS.get(ship_class)
        if (allowed is not None or ship_class in fs_data.ALLOWED_SHIP_CLASSES) and text not in (allowed or ()):
            return [self._format_error(
                f"Ship '{ship_name}' (class {ship_class}) does not have a dockpoint named '{text}'.", context,
            )]
        return []

    def _validate_waypoint_path(self, text: str, context: str, node: SexpNode) -> List[str]:
        if text in self.context.waypoints: return []
        return [self._format_error(f"Invalid Waypoint Path: '{text}'", context)]

    def _validate_jump_node_name(self, text: str, context: str, node: SexpNode) -> List[str]:
        if text in self.context.jump_nodes: return []
        return [self._format_error(f"Invalid Jump Node: '{text}'", context)]

    def _validate_event_name(self, text: str, context: str, node: SexpNode) -> List[str]:
        if text in self.context.events: return []
        return [self._format_error(f"Invalid Event name: '{text}'", context)]

    def _validate_goal_name(self, text: str, context: str, node: SexpNode) -> List[str]:
        if text in self.context.goals: return []
        return [self._format_error(f"Invalid Goal name: '{text}'", context)]

    def _validate_message(self, text: str, context: str, node: SexpNode) -> List[str]:
        if text in self.context.messages: return []
        return [self._format_error(f"Invalid Message name: '{text}'", context)]

    def _validate_positive(self, text: str, context: str, node: SexpNode) -> List[str]:
        # FSO OPF_POSITIVE means "positive or zero" (i.e. non-negative), not strictly > 0.
        # This is documented in sexp.h: OPF_POSITIVE = "positive number or zero".
        # The engine classifies any numeric atom without a leading '-' as OPR_POSITIVE,
        # so literal 0 is valid wherever OPF_POSITIVE is expected.
        if self._is_number(text):
            if float(text) < 0:
                return [self._format_error(f"Value '{text}' must be non-negative (positive or zero).", context)]
            return []
        elif text in self.context.variables:
            return []
        else:
            return [self._format_error(f"Value '{text}' is not a valid number.", context)]

    def _validate_number(self, text: str, context: str, node: SexpNode) -> List[str]:
        if not self._is_number(text):
            if text not in self.context.variables:
                return [self._format_error(f"Value '{text}' is not a valid number.", context)]
        return []

    def _validate_ship_flag(self, text: str, context: str, node: SexpNode) -> List[str]:
        if text.lower() not in fs_flags_constants.SEXP_SHIP_FLAGS:
            return [self._format_error(f"Invalid Ship Flag: '{text}'", context)]
        return []

    def _validate_wing_flag(self, text: str, context: str, node: SexpNode) -> List[str]:
        if text.lower() not in fs_flags_constants.SEXP_WING_FLAGS:
            return [self._format_error(f"Invalid Wing Flag: '{text}'", context)]
        return []

    def _validate_background_bitmap(self, text: str, context: str, node: SexpNode) -> List[str]:
        if text not in fs_data.ALLOWED_BACKGROUNDS:
            return [self._format_error(f"Invalid background bitmap token: '{text}'", context)]
        return []

    def _validate_sun_bitmap(self, text: str, context: str, node: SexpNode) -> List[str]:
        if text not in fs_data.ALLOWED_SUNS:
            return [self._format_error(f"Invalid sun bitmap token: '{text}'", context)]
        return []

    def _validate_nebula_pattern(self, text: str, context: str, node: SexpNode) -> List[str]:
        if text not in fs_data.ALLOWED_NEBULA_PATTERNS:
            return [self._format_error(f"Invalid nebula background pattern token: '{text}'", context)]
        return []

    def _validate_nebula_poof(self, text: str, context: str, node: SexpNode) -> List[str]:
        # FSO refers to these as "nebula poofs"; in FSIF they are authored as
        # environment.nebula.cloud_sprites. The SEXP OPF type is OPF_NEBULA_POOF.
        if text not in fs_data.ALLOWED_NEBULA_POOFS:
            return [self._format_error(
                f"Invalid cloud sprite token (FSO nebula poof): '{text}'. "
                f"Use a canonical name from environment.nebula.cloud_sprites.",
                context,
            )]
        return []

    def _validate_nebula_storm(self, text: str, context: str, node: SexpNode) -> List[str]:
        if text not in fs_data.ALLOWED_NEBULA_STORMS:
            return [self._format_error(
                f"Invalid nebula lightning storm token: '{text}'. "
                f"Allowed values: {sorted(fs_data.ALLOWED_NEBULA_STORMS)}.",
                context,
            )]
        return []

    def _validate_soundtrack_name(self, text: str, context: str, node: SexpNode) -> List[str]:
        valid_music = fs_data.ALLOWED_MUSIC_MISSION | fs_data.ALLOWED_MUSIC_BRIEFING
        if text not in valid_music:
            return [self._format_error(f"Invalid Soundtrack Name: '{text}'", context)]
        return []

    def _validate_ai_order(self, text: str, context: str, node: SexpNode) -> List[str]:
        valid_orders = {
            "Attack Target", "Disable Target", "Disarm Target", "Destroy Subsystem",
            "Protect Target", "Ignore Target", "Form on my wing", "Cover me",
            "Engage Enemy", "Capture Target", "Rearm me", "Abort rearm", "Depart",
            "Stay Near Target", "Keep Safe Distance", "Evade Target"
        }
        if text not in valid_orders:
            return [self._format_error(f"Invalid Player AI Order: '{text}'. Expected one of {sorted(valid_orders)}.", context)]
        return []

# =============================================================================
# INTEGRATION ENTRY POINT
# =============================================================================

import logging
logger = logging.getLogger(__name__)

@dataclass(frozen=True)
class MissionSexpField:
    label: str
    formula: str
    expected_type: SexpReturnType
    kind: str
    index: int
    path: str
    order_subject: Optional[str] = None
    post_mission: bool = False

    def parse(self, cache: SexpCache):
        return cache.parse(self.formula, multiple=self.order_subject is not None)


def iter_mission_sexps(mission):
    """Yield each formula and the context in which the engine evaluates it."""
    for i, event in enumerate(mission.events):
        yield MissionSexpField(f"Event '{event.name or '<unnamed>'}' formula", event.formula,
                               SexpReturnType.NULL, "event", i, f"mission_flow.events[{i}].formula")
    for i, goal in enumerate(mission.goals):
        yield MissionSexpField(f"Goal '{goal.name}' formula", goal.formula,
                               SexpReturnType.BOOL, "goal", i, f"mission_flow.goals[{i}].formula")
    # Expanded members have no YAML ship index, but programmatic missions
    # can still assign them orders. Attribute those to their owning wing.
    members = {id(ship): i for i, wing in enumerate(mission.wings) for ship in wing.ships}
    for kind, entities in (("ship", mission.ships), ("wing", mission.wings)):
        authored_index = 0
        for i, entity in enumerate(entities):
            owner = members.get(id(entity))
            if owner is None:
                base = f"entities.{kind}s[{authored_index}]"
                authored_index += 1
            else:
                base = f"entities.wings[{owner}]"
            label = f"{kind.title()} '{entity.name}'"
            for cue_name in ("arrival_cue", "departure_cue"):
                cue = getattr(entity, cue_name)
                if cue is not None:
                    yield MissionSexpField(f"{label} {cue_name}", cue, SexpReturnType.BOOL,
                                           kind, i, f"{base}.{cue_name}")
            if entity.initial_orders is not None:
                yield MissionSexpField(
                    f"{label} initial_orders", entity.initial_orders, SexpReturnType.NULL,
                    kind, i, f"{base}.initial_orders", order_subject=entity.name,
                )
    for i, stage in enumerate(mission.debriefing.stages):
        yield MissionSexpField(
            f"Debriefing stage {i+1} display_condition", stage.display_condition, SexpReturnType.BOOL,
            "stage", i, f"mission_flow.debriefing.stages[{i}].display_condition", post_mission=True,
        )


def validate_mission(mission, *, sexp_cache: Optional[SexpCache] = None,
                     warnings: Optional[List[str]] = None, diagnostics=None) -> bool:
    """
    Main entry point for FSIF converter integration.
    :param mission: The hydrated Mission object (data_models.Mission)
    :param warnings: Optional list to receive non-blocking diagnostics with field labels.
    :return: True if passed, False if errors found
    """
    logger.info("[INFO] [Advanced SEXP Validator] Starting strict validation...")

    cache = sexp_cache if sexp_cache is not None else SexpCache()
    ctx = MissionContext.from_mission(mission)
    validator = SexpValidator(ctx)
    
    total_errors = 0
    
    for field in iter_mission_sexps(mission):
        validator.current_subject = field.order_subject
        parsed = field.parse(cache)
        if parsed.error:
            if diagnostics is not None:
                diagnostics.log_error(f"{field.label}: {parsed.error}", code="SEXP_PARSE", field=field.path)
            else:
                logger.error(f"[ERROR] {field.label}: {parsed.error}")
            total_errors += 1
            continue

        try:
            for root in parsed.roots:
                errors = validator.validate(
                    root, expected_type=field.expected_type, post_mission=field.post_mission,
                )
                for warning in validator.warnings:
                    message = f"{field.label}: {warning}"
                    if diagnostics is not None:
                        diagnostics.log_warning(message, code="SEXP_WARNING", field=field.path)
                    else:
                        logger.warning(f"[WARNING] {message}")
                        if warnings is not None:
                            warnings.append(message)
                if errors:
                    for e in errors:
                        if diagnostics is not None:
                            diagnostics.log_error(f"{field.label}: {e}", code="SEXP_ARGUMENT", field=field.path)
                        else:
                            logger.error("[ERROR] [FAIL] %s: %s", field.label, e)
                    total_errors += len(errors)
        except Exception as e:
            message = f"{field.label}: Validation exception: {e}"
            if diagnostics is not None:
                diagnostics.log_error(message, code="SEXP_INTERNAL_ERROR", field=field.path)
            else:
                logger.exception("[ERROR] [CRASH] %s", message)
            total_errors += 1

    if total_errors > 0:
        logger.error(f"[FAILED] [Advanced SEXP Validator] Validation FAILED with {total_errors} errors.")
        return False
    else:
        logger.info("[SUCCESS] [Advanced SEXP Validator] Validation PASSED.")
        return True
