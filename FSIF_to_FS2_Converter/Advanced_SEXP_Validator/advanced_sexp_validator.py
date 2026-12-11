import re
from enum import IntEnum
from typing import List, Set, Dict, Any, Optional, Union

from common import fs_data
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

# AI Operators restricted to Fighters and Bombers
FIGHTER_BOMBER_ONLY_OPERATORS = {
    "ai-guard",
    "ai-guard-wing",
    "ai-destroy-subsystem",
    "ai-destroy-subsys",
    "ai-disable-ship",
    "ai-disarm-ship",
    "ai-disable-ship-tactical",
    "ai-disarm-ship-tactical",
    "ai-evade-ship",
    "ai-ignore",
    "ai-ignore-new",
    "ai-fly-to-ship",
    "ai-chase-any",
    "ai-chase-ship-class",
    "ai-chase-ship-type",
    "ai-chase-wing",
    "ai-form-on-wing"
}

# Logical AI categories for IFF checks
GUARD_OPERATORS = {
    "ai-guard",
    "ai-guard-wing"
}

ATTACK_OPERATORS = {
    "ai-chase",
    "ai-chase-wing",
    "ai-disable-ship",
    "ai-disarm-ship",
    "ai-destroy-subsystem",
    "ai-destroy-subsys",
    "ai-disable-ship-tactical",
    "ai-disarm-ship-tactical"
}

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

# Parent operators that legitimately receive argument-provider children.  The guard
# must not fire when an argument-provider is placed in one of these parents' slots.
ARGUMENT_PROVIDER_PARENT_OPERATORS = frozenset({
    "when-argument",
    "every-time-argument",
})

DATA_ONLY_OPFS = frozenset({OPF_ANYTHING, OPF_CONTAINER_VALUE, OPF_DATA_OR_STR_CONTAINER})
STRING_OR_INDEX_OPFS = frozenset({OPF_GAME_SND, OPF_FIREBALL, OPF_WEAPON_BANK_NUMBER})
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

class SexpNode:
    """
    Represents a node in the Symbolic Expression (SEXP) tree.
    Mirrors the 'sexp_node' structure from FreeSpace Open's C++ engine.
    """
    def __init__(self, text: str = "", is_list: bool = False, is_quoted: bool = False):
        """
        Initialize a SEXP node.
        :param text: The raw string content of the node (e.g., operator name or atom value).
        :param is_list: True if this node is a container for a list of children (an operator call).
        :param is_quoted: True if the atom came from a double-quoted string.
        """
        self.text = text          # The raw string (e.g., "when", "Alpha 1", "100")
        self.is_list = is_list    # True if this node wraps a list of children
        self.is_quoted = is_quoted
        self.children: List['SexpNode'] = [] # List of child nodes
        self.parent: Optional['SexpNode'] = None # Reference to parent for traversal

    def add_child(self, node: 'SexpNode'):
        """
        Adds a child node to this container node.
        :param node: The child SexpNode to add.
        """
        node.parent = self
        self.children.append(node)

    def walk(self):
        yield self
        for child in self.children:
            yield from child.walk()

    def __repr__(self) -> str:
        if self.is_list:
            children_str = " ".join([str(c) for c in self.children])
            return f"({self.text} {children_str})" if children_str else f"({self.text})"
        return f'"{self.text}"' if self.is_quoted else self.text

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


def argument_provider_for(node: SexpNode) -> Optional[SexpNode]:
    """Find the provider visible in an argument conditional's condition or actions."""
    while node.parent is not None:
        parent = node.parent
        if parent.text in ARGUMENT_PROVIDER_PARENT_OPERATORS and parent.children[0] is not node:
            return parent.children[0]
        node = parent
    return None

# =============================================================================
# PARSER (Mirrors missionparse.cpp / get_sexp_main)
# =============================================================================

class SexpParser:
    """
    Parser for Symbolic Expression (SEXP) strings.
    Implements a recursive descent parser to convert LISP-like strings into SexpNode trees.
    """
    def __init__(self):
        """Initialize the parser state."""
        self.tokens: List[str] = []
        self.cursor = 0

    def parse(self, text: str) -> List[SexpNode]:
        """
        Main entry point for parsing one or more top-level SEXP expressions from a string.

        Parser state (token list and cursor) is reset on each call, so the same
        ``SexpParser`` instance can be reused across multiple FSIF fields.  The
        returned list may contain more than one root node: some FSIF fields such
        as ``initial_orders`` allow multiple consecutive operator expressions
        (e.g. several ``ai-*`` goals separated by newlines), each of which
        becomes its own root node.

        :param text: The raw SEXP string (e.g., ``'(when (true) (do-nothing))'``).
        :return: A list of root ``SexpNode`` objects representing the parsed
            expression tree(s).  Returns an empty list when *text* contains only
            whitespace or comments.
        :raises SyntaxError: If a parenthesis or quoted string is unterminated,
            or if the input contains an unexpected closing parenthesis.
        """
        self.tokens = self._tokenize(text)
        self.cursor = 0
        roots = []
        while self.cursor < len(self.tokens):
            node = self._parse_node()
            if node:
                roots.append(node)
        return roots

    def parse_field(self, text: str, multiple: bool = False) -> List[SexpNode]:
        """Read complete operator expressions. Only initial orders allow several roots."""
        roots = self.parse(text)
        if not roots or (not multiple and len(roots) != 1):
            requirement = "one or more expressions" if multiple else "exactly one expression"
            raise SyntaxError(f"Expected {requirement}, found {len(roots)}")
        if any(not node.is_list or not node.text or node.text == "<container>" for node in roots):
            raise SyntaxError("Expected a parenthesized operator expression")
        return roots

    def _tokenize(self, text):
        # Keep quotes until the tree is built, so even a quoted "(" is a literal.
        tokens = []
        i = 0
        while i < len(text):
            char = text[i]
            if char.isspace():
                i += 1
            elif char == ";":
                newline = text.find("\n", i)
                i = len(text) if newline == -1 else newline + 1
            elif char in "()":
                tokens.append(char)
                i += 1
            elif char == '"':
                end = text.find('"', i + 1)
                if end == -1:
                    raise SyntaxError("Unterminated quoted string")
                tokens.append(text[i:end + 1])
                i = end + 1
            else:
                start = i
                while i < len(text) and not text[i].isspace() and text[i] not in '();"':
                    i += 1
                tokens.append(text[start:i])
        return tokens

    def _parse_node(self):
        token = self.tokens[self.cursor]
        self.cursor += 1
        if token == ")":
            raise SyntaxError("Unexpected closing parenthesis")
        if token != "(":
            quoted = token.startswith('"')
            return SexpNode(text=token[1:-1] if quoted else token, is_quoted=quoted)

        if self.cursor == len(self.tokens):
            raise SyntaxError("Missing closing parenthesis")
        operator = self.tokens[self.cursor]
        if operator == ")":
            self.cursor += 1
            return SexpNode(is_list=True)
        if operator == "(":
            node = SexpNode(text="<container>", is_list=True)
        else:
            self.cursor += 1
            node = SexpNode(text=operator, is_list=True)
        while self.cursor < len(self.tokens):
            if self.tokens[self.cursor] == ")":
                self.cursor += 1
                return node
            node.add_child(self._parse_node())
        raise SyntaxError("Missing closing parenthesis")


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

    def validate(self, node: SexpNode, expected_type: SexpReturnType = SexpReturnType.NULL, recursive: bool = True, context: str = "") -> List[str]:
        """
        Recursively validates the node.
        
        :param node: The current node to check.
        :param expected_type: The return type expected by the parent (OPR_*).
        :param recursive: Whether to validate children.
        :param context: Context string for error messages (e.g. "Argument 1 of 'when'")
        :return: A list of error messages found during validation.
        """
        return self._validate_recursive(node, expected_type, recursive, context)

    def _validate_recursive(self, node: SexpNode, expected_type: SexpReturnType, recursive: bool, context: str = "") -> List[str]:
        """
        Core recursive type-checking and semantic validation pass.

        This is the central implementation of the validator.  It is called by
        ``validate()`` and calls itself when descending into child nodes.

        **Phase 1 — Return-type resolution:**
        The actual return type of *node* is determined:
        - If *node* is a list (operator), its ``OperatorDef.return_type`` is used.
          Unknown operators produce an error and abort further descent.
          Anonymous ``<container>`` nodes (i.e. ``((...))``) are also flagged and
          treated as ``NONE`` to force a type-mismatch error.
        - If *node* is an atom, ``_get_atom_return_type()`` classifies it as
          ``NUMBER``, ``BOOL``, ``STRING``, or a named variable type.

        **Phase 2 — Type compatibility check:**
        ``_sexp_query_type_match()`` compares *expected_type* (the OPR requirement
        imposed by the parent argument slot) with the resolved actual type.
        A mismatch appends a ``Type Mismatch`` error.

        **Phase 3 — Operator argument validation** (list nodes with a known def):
        - Argument count is checked against ``OperatorDef.min_args`` /
          ``max_args``.
        - **AI-goal applicability**: operators in ``FIGHTER_BOMBER_ONLY_OPERATORS``
          are validated against ``self.current_subject``'s ship class.
        - **IFF / self-target logic**: guard and attack operators are checked for
          same-team or self-targeting mistakes via ``_validate_ai_logic()``.
        - **Player terminal-state check**: ``has-departed-delay`` and
          ``is-destroyed-delay`` using the player start ship as an argument are
          flagged as authoring errors.
        - **Recursive child descent** (when *recursive* is True):
          For each child argument, the expected OPF type is resolved using the
          generated ``_query_operator_argument_type()`` logic, converted to an OPR
          type via ``map_opf_to_opr()``, and passed into the recursive call.
          The argument-provider guard is applied before descending.
          Atom children additionally run ``_validate_atom_content()`` for
          domain-specific string validation (ship names, weapon names, etc.).
        - ``self.current_subject`` is updated around the second argument of
          ``add-goal`` so that nested AI-goal operators can check applicability
          against the correct ship/wing class.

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
                # Special handling for containers?
                # FSO does not generally allow anonymous lists (containers) where an operator is expected.
                # If we encounter one, it's likely a syntax error (e.g. ((...))).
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
            
            if num_args > op_def.max_args:
                errors.append(self._format_error(f"Operator '{node.text}' accepts at most {op_def.max_args} arguments, found {num_args}.", context))

            # 3a. AI Goal Applicability Check
            if node.text in FIGHTER_BOMBER_ONLY_OPERATORS and self.current_subject:
                # Check if subject is a fighter/bomber
                s_class = self.context.ship_to_class.get(self.current_subject)
                if not s_class:
                    s_class = self.context.wing_to_template_class.get(self.current_subject)
                
                if s_class and not is_fighter_bomber(s_class):
                    errors.append(self._format_error(
                        f"Operator '{node.text}' is invalid for non-fighter/non-bomber ship '{self.current_subject}' (class {s_class}). Larger ships only support a restricted set of AI goals.",
                        context
                    ))

            # 3b. Logical AI Checks (IFF, Self-Target)
            if self.current_subject and node.text in (GUARD_OPERATORS | ATTACK_OPERATORS):
                errors.extend(self._validate_ai_logic(node, self.current_subject, context))

            # 3c. Player-ship terminal-state check.
            # Using has-departed-delay or is-destroyed-delay with the player start ship
            # as an argument is a mission-authoring error: the mission ends immediately
            # when the player ship departs or is destroyed, so these conditions can
            # never trigger any downstream logic.  arg[0] is the delay (a number);
            # the ship/wing arguments start at index 1.
            if (
                node.text in {"has-departed-delay", "is-destroyed-delay"}
                and self.context.player_start_ship
                and len(node.children) > 1
            ):
                player_ship = self.context.player_start_ship
                for arg_node in node.children[1:]:
                    if not arg_node.is_list and arg_node.text == player_ship:
                        errors.append(self._format_error(
                            f"Invalid mission-end logic: operator '{node.text}' checks the player "
                            f"start ship '{player_ship}'. FreeSpace ends the mission immediately "
                            f"when the player ship departs or is destroyed, so this condition can "
                            f"never trigger any downstream logic. Use an event or goal that tracks "
                            f"a non-player ship, or trigger end-of-mission logic via other means.",
                            context,
                        ))
                        break  # one error per operator call is sufficient

            if recursive:
                for i, child in enumerate(node.children):
                    # Determine what OPF type the operator expects for this argument
                    arg_opf_type = self._query_operator_argument_type(op_def, i)
                    
                    # Special Subject Tracking for 'add-goal'
                    # If this is the second argument of add-goal, set current_subject
                    # based on the first argument (if it's an atom)
                    old_subject = self.current_subject
                    if node.text == "add-goal" and i == 1 and len(node.children) > 0:
                        first_arg = node.children[0]
                        if not first_arg.is_list:
                            self.current_subject = first_arg.text
                    # Also handle nested Subject inheritance if already set
                    elif self.current_subject:
                        pass # Keep current_subject
                    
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
                    errors.extend(slot_errors or self._validate_recursive(
                        child, child_expected_opr, recursive, child_context
                    ))
                    
                    # Restore subject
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

    def _validate_ai_logic(self, node: SexpNode, subject_name: str, context: str) -> List[str]:
        """
        Performs logical checks for AI goals (IFF consistency and self-targeting).
        """
        errors = []
        if not node.children:
            return errors
        
        # Target is always the first argument (index 0) for these operators
        target_node = node.children[0]
        if target_node.is_list:
            # Cannot easily validate logical targets that are SEXPs
            return errors
            
        target_name = target_node.text
        
        # 1. Self-Targeting Check
        if subject_name == target_name:
            errors.append(self._format_error(
                f"Self-targeting error: '{subject_name}' is ordered to '{node.text}' itself.",
                context
            ))

        # 2. IFF Consistency Check
        subject_team = self.context.ship_to_team.get(subject_name) or self.context.wing_to_team.get(subject_name)
        target_team = self.context.ship_to_team.get(target_name) or self.context.wing_to_team.get(target_name)
        
        # Only validate if we know teams for both
        if subject_team and target_team:
            if node.text in GUARD_OPERATORS:
                # Friendly cannot guard Hostile (and vice versa)
                if subject_team == "Friendly" and target_team == "Hostile":
                    errors.append(self._format_error(
                        f"IFF Logic error: Friendly ship '{subject_name}' cannot be ordered to guard Hostile ship '{target_name}'.",
                        context
                    ))
                elif subject_team == "Hostile" and target_team == "Friendly":
                    errors.append(self._format_error(
                        f"IFF Logic error: Hostile ship '{subject_name}' cannot be ordered to guard Friendly ship '{target_name}'.",
                        context
                    ))
            
            elif node.text in ATTACK_OPERATORS:
                # Friendly cannot attack Friendly
                if subject_team == "Friendly" and target_team == "Friendly":
                    errors.append(self._format_error(
                        f"IFF Logic error: Friendly ship '{subject_name}' cannot be ordered to attack Friendly ship '{target_name}'.",
                        context
                    ))
                    
        return errors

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
            return [self._format_error(f"Invalid Ship Class: '{text}'", context)]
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

    def _validate_subsystem(self, text: str, context: str, node: SexpNode) -> List[str]:
        """
        Validate a subsystem name atom against known FSO subsystem lists.

        Two-pass validation:
        1. **Global check**: the name must appear in ``ALL_KNOWN_SUBSYSTEMS``
           (the union of all subsystem names across all ship classes, plus the
           virtual subsystems ``"pilot"``, ``"hull"``, and ``"shields"``).
           If it is not known globally, validation fails immediately — the name
           does not exist in any ship, so it cannot be valid.
        2. **Class-specific check**: if the associated ship or wing can be
           inferred via ``_get_associated_ship_node()``, and if that ship class
           has a known subsystem list in ``fs_data.ALLOWED_SUBSYSTEMS``, the name
           is further checked against the per-class list.  The virtual subsystems
           ``"pilot"``, ``"hull"``, and ``"shields"`` bypass this check and are
           always allowed.  Ships classes without subsystem data (e.g. NavBuoys,
           class ``"Unknown"``) also bypass the class-specific check.

        :param text: The subsystem name atom text to validate.
        :param context: Human-readable context label for error messages.
        :param node: The atom ``SexpNode`` (used by ``_get_associated_ship_node``
            to find the parent operator context).
        :return: A list of error strings (empty if valid).
        """
        # 1. Basic check against global list
        if text not in ALL_KNOWN_SUBSYSTEMS:
            return [self._format_error(f"Invalid Subsystem: '{text}'. (Not found in any known ship class)", context)]
            
        # 2. Context-aware check against specific ship/wing class
        ship_node = self._get_associated_ship_node(node)
        if ship_node and not ship_node.is_list:
            ship_name = ship_node.text
            
            # Resolve ship class
            s_class = self.context.ship_to_class.get(ship_name)
            if not s_class:
                s_class = self.context.wing_to_template_class.get(ship_name)
                
            if s_class:
                if s_class in fs_data.ALLOWED_SUBSYSTEMS:
                    allowed = fs_data.ALLOWED_SUBSYSTEMS[s_class]
                    # Virtual/Special subsystems are always allowed
                    if text.lower() not in ["pilot", "hull", "shields"] and text not in allowed:
                        return [self._format_error(
                            f"Ship '{ship_name}' (class {s_class}) does not have a subsystem named '{text}'.",
                            context
                        )]
                elif s_class != "Unknown":
                    # We have a class but no subsystem data for it?
                    # This might happen for special objects like NavBuoys.
                    # If the global list had it, we allow it.
                    pass
                    
        return []

    def _validate_dockpoint(self, text: str, context: str, node: SexpNode) -> List[str]:
        """
        Validate a dockpoint name atom against known FSO dockpoint lists.

        Two-pass validation:
        1. **Global check**: the name must appear in ``ALL_KNOWN_DOCKPOINTS``
           (the union of all dockpoint names across all ship classes).  Fails
           immediately if the name is not known globally.
        2. **Class-specific check**: attempts to identify the ship class that owns
           this dockpoint, then checks the name against that class's canonical
           dockpoint list in ``fs_data.ALLOWED_DOCKPOINTS``.

           For the ``ai-dock`` operator specifically:
           - Argument index 1 (``DockerPoint``) is resolved against
             ``self.current_subject`` (the ship being given the AI goal).
           - Argument index 2 (``DockeePoint``) is resolved against the first
             argument of the ``ai-dock`` call (the dockee ship).
           For other operators the generic ``_get_associated_ship_node()``
           heuristic is used as a fallback.

        :param text: The dockpoint name atom text to validate.
        :param context: Human-readable context label for error messages.
        :param node: The atom ``SexpNode`` (used to resolve operator context
            and sibling arguments).
        :return: A list of error strings (empty if valid).
        """
        # 1. Basic check against global list
        if text not in ALL_KNOWN_DOCKPOINTS:
            return [self._format_error(f"Invalid Dockpoint: '{text}'. (Not found in any known ship class)", context)]
            
        # 2. Context-aware check
        if not node.parent or not node.parent.is_list:
            return []
            
        try:
            current_index = node.parent.children.index(node)
        except ValueError:
            return []
            
        op_name = node.parent.text
        if op_name not in OPERATORS:
            return []
            
        # Logic for ai-dock: ( ai-dock Dockee DockerPoint DockeePoint Priority )
        # Note: In initial_orders, "docker" is current_subject.
        # Dockee (Arg 1 in SEXP, Index 0 in children)
        # DockerPoint (Arg 2, Index 1) -> Context is docker (current_subject)
        # DockeePoint (Arg 3, Index 2) -> Context is Dockee (Arg 1 / Index 0)
        ship_name = None
        if op_name == "ai-dock":
            if current_index == 1: # DockerPoint
                ship_name = self.current_subject
            elif current_index == 2: # DockeePoint
                if len(node.parent.children) > 0:
                    ship_node = node.parent.children[0]
                    if not ship_node.is_list:
                        ship_name = ship_node.text
        
        # DEBUG
        # print(f"DEBUG: op={op_name}, idx={current_index}, node={text}, ship_name={ship_name}")
        
        if not ship_name:
            # Fallback to _get_associated_ship_node heuristic for other operators
            ship_node = self._get_associated_ship_node(node)
            if ship_node and not ship_node.is_list:
                ship_name = ship_node.text
                
        if ship_name:
            s_class = self.context.ship_to_class.get(ship_name)
            if not s_class:
                s_class = self.context.wing_to_template_class.get(ship_name)
                
            if s_class and s_class in fs_data.ALLOWED_DOCKPOINTS:
                allowed = fs_data.ALLOWED_DOCKPOINTS[s_class]
                if text not in allowed:
                    return [self._format_error(
                        f"Ship '{ship_name}' (class {s_class}) does not have a dockpoint named '{text}'.",
                        context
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

def iter_mission_sexps(mission):
    """Yield the author-facing field label, formula, expected type and AI-order subject."""
    for event in mission.events:
        yield f"Event '{event.name or '<unnamed>'}' formula", event.formula, SexpReturnType.NULL, None
    for goal in mission.goals:
        yield f"Goal '{goal.name}' formula", goal.formula, SexpReturnType.BOOL, None
    for kind, entities in (("Ship", mission.ships), ("Wing", mission.wings)):
        for entity in entities:
            for field in ("arrival_cue", "departure_cue"):
                cue = getattr(entity, field)
                if cue is not None:
                    yield f"{kind} '{entity.name}' {field}", cue, SexpReturnType.BOOL, None
            if entity.initial_orders is not None:
                yield f"{kind} '{entity.name}' initial_orders", entity.initial_orders, SexpReturnType.NULL, entity.name
    for index, stage in enumerate(mission.debriefing.stages, 1):
        yield f"Debriefing stage {index} display_condition", stage.display_condition, SexpReturnType.BOOL, None


def validate_mission(mission) -> bool:
    """
    Main entry point for FSIF converter integration.
    :param mission: The hydrated Mission object (data_models.Mission)
    :return: True if passed, False if errors found
    """
    logger.info("[INFO] [Advanced SEXP Validator] Starting strict validation...")

    # 1. Build Context
    ctx = MissionContext.from_mission(mission)
    
    parser = SexpParser()
    validator = SexpValidator(ctx)
    
    total_errors = 0
    
    # Execution — current_subject is passed directly in the tuple; no string parsing needed.
    for desc, sexp, expected_type, current_subject in iter_mission_sexps(mission):
        validator.current_subject = current_subject

        try:
            roots = parser.parse_field(sexp, multiple=current_subject is not None)
            for root in roots:
                errors = validator.validate(root, expected_type=expected_type)
                if errors:
                    logger.error(f"[ERROR] [FAIL] {desc}:")
                    for e in errors:
                        logger.error(f"  - {e}")
                    total_errors += len(errors)
        except SyntaxError as e:
            logger.error(f"[ERROR] {desc}: {e}")
            total_errors += 1
        except Exception as e:
            logger.error(f"[ERROR] [CRASH] {desc}: Parser exception: {e}")
            total_errors += 1

    if total_errors > 0:
        logger.error(f"[FAILED] [Advanced SEXP Validator] Validation FAILED with {total_errors} errors.")
        return False
    else:
        logger.info("[SUCCESS] [Advanced SEXP Validator] Validation PASSED.")
        return True
