import re
from typing import Dict, Iterator, List, Set, Tuple

try:
    from ..Advanced_SEXP_Validator.advanced_sexp_validator import SexpNode, SexpParser
except (ImportError, ValueError):
    from Advanced_SEXP_Validator.advanced_sexp_validator import SexpNode, SexpParser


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

# Operators that check whether a ship has been destroyed or has departed.
# Value: index of the first ship/wing entity argument.
_PLAYER_OUTCOME_OPERATORS: Dict[str, int] = {
    "is-destroyed": 0,
    "is-destroyed-delay": 1,
    "has-departed": 0,
    "has-departed-delay": 1,
}


def _iter_sexp_nodes(node: SexpNode) -> Iterator[SexpNode]:
    """Yield *node* and every descendant ``SexpNode`` in pre-order."""
    yield node
    for child in node.children:
        yield from _iter_sexp_nodes(child)


class SexpChecksMixin:
    def validate_sexps(self):
        """
        Perform structural validation of all SEXP formulas in the mission.

        Checks:
        - Event formulas, goal formulas, ship/wing arrival_cue and
          departure_cue fields, and initial_orders.
        - Parenthesis balance.
        - YAML comment leakage.
        - Token length limits.
        - Basic operator validity (outermost operator only).

        Note: Deep semantic analysis of nested operators, argument types, and
        entity references is delegated to the Advanced SEXP Validator.
        """
        # Gather all SEXP strings with context
        sexps = []
        
        # Events
        for e in self.mission.events:
            if e.formula: sexps.append((f"Event '{e.name}' formula", e.formula))
            
        # Goals
        for g in self.mission.goals:
            if g.formula: sexps.append((f"Goal '{g.name}' formula", g.formula))
            
        # Ships/Wings conditions and initial_orders
        for s in self.mission.ships:
            if s.arrival_cue: sexps.append((f"Ship '{s.name}' arrival_cue", s.arrival_cue))
            if s.departure_cue: sexps.append((f"Ship '{s.name}' departure_cue", s.departure_cue))
            if s.initial_orders: sexps.append((f"Ship '{s.name}' initial_orders", s.initial_orders))
            
        for w in self.mission.wings:
            if w.arrival_cue: sexps.append((f"Wing '{w.name}' arrival_cue", w.arrival_cue))
            if w.departure_cue: sexps.append((f"Wing '{w.name}' departure_cue", w.departure_cue))
            if w.initial_orders: sexps.append((f"Wing '{w.name}' initial_orders", w.initial_orders))
            
        for ctx, sexp in sexps:
            self._check_sexp_string(ctx, sexp)

    def _check_sexp_string(self, context, sexp):
        """
        Helper method to perform basic structural checks on a single SEXP string.
        """
        if not sexp: return
        
        # 1. Parens
        open_p = sexp.count('(')
        close_p = sexp.count(')')
        if open_p != close_p:
            self.log_error(f"SEXP error: {context}: Mismatched parentheses (Open: {open_p}, Close: {close_p})")
            
        # Regex to strip string literals, respecting escaped quotes/backslashes
        clean = re.sub(r'"(\\.|[^"\\])*"', '""', sexp)

        # 2. YAML Comments (# space)
        if re.search(r'#\s', clean):
             self.log_error(f"SEXP error: {context}: Likely YAML comment leakage ('# ' found).")
             
        # 3. Token Length & Operator Validity
        # Parse first token (Outermost Operator)
        match = re.search(r'\(\s*([^\s)]+)', clean)
        if match:
             operator = match.group(1)
             if self.allowed_sexp_operators and operator not in self.allowed_sexp_operators:
                  try:
                      float(operator)
                  except ValueError:
                      if operator not in ('true', 'false'):
                           self.log_error(f"SEXP error: {context}: Unknown operator '{operator}'.")

        # Split by delimiters (parens, whitespace) for length check
        tokens = re.split(r'[\s()]+', clean)
        for t in tokens:
            if not t: continue
            if len(t) >= 30:
                self.log_error(f"SEXP error: {context}: Token '{t[:15]}...' length {len(t)} exceeds limit (<30).")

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

            # Strip quoted string literals to avoid false positives from event/goal
            # name arguments that happen to contain an operator name as a substring.
            formula_clean = re.sub(r'"(\\.|[^"\\])*"', '""', event.formula)

            found_ops = [op for op in DIRECTIVE_INCOMPATIBLE_SEXPS if op in formula_clean]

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
                    f"has-arrived-delay, percent-ships-destroyed) in events with hud_directive_text."
                )

    def validate_ship_vanish_departure_conflicts(self):
        """
        Warn if a ship removed with ``ship-vanish`` (or a wing containing such a
        ship) is checked by a departure-tracking SEXP anywhere in the mission.

        In FSO, ``ship-vanish`` removes a ship without logging a departure, so
        operators such as ``has-departed-delay``, ``destroyed-or-departed-delay``,
        and ``percent-ships-departed`` will not count that ship as departed.
        """
        parser = SexpParser()

        # Pass 1: Collect every ship targeted by (ship-vanish ...) across events.
        vanished_ships: Dict[str, List[str]] = {}
        for i, event in enumerate(self.mission.events):
            if not event.formula:
                continue
            event_name = event.name if event.name else f"(unnamed, index {i})"
            try:
                roots = parser.parse(event.formula)
            except SyntaxError:
                continue
            for root in roots:
                for node in _iter_sexp_nodes(root):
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

        # Pass 2: Gather all SEXP fields where departure checks can appear.
        sexp_fields: List[Tuple[str, str]] = []
        for i, event in enumerate(self.mission.events):
            if event.formula:
                event_name = event.name if event.name else f"(unnamed, index {i})"
                sexp_fields.append((f"Event '{event_name}' formula", event.formula))
        for goal in self.mission.goals:
            if goal.formula:
                sexp_fields.append((f"Goal '{goal.name}' formula", goal.formula))
        for ship in self.mission.ships:
            if ship.arrival_cue:
                sexp_fields.append((f"Ship '{ship.name}' arrival_cue", ship.arrival_cue))
            if ship.departure_cue:
                sexp_fields.append((f"Ship '{ship.name}' departure_cue", ship.departure_cue))
        for wing in self.mission.wings:
            if wing.arrival_cue:
                sexp_fields.append((f"Wing '{wing.name}' arrival_cue", wing.arrival_cue))
            if wing.departure_cue:
                sexp_fields.append((f"Wing '{wing.name}' departure_cue", wing.departure_cue))
        if getattr(self.mission, "debriefing", None) and self.mission.debriefing.stages:
            for i, stage in enumerate(self.mission.debriefing.stages):
                if stage.display_condition:
                    sexp_fields.append(
                        (f"Debriefing stage {i + 1} display_condition", stage.display_condition)
                    )

        seen_warnings: Set[Tuple[str, str, str]] = set()

        for ctx, sexp in sexp_fields:
            try:
                roots = parser.parse(sexp)
            except SyntaxError:
                continue
            for root in roots:
                for node in _iter_sexp_nodes(root):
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
                                f"'is-event-true-delay'."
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
                                f"with 'is-event-true-delay'."
                            )

    def _collect_all_sexp_fields(self) -> List[Tuple[str, str]]:
        """Return ``(context, sexp_string)`` pairs for all SEXP-bearing mission fields."""
        sexp_fields: List[Tuple[str, str]] = []
        for i, event in enumerate(self.mission.events):
            if event.formula:
                event_name = event.name if event.name else f"(unnamed, index {i})"
                sexp_fields.append((f"Event '{event_name}' formula", event.formula))
        for goal in self.mission.goals:
            if goal.formula:
                sexp_fields.append((f"Goal '{goal.name}' formula", goal.formula))
        for ship in self.mission.ships:
            if ship.arrival_cue:
                sexp_fields.append((f"Ship '{ship.name}' arrival_cue", ship.arrival_cue))
            if ship.departure_cue:
                sexp_fields.append((f"Ship '{ship.name}' departure_cue", ship.departure_cue))
        for wing in self.mission.wings:
            if wing.arrival_cue:
                sexp_fields.append((f"Wing '{wing.name}' arrival_cue", wing.arrival_cue))
            if wing.departure_cue:
                sexp_fields.append((f"Wing '{wing.name}' departure_cue", wing.departure_cue))
        if getattr(self.mission, "debriefing", None) and self.mission.debriefing.stages:
            for i, stage in enumerate(self.mission.debriefing.stages):
                if stage.display_condition:
                    sexp_fields.append(
                        (f"Debriefing stage {i + 1} display_condition", stage.display_condition)
                    )
        return sexp_fields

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

        parser = SexpParser()
        seen_warnings: Set[Tuple[str, str]] = set()

        for ctx, sexp in self._collect_all_sexp_fields():
            try:
                roots = parser.parse(sexp)
            except SyntaxError:
                continue
            for root in roots:
                for node in _iter_sexp_nodes(root):
                    if not node.is_list or node.text not in _PLAYER_OUTCOME_OPERATORS:
                        continue
                    start_idx = _PLAYER_OUTCOME_OPERATORS[node.text]
                    for arg in node.children[start_idx:]:
                        if arg.is_list or not arg.text:
                            continue
                        if arg.text == player_ship:
                            key = (ctx, node.text)
                            if key in seen_warnings:
                                continue
                            seen_warnings.add(key)
                            self.log_warning(
                                f"{ctx} uses '{node.text}' to check player ship '{player_ship}'. "
                                f"FreeSpace ends the mission immediately when the player ship is "
                                f"destroyed or departs, so this condition cannot trigger downstream "
                                f"mission logic."
                            )

    def validate_message_usage_and_speakers(self):
        """
        Advisory checks on mission messages and message-sending SEXPs:

        1. Unused messages: warn if a message defined in ``mission_flow.messages``
           is never referenced by any ``send-message``, ``send-message-list``,
           ``send-random-message``, or ``training-msg`` SEXP.
        2. Pre-destroyed speakers: warn if any ``send-message*`` SEXP uses a
           ship with ``destroyed_before_mission_seconds > 0`` as the sender.
        """
        parser = SexpParser()

        pre_destroyed_ships: Dict[str, int] = {
            ship.name: ship.destroyed_before_mission_seconds
            for ship in self.mission.ships
            if ship.name and getattr(ship, "destroyed_before_mission_seconds", 0) > 0
        }

        referenced_messages: Set[str] = set()
        seen_speaker_warnings: Set[Tuple[str, str]] = set()

        for i, event in enumerate(self.mission.events):
            if not event.formula:
                continue
            event_name = event.name if event.name else f"(unnamed, index {i})"
            try:
                roots = parser.parse(event.formula)
            except SyntaxError:
                continue

            for root in roots:
                for node in _iter_sexp_nodes(root):
                    if not node.is_list:
                        continue
                    op = node.text
                    args = node.children

                    if op == "send-message":
                        if len(args) >= 1 and not args[0].is_list and args[0].text:
                            self._check_pre_destroyed_sender(
                                event_name, args[0].text, pre_destroyed_ships, seen_speaker_warnings
                            )
                        if len(args) >= 3 and not args[2].is_list and args[2].text:
                            referenced_messages.add(args[2].text)

                    elif op == "send-message-list":
                        # Groups of four: sender, priority, message-name, delay
                        for idx in range(0, len(args), 4):
                            if idx < len(args) and not args[idx].is_list and args[idx].text:
                                self._check_pre_destroyed_sender(
                                    event_name, args[idx].text, pre_destroyed_ships, seen_speaker_warnings
                                )
                            msg_idx = idx + 2
                            if msg_idx < len(args) and not args[msg_idx].is_list and args[msg_idx].text:
                                referenced_messages.add(args[msg_idx].text)

                    elif op == "send-random-message":
                        if len(args) >= 1 and not args[0].is_list and args[0].text:
                            self._check_pre_destroyed_sender(
                                event_name, args[0].text, pre_destroyed_ships, seen_speaker_warnings
                            )
                        for msg_arg in args[2:]:
                            if not msg_arg.is_list and msg_arg.text:
                                referenced_messages.add(msg_arg.text)

                    elif op == "training-msg":
                        if len(args) >= 1 and not args[0].is_list and args[0].text:
                            referenced_messages.add(args[0].text)

        for msg in self.mission.messages:
            if msg.name and msg.name not in referenced_messages:
                self.log_warning(
                    f"Message '{msg.name}' is defined in mission_flow.messages but is never "
                    f"referenced by any message-sending SEXP (send-message, send-message-list, "
                    f"send-random-message, or training-msg). Remove unused messages or trigger "
                    f"them from an event."
                )

    def _check_pre_destroyed_sender(
        self,
        event_name: str,
        sender: str,
        pre_destroyed_ships: Dict[str, int],
        seen_speaker_warnings: Set[Tuple[str, str]],
    ):
        if sender in pre_destroyed_ships:
            key = (event_name, sender)
            if key in seen_speaker_warnings:
                return
            seen_speaker_warnings.add(key)
            sec = pre_destroyed_ships[sender]
            self.log_warning(
                f"Event '{event_name}' uses pre-destroyed ship '{sender}' "
                f"(destroyed_before_mission_seconds={sec}) as a message sender. "
                f"Destroyed ships cannot transmit messages in FSO; use '#Command', "
                f"a surviving ship, or '<any wingman>' instead."
            )