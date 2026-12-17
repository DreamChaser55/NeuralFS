from typing import Dict, List, Optional, Set, Tuple

from common.sexp import argument_values
from FSIF_to_FS2_Converter.Advanced_SEXP_Validator.advanced_sexp_validator import (
    OPERATORS,
    iter_mission_sexps,
    player_outcome_checks,
)
from FSIF_to_FS2_Converter.Advanced_SEXP_Validator.generated_code.opf_definitions import (
    OPF_MESSAGE,
    OPF_MESSAGE_OR_STRING,
    OPF_WHO_FROM,
)
from FSIF_to_FS2_Converter.Advanced_SEXP_Validator.generated_code.sexp_argument_logic import get_argument_type
from .mission_logic import cross_event_advisories, mission_logic_warnings

MAX_SEXP_TOKEN_LENGTH = 31


# Departure-checking SEXP operators that rely on logged ship departures and
# therefore will not trigger/register for ships removed via 'ship-vanish'.
# Value tuple: (first_entity_arg_index, accepts_ships, accepts_wings).
_DEPARTURE_CHECK_OPERATORS: Dict[str, Tuple[int, bool, bool]] = {
    "has-departed": (0, True, True),
    "has-departed-delay": (1, True, True),
    "destroyed-or-departed-delay": (1, True, True),
    "percent-ships-departed": (1, True, True),
    "depart-node-delay": (2, True, False),
    "time-ship-departed": (0, True, False),
    "time-wing-departed": (0, False, True),
}

class SexpChecksMixin:
    def validate_mission_logic(self):
        from .event_index import EventIndex
        from .event_checks import pending_goals
        index = getattr(self, "event_index", None) or EventIndex(self.mission, self.sexp_cache)
        for finding in cross_event_advisories(self.mission, index):
            self.log_warning(finding.message, code=finding.code, field=finding.field, subjects=finding.subjects,
                             evidence=finding.evidence, correction=finding.correction)
        messages = list(mission_logic_warnings(self.mission, self.sexp_cache, index, include_advisories=False))
        for message in messages:
            self.log_warning(message)
        for event, goal, site in pending_goals(index):
            if any(m.startswith(f"Event '{event.name}' appears unreachable") for m in messages):
                continue
            correction = f"Move end-mission to a separate event guarded by is-goal-true-delay for '{goal.name}'."
            self.log_warning(
                f"GOAL_PENDING_AT_END {event.path} '{event.name}' can end the mission before "
                f"primary goal '{goal.name}' receives credit for that event. {correction}",
                code="GOAL_PENDING_AT_END", field=event.path, subjects=(event.name, goal.name),
                evidence={"site": site, "goal": goal.path, "dependency": repr(goal.root)}, correction=correction,
            )

    def validate_sexps(self, *, advanced=False):
        """Check field boundaries and engine token limits with the semantic validator's parser."""
        for field in iter_mission_sexps(self.mission):
            context = field.label
            parsed = field.parse(self.sexp_cache)
            if parsed.error:
                detail = f"Mismatched parentheses: {parsed.error}" if "parenthesis" in parsed.error else parsed.error
                if not advanced:
                    self.log_error(f"SEXP error: {context}: {detail}", code="SEXP_PARSE", field=field.path)
                continue
            for root in parsed.roots:
                if not advanced and root.text not in OPERATORS:
                    self.log_error(f"SEXP error: {context}: Unknown operator '{root.text}'.", field=field.path)
            for token in parsed.tokens:
                if token.startswith('"'):
                    continue
                if token == "#":
                    self.log_error(f"SEXP error: {context}: Likely YAML comment leakage ('# ' found).", field=field.path)
                if len(token) > MAX_SEXP_TOKEN_LENGTH:
                    self.log_error(
                        f"SEXP error: {context}: Token '{token[:15]}...' length {len(token)} "
                        f"exceeds limit ({MAX_SEXP_TOKEN_LENGTH}).", field=field.path,
                    )

    def validate_directive_text_sexp_compatibility(self):
        """
        Warn if events with hud_directive_text use is-event-true-delay, is-event-false-delay,
        or similar event/goal-referencing SEXPs in their formula.

        The FSO engine cannot initially evaluate the possibility of an event becoming
        true/false when its formula references other events or goals via these operators.
        As a result, the grey 'pending' directive is never displayed on the HUD.

        Events with hud_directive_text should use simple, directly-evaluable conditions
        (e.g., is-destroyed-delay, has-arrived-delay, percent-ships-destroyed).
        """
        DIRECTIVE_INCOMPATIBLE_SEXPS = [
            "is-event-true-delay",
            "is-event-false-delay",
            "is-event-true-msecs-delay",
            "is-event-false-msecs-delay",
            "is-goal-true-delay",
            "is-goal-false-delay",
        ]

        for i, event in enumerate(self.mission.events):
            if not event.hud_directive_text or not event.formula:
                continue

            parsed = self.sexp_cache.parse(event.formula)
            if not parsed.roots:
                continue  # validate_sexps reports structural errors with the field name.
            root, = parsed.roots
            operators = {node.text for node in root.walk() if node.is_list}
            found_ops = [op for op in DIRECTIVE_INCOMPATIBLE_SEXPS if op in operators]

            if found_ops:
                event_name = event.name if event.name else f"(unnamed, index {i})"
                ops_str = ", ".join(f"'{op}'" for op in found_ops)
                self.log_warning(
                    f"Event '{event_name}' has hud_directive_text but its formula uses "
                    f"{ops_str}. HUD directive text does not work correctly when the formula "
                    f"references other events or goals via these SEXPs: the engine cannot "
                    f"initially determine whether the event could become true or false, so "
                    f"the grey directive will never be displayed on the HUD. "
                    f"Use simpler, directly-evaluable conditions (e.g., is-destroyed-delay, "
                    f"has-arrived-delay, percent-ships-destroyed) in events with hud_directive_text.",
                    field=f"mission_flow.events[{i}].formula",
                )

    def validate_ship_vanish_departure_conflicts(self):
        """
        Warn if a ship removed with ``ship-vanish`` (or a wing containing such a
        ship) is checked by a departure-tracking SEXP anywhere in the mission.

        In FSO, ``ship-vanish`` removes a ship without logging a departure, so
        operators such as ``has-departed-delay``, ``destroyed-or-departed-delay``,
        and ``percent-ships-departed`` will not count that ship as departed.
        """
        # Pass 1: Collect every ship targeted by (ship-vanish ...) across events.
        vanished_ships: Dict[str, List[str]] = {}
        for i, event in enumerate(self.mission.events):
            if not event.formula:
                continue
            event_name = event.name if event.name else f"(unnamed, index {i})"
            for root in self.sexp_cache.parse(event.formula).roots:
                for node in root.walk():
                    if node.is_list and node.text == "ship-vanish":
                        for arg in node.children:
                            if not arg.is_list and arg.text:
                                events_list = vanished_ships.setdefault(arg.text, [])
                                if event_name not in events_list:
                                    events_list.append(event_name)

        if not vanished_ships:
            return

        # Map wings that contain at least one vanished member ship.
        vanished_wing_members: Dict[str, List[str]] = {}
        for wing in self.mission.wings:
            for member in wing.ships:
                if member.name in vanished_ships:
                    members_list = vanished_wing_members.setdefault(wing.name, [])
                    if member.name not in members_list:
                        members_list.append(member.name)

        # Pass 2: Inspect each SEXP field for departure checks.
        seen_warnings: Set[Tuple[str, str, str]] = set()

        for field in iter_mission_sexps(self.mission):
            ctx = field.label
            for root in field.parse(self.sexp_cache).roots:
                for node in root.walk():
                    if not node.is_list or node.text not in _DEPARTURE_CHECK_OPERATORS:
                        continue
                    start_idx, accepts_ships, accepts_wings = _DEPARTURE_CHECK_OPERATORS[node.text]
                    for arg in node.children[start_idx:]:
                        if arg.is_list or not arg.text:
                            continue
                        target = arg.text
                        if accepts_ships and target in vanished_ships:
                            key = (ctx, node.text, target)
                            if key in seen_warnings:
                                continue
                            seen_warnings.add(key)
                            events_str = ", ".join(f"'{e}'" for e in vanished_ships[target])
                            self.log_warning(
                                f"{ctx} uses '{node.text}' to check ship '{target}', which is "
                                f"removed via 'ship-vanish' in event(s) {events_str}. Ships "
                                f"vanished with 'ship-vanish' do not log a departure, so "
                                f"'{node.text}' will never trigger for '{target}'. Use a normal "
                                f"warp-out (departure_cue / ai-warp-out) if departure tracking "
                                f"is needed, or chain off the vanishing event with "
                                f"'is-event-true-delay'.", field=field.path,
                            )
                        elif accepts_wings and target in vanished_wing_members:
                            key = (ctx, node.text, target)
                            if key in seen_warnings:
                                continue
                            seen_warnings.add(key)
                            members = vanished_wing_members[target]
                            members_str = ", ".join(f"'{m}'" for m in members)
                            vanish_events: List[str] = []
                            for m in members:
                                for ev in vanished_ships[m]:
                                    if ev not in vanish_events:
                                        vanish_events.append(ev)
                            events_str = ", ".join(f"'{e}'" for e in vanish_events)
                            self.log_warning(
                                f"{ctx} uses '{node.text}' to check wing '{target}', whose "
                                f"member(s) {members_str} are removed via 'ship-vanish' in "
                                f"event(s) {events_str}. Ships vanished with 'ship-vanish' do "
                                f"not log a departure, so '{node.text}' may not evaluate as "
                                f"expected for wing '{target}'. Use a normal warp-out "
                                f"(departure_cue / ai-warp-out) or track the vanishing event "
                                f"with 'is-event-true-delay'.", field=field.path,
                            )

    def validate_player_ship_outcome_sexps(self):
        """
        Warn if ``is-destroyed``, ``is-destroyed-delay``, ``has-departed``, or
        ``has-departed-delay`` checks the player start ship.

        FreeSpace ends the mission immediately when the player ship is destroyed
        or departs, so downstream event/goal logic depending on those checks
        cannot trigger as intended.
        """
        player_ship = getattr(self.mission.player_setup, "start_ship", None)
        if not player_ship:
            return

        for field in iter_mission_sexps(self.mission):
            if field.post_mission:
                continue
            nodes = (node for root in field.parse(self.sexp_cache).roots for node in root.walk())
            for operator in dict.fromkeys(player_outcome_checks(nodes, player_ship)):
                self.log_warning(
                    f"{field.label} uses '{operator}' to check player ship '{player_ship}'. "
                    f"FreeSpace ends the mission when the player ship is destroyed or departs. "
                    f"Use this check in a debriefing stage.", field=field.path,
                )

    def validate_message_usage_and_speakers(self):
        """Check message references and senders using the generated argument types."""
        pre_destroyed_ships: Dict[str, int] = {
            ship.name: ship.destroyed_before_mission_seconds
            for ship in self.mission.ships
            if ship.name and getattr(ship, "destroyed_before_mission_seconds", 0) > 0
        }

        referenced_messages: Set[Optional[str]] = set()
        seen_speaker_warnings: Set[Tuple[str, str]] = set()

        for field in iter_mission_sexps(self.mission):
            for root in field.parse(self.sexp_cache).roots:
                for node in root.walk():
                    op = OPERATORS.get(node.text) if node.is_list else None
                    if op is None:
                        continue
                    for index, arg in enumerate(node.children):
                        opf = get_argument_type(op.id, index)
                        if opf in (OPF_MESSAGE, OPF_MESSAGE_OR_STRING):
                            referenced_messages.update(value.casefold() if value is not None else None
                                                       for value in argument_values(arg))
                        elif opf == OPF_WHO_FROM and node.text.startswith("send-"):
                            for sender in argument_values(arg):
                                if sender:
                                    self._check_pre_destroyed_sender(
                                        field.label, sender, pre_destroyed_ships, seen_speaker_warnings
                                    )

        if None in referenced_messages:
            return  # A runtime value can still refer to any message.
        for msg in self.mission.messages:
            if msg.name and msg.name.casefold() not in referenced_messages:
                self.log_warning(
                    f"Message '{msg.name}' is defined in mission_flow.messages but is never "
                    f"referenced by any message-sending SEXP. Remove it or reference it in a formula."
                )

    def _check_pre_destroyed_sender(
        self,
        field: str,
        sender: str,
        pre_destroyed_ships: Dict[str, int],
        seen_speaker_warnings: Set[Tuple[str, str]],
    ):
        if sender in pre_destroyed_ships:
            key = (field, sender)
            if key in seen_speaker_warnings:
                return
            seen_speaker_warnings.add(key)
            sec = pre_destroyed_ships[sender]
            self.log_warning(
                f"{field} uses pre-destroyed ship '{sender}' "
                f"(destroyed_before_mission_seconds={sec}) as a message sender. "
                f"Destroyed ships cannot transmit messages in FSO; use '#Command', "
                f"a surviving ship, or '<any wingman>' instead."
            )
