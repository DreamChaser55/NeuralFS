import unittest
import sys
import os
from pathlib import Path

# Adjust path to find the modules in parent directories
current_dir = Path(__file__).resolve().parent
validator_dir = current_dir.parent
converter_dir = validator_dir.parent

sys.path.insert(0, str(converter_dir))
sys.path.insert(0, str(validator_dir))
repo_root = converter_dir.parent
sys.path.insert(0, str(repo_root))

from FSIF_to_FS2_Converter.Advanced_SEXP_Validator.advanced_sexp_validator import SexpParser, SexpValidator, MissionContext, SexpReturnType
from FSIF_to_FS2_Converter.Advanced_SEXP_Validator.generated_code.opf_definitions import OPF_SHIP_NOT_PLAYER
from common import fs_data

class TestAdvancedSexpValidator(unittest.TestCase):
    def setUp(self):
        self.ctx = MissionContext()
        self.ctx.ships.add("Alpha 1")
        self.ctx.wings.add("Alpha")
        self.ctx.variables["hull_strength"] = SexpReturnType.NUMBER
        self.ctx.events.add("Event 1")
        self.ctx.goals.add("Goal 1")
        self.ctx.messages.add("Message 1")
        
        self.parser = SexpParser()
        self.validator = SexpValidator(self.ctx)

    def validate_string(self, sexp_str, expected_type=SexpReturnType.NULL):
        roots = self.parser.parse(sexp_str)
        self.assertTrue(roots, f"Failed to parse: {sexp_str}")
        errors = []
        for root in roots:
            errors.extend(self.validator.validate(root, expected_type=expected_type))
        return errors

    def test_valid_basic(self):
        errors = self.validate_string('(when (true) (do-nothing))', SexpReturnType.NULL)
        self.assertEqual(errors, [])

    def test_only_cond_accepts_boolean_action_clauses(self):
        self.assertEqual(self.validate_string(
            '(cond ((false) (do-nothing)) ((true) (do-nothing) (allow-ship "GTF Apollo")))'), [])
        for invalid in (
            '(when ((true) (do-nothing)) (do-nothing))',
            '(cond (true) (do-nothing))',
            '(cond ((true)))',
            '(cond ((do-nothing) (do-nothing)))',
            '(cond ((true) (true)))',
            '(cond ((true) (do-nothing) (unknown)))',
            '(cond ((true) (protect-ship "Unknown Ship")))',
        ):
            with self.subTest(expression=invalid):
                self.assertTrue(self.validate_string(invalid))

    def test_numeric_and_string_data_in_flexible_slots(self):
        for expression in (
            '(modify-variable "counter" 42)',
            '(modify-variable "counter" (+ 40 2))',
            '(modify-variable "label" "42")',
            '(play-sound-from-table 0 0 0 1)',
            '(play-sound-from-table 0 0 0 "None")',
            '(play-sound-from-table 0 0 0 (+ 1 2))',
        ):
            with self.subTest(expression=expression):
                self.assertEqual(self.validate_string(expression), [])

    def test_argument_values_in_condition_and_actions(self):
        for expression in (
            '(when-argument (any-of "Alpha 1")'
            ' (has-arrived-delay 0 "<argument>") (protect-ship "<argument>"))',
            '(every-time-argument (any-of 1 2)'
            ' (> <argument> 0) (modify-variable "counter" <argument>))',
            '(when-argument (any-of "Alpha 1") (true)'
            ' (when-argument (any-of "<argument>") (true) (protect-ship "<argument>")))',
        ):
            with self.subTest(expression=expression):
                self.assertEqual(self.validate_string(expression), [])

    def test_argument_requires_an_active_provider(self):
        for expression in (
            '(protect-ship "<argument>")',
            '(when-argument (any-of "<argument>") (true) (do-nothing))',
            '(when (true) (when-argument (any-of "Alpha 1") (true) (do-nothing))'
            ' (protect-ship "<argument>"))',
        ):
            with self.subTest(expression=expression):
                self.assertTrue(any("requires a surrounding" in error for error in self.validate_string(expression)))

    def test_self_target_when_recipient_and_target_share_a_runtime_argument(self):
        self.ctx.ships.add("Beta 1")
        for provider in ('(random-of "Alpha 1" "Beta 1")', '(for-players)', '(any-of "Alpha 1")'):
            for goal in (
                'ai-guard "<argument>" 80', 'ai-chase "<argument>" 80 (true)',
                'ai-form-on-wing "<argument>"', 'ai-ignore "<argument>" 80',
                'ai-undock 80 "<argument>"',
            ):
                with self.subTest(provider=provider, goal=goal):
                    expr = (f'(when-argument {provider} (true) '
                            f'(add-ship-goal "<argument>" ({goal})))')
                    error, = self.validate_string(expr)
                    self.assertIn("Self-targeting", error)
                    self.assertIn(goal.split()[0], error)
                    self.assertEqual(self.validate_string(expr.replace("add-ship-goal", "remove-goal")), [])

    def test_dynamic_wing_self_target_and_unrelated_uses_of_argument(self):
        for goal in ("ai-guard-wing", "ai-chase-wing"):
            expr = ('(every-time-argument (random-of "Alpha" "Beta") (true) '
                    f'(add-wing-goal "<argument>" ({goal} "<argument>" 80)))')
            self.assertIn("Self-targeting", self.validate_string(expr)[0])
        for action in (
            '(add-goal "<argument>" (ai-guard "Alpha 1" 80))',
            '(add-goal "Alpha 1" (ai-chase "<argument>" 80))',
            '(add-goal "<argument>" (ai-waypoints "<argument>" 80))',
            '(add-goal "<argument>" (ai-chase-ship-type "<argument>" 80))',
            '(add-goal "<argument>" (ai-undock 80))',
        ):
            with self.subTest(action=action):
                self.assertEqual(self.validate_string(f'(when-argument (for-players) (true) {action})'), [])

    def test_provider_return_type_has_its_own_slot(self):
        for expression, expected in (
            ('(when (any-of 1) (do-nothing))', "Boolean"),
            ('(when (true) (any-of 1))', "Action/Void"),
            ('(when-argument (true) (true) (do-nothing))', "Flexible Argument"),
            ('(when-argument (any-of (+ 1 2)) (true) (do-nothing))', "requires data"),
        ):
            with self.subTest(expression=expression):
                self.assertTrue(any(expected in error for error in self.validate_string(expression)))

    def test_numeric_and_boolean_text_remains_string_when_quoted(self):
        self.assertEqual(self.validate_string('(ship-change-callsign "42" "Alpha 1")'), [])
        self.assertEqual(self.validate_string('(ship-change-callsign "true" "Alpha 1")'), [])
        expression = '(has-primary-weapon "Alpha 1" "0" "Avenger")'
        self.assertEqual(self.validate_string(expression, SexpReturnType.BOOL), [])
        root, = self.parser.parse_field(expression)
        self.assertTrue(root.children[1].is_quoted)
        self.assertEqual(repr(root), expression)

    def test_number_slots_accept_unquoted_integers(self):
        self.assertEqual(self.validate_string('(set-object-position "Alpha 1" -20 0 +20)'), [])
        for invalid in ("2.5", "nan", "inf", "1e2", '"42"'):
            with self.subTest(invalid=invalid):
                errors = self.validate_string(f'(set-object-position "Alpha 1" 0 {invalid} 0)')
                self.assertTrue(any("Expected Number" in error for error in errors), errors)

    def test_valid_weapon_unlock(self):
        errors = self.validate_string('(allow-weapon "Prometheus")', SexpReturnType.NULL)
        self.assertEqual(errors, [])

    def test_ship_type_uses_object_type_names(self):
        for ship_type in ("Fighter", "fighter", "Fighter/Bomber"):
            self.assertEqual(self.validate_string(f'(is-ship-type "{ship_type}" "Alpha 1")', SexpReturnType.BOOL), [])
        self.assertIn("Invalid Ship Type", self.validate_string(
            '(is-ship-type "GTF Ulysses" "Alpha 1")', SexpReturnType.BOOL
        )[0])

    def test_ship_slot_special_values_are_specific_to_the_slot(self):
        self.ctx.ships.add("Carrier")
        self.ctx.ship_to_class.update({"Carrier": "GTD Orion", "Alpha 1": "GTF Apollo"})
        self.ctx.waypoints["Path1"] = 2
        for template, expected_type, valid, invalid in (
            ('(change-iff "Hostile" "{}")', SexpReturnType.NULL,
             ("Alpha", "Alpha 1", "Friendly"), ("Missing", "<any friendly>", "<none>")),
            ('(weapon-create "{}" "Avenger" 0 0 0)', SexpReturnType.NULL,
             ("<none>", "Alpha 1"), ("Alpha", "Missing", "#Command")),
            ('(set-departure-info "Alpha 1" "Hyperspace" "{}")', SexpReturnType.NULL,
             ("<no anchor>", "Carrier"), ("Alpha 1", "Missing", "<none>")),
            ('(set-camera-target "{}")', SexpReturnType.NULL,
             ("Alpha", "Path1:1", "(1 2.5 3)", "<none>"), ("Missing", "Path1:3", "<any friendly>")),
            ('(distance "Alpha 1" "{}")', SexpReturnType.NUMBER,
             ("<any friendly>", "Path1:1"), ("<any wingman>", "<none>", "Hostile")),
        ):
            for value in valid:
                with self.subTest(template=template, value=value):
                    self.assertEqual(self.validate_string(template.format(value), expected_type), [])
            for value in invalid:
                with self.subTest(template=template, value=value):
                    self.assertTrue(self.validate_string(template.format(value), expected_type))

    def test_non_player_ship_slot_rejects_the_player(self):
        self.ctx.ships.add("Alpha 2")
        self.ctx.player_start_ship = "Alpha 1"
        root, = self.parser.parse_field('(protect-ship "Alpha 1" "Alpha 2" "Missing")')
        player, wingman, missing = root.children
        self.assertIn("is the player ship", self.validator._validate_atom_content(player, OPF_SHIP_NOT_PLAYER)[0])
        self.assertEqual(self.validator._validate_atom_content(wingman, OPF_SHIP_NOT_PLAYER), [])
        self.assertIn("Invalid Ship name", self.validator._validate_atom_content(missing, OPF_SHIP_NOT_PLAYER)[0])

    def test_command_is_a_sender_token(self):
        self.assertEqual(self.validate_string('(send-message "#Command" "High" "Message 1")'), [])
        for expression, expected in (
            ('(protect-ship "#Command")', SexpReturnType.NULL),
            ('(num-ships-in-wing "#Command")', SexpReturnType.NUMBER),
            ('(distance "Alpha 1" "#Command")', SexpReturnType.NUMBER),
            ('(set-arrival-info "Alpha 1" "Near Ship" "#Command" 0 300 0)', SexpReturnType.NULL),
        ):
            with self.subTest(expression=expression):
                self.assertIn("'#Command' is a message sender", self.validate_string(expression, expected)[0])

    def test_dock_points_are_checked_against_the_docker_and_dockee(self):
        self.ctx.ships.add("Transport")
        self.ctx.ship_to_class.update({"Alpha 1": "GTF Apollo", "Transport": "GTT Elysium"})
        goal = '(ai-dock "Transport" "rearming dock" "topside docking" 89)'
        for assignment in ("add-goal", "add-ship-goal", "remove-goal"):
            with self.subTest(assignment=assignment):
                self.assertEqual(self.validate_string(f'({assignment} "Alpha 1" {goal})'), [])
        self.assertEqual(self.validate_string(goal, SexpReturnType.AI_GOAL), [])
        wrong_docker = '(add-ship-goal "Alpha 1" (ai-dock "Transport" "topside docking" "topside docking" 89))'
        self.assertIn("Ship 'Alpha 1'", self.validate_string(wrong_docker)[0])

    def test_add_wing_goal_checks_wing_class(self):
        self.ctx.wing_to_template_class["Alpha"] = "GTD Orion"
        expression = '(add-wing-goal "Alpha" (ai-guard "Alpha 1" 89))'
        self.assertIn("non-fighter/non-bomber ship 'Alpha'", self.validate_string(expression)[0])
        self.assertEqual(self.validator.warnings, [])

    def test_authored_names_take_precedence_over_runtime_token_syntax(self):
        self.ctx.ship_to_team["Alpha 1"] = "Friendly"
        for name in ("@Escort", "&&Escort", "&Escort&", "<any friendly>", "<none>"):
            with self.subTest(name=name):
                self.ctx.ships.add(name)
                self.ctx.ship_to_class[name] = "GTC Fenris"
                self.ctx.ship_to_team[name] = "Hostile"
                for expr in (
                    f'(add-goal "{name}" (ai-guard "Alpha 1" 80))',
                    f'(when-argument (any-of "{name}") (true) '
                    '(add-ship-goal "<argument>" (ai-guard "Alpha 1" 80)))',
                ):
                    errors = self.validate_string(expr)
                    self.assertTrue(any("GTC Fenris" in e for e in errors), errors)
                guard = f'(add-goal "Alpha 1" (ai-guard "{name}" 80))'
                self.assertIn("IFF Logic error", self.validate_string(guard)[0])
                self.assertEqual(self.validate_string(f'(when (true) (change-iff "Friendly" "{name}") {guard})'), [])
                chase = f'(add-goal "{name}" (ai-chase "{name}" 80))'
                self.assertIn("Self-targeting", self.validate_string(chase)[0])
                self.ctx.wing_members["Alpha"] = {name}
                formation = f'(add-wing-goal "Alpha" (ai-form-on-wing "{name}"))'
                self.assertIn("itself", self.validate_string(formation)[0])

    def test_special_wing_and_waypoint_names_keep_their_checks(self):
        self.ctx.wings.add("&Cargo&")
        self.ctx.wing_to_template_class["&Cargo&"] = "GTT Elysium"
        guard = '(add-wing-goal "&Cargo&" (ai-guard "Alpha 1" 80))'
        self.assertIn("GTT Elysium", self.validate_string(guard)[0])
        self.ctx.waypoints["@Route"] = 0
        route = '(add-goal "Alpha 1" (ai-waypoints "@Route" 80))'
        self.assertIn("empty path", self.validate_string(route)[0])

    def test_self_targeting_and_guard_exceptions(self):
        self.ctx.ships.add("Beta 1")
        self.ctx.wing_members["Alpha"] = {"Alpha 1"}
        self.validator.current_subject = "Alpha"
        for op in ("ai-stay-near-ship", "ai-fly-to-ship", "ai-evade-ship", "ai-ignore", "ai-ignore-new"):
            with self.subTest(op=op):
                self.assertIn("itself", self.validate_string(f'(goals ({op} "Alpha 1" 80))')[0])
                self.assertEqual(self.validate_string(f'(goals ({op} "Beta 1" 80))'), [])
                self.assertEqual(self.validate_string(f'(add-wing-goal "Alpha" ({op} "Alpha 1" 80))'), [])
                self.assertIn("Alpha 1", self.validator.warnings[0])
                self.assertIn("itself", self.validate_string(f'(add-goal "Alpha 1" ({op} "Alpha 1" 80))')[0])
        # FSO deliberately skips the member being guarded.
        self.assertEqual(self.validate_string('(goals (ai-guard "Alpha 1" 80))'), [])
        self.assertEqual(self.validator.warnings, [])
        for op in ("ai-guard", "ai-chase"):
            self.assertIn("Self-targeting", self.validate_string(f'(add-goal "Alpha 1" ({op} "Alpha 1" 80))')[0])
            self.assertEqual(self.validate_string(f'(remove-goal "Alpha 1" ({op} "Alpha 1" 80))'), [])

    def test_order_target_position_and_non_targets(self):
        self.ctx.ships.add("Beta 1")
        self.ctx.ship_to_class["Alpha 1"] = "GTT Hunter"
        for goal in ('(ai-undock 89 "Alpha 1")', '(ai-stay-still "Alpha 1" 89)',
                     '(ai-dock "Alpha 1" "left dock" "right dock" 89)', '(ai-rearm-repair "Alpha 1" 89)'):
            with self.subTest(goal=goal):
                self.assertIn("itself", self.validate_string(f'(add-goal "Alpha 1" {goal})')[0])
                other = goal.replace("Alpha 1", "Beta 1")
                self.assertEqual(self.validate_string(f'(add-goal "Alpha 1" {other})'), [])
        self.assertEqual(self.validate_string('(add-goal "Alpha 1" (ai-undock 89))'), [])
        self.ctx.ships.add("Fighter")
        self.assertEqual(self.validate_string('(add-goal "Fighter" (ai-chase-ship-type "Fighter" 89))'), [])

    def test_same_team_attack_flag_and_remove_goal(self):
        self.ctx.ships.add("Beta 1")
        self.ctx.wings.add("Beta")
        for team in ("Friendly", "Hostile", "Unknown"):
            self.ctx.ship_to_team.update({"Alpha 1": team, "Beta 1": team})
            self.ctx.wing_to_team["Beta"] = team
            for args in ('ai-chase "Beta 1"', 'ai-chase-wing "Beta"', 'ai-disable-ship "Beta 1"',
                         'ai-disarm-ship-tactical "Beta 1"', 'ai-destroy-subsystem "Beta 1" "engines"'):
                with self.subTest(team=team, goal=args):
                    for flag in ("", " (false) (true)", " 0", " (not (true))", " (has-time-elapsed 10)"):
                        expr = f'(add-goal "Alpha 1" ({args} 60{flag}))'
                        self.assertIn("own team", self.validate_string(expr)[0])
                    for flag in ("(true)", "1"):
                        self.assertEqual(self.validate_string(f'(add-goal "Alpha 1" ({args} 60 {flag}))'), [])
                    self.assertEqual(self.validate_string(f'(remove-goal "Alpha 1" ({args} 60))'), [])

    def test_opposing_and_friendly_targets(self):
        self.ctx.ships.add("Beta 1")
        self.ctx.wings.add("Beta")
        for team, other in (("Friendly", "Hostile"), ("Hostile", "Friendly")):
            self.ctx.wing_to_team.update({"Alpha": team, "Beta": other})
            self.ctx.ship_to_team.update({"Alpha 1": team, "Beta 1": other})
            self.assertEqual(self.validate_string('(add-goal "Alpha" (ai-chase "Beta" 80))'), [])
            for assignment, goal in (('add-ship-goal "Alpha 1"', 'ai-guard "Beta 1"'),
                                     ('add-wing-goal "Alpha"', 'ai-guard-wing "Beta"'),
                                     ('add-goal "Alpha"', 'ai-guard "Beta 1"')):
                with self.subTest(team=team, goal=goal):
                    error, = self.validate_string(f'({assignment} ({goal} 80))')
                    self.assertIn("IFF Logic error", error)
                    for detail in ("Alpha", "Beta", team, other):
                        self.assertIn(detail, error)
                    self.assertEqual(self.validator.warnings, [])
            self.assertEqual(self.validate_string('(remove-goal "Alpha" (ai-guard-wing "Beta" 80))'), [])
            self.ctx.wing_to_team["Beta"] = team
            self.assertEqual(self.validate_string('(add-goal "Alpha" (ai-guard-wing "Beta" 80))'), [])
            self.assertEqual(self.validator.warnings, [])

    def test_fred_only_class_restrictions_and_valid_orders(self):
        self.ctx.ships.add("Escort")
        self.ctx.wings.add("Beta")
        for goal, discouraged, standard in (
            ('ai-rearm-repair "Alpha 1" 80', "GTF Apollo", "GTS Centaur"),
            ('ai-keep-safe-distance 80', "GTD Orion", "GTS Centaur"),
            ('ai-undock 80', "GTF Apollo", "GTT Elysium"),
            ('ai-chase "Alpha 1" 80', "GTS Centaur", "GTD Orion"),
            ('ai-stay-near-ship "Alpha 1" 80', "Terran NavBuoy", "GTC Fenris"),
        ):
            with self.subTest(goal=goal):
                expr = f'(add-goal "Escort" ({goal}))'
                self.ctx.ship_to_class["Escort"] = discouraged
                self.assertEqual(self.validate_string(expr), [])
                self.assertIn(discouraged, self.validator.warnings[0])
                self.assertEqual(self.validate_string(expr.replace("add-goal", "remove-goal")), [])
                self.assertEqual(self.validator.warnings, [])
                self.ctx.ship_to_class["Escort"] = standard
                self.assertEqual(self.validate_string(expr), [])
                self.assertEqual(self.validator.warnings, [])

    def test_waypoint_start_index_and_initial_goal_limit(self):
        self.ctx.waypoints.update({"Patrol": 2, "Empty": 0})
        for op in ("ai-waypoints", "ai-waypoints-once"):
            for start in ("0", "3", "1", "2", "(+ 1 1)"):
                with self.subTest(op=op, start=start):
                    expr = f'(goals ({op} "Patrol" 80 (false) {start} (true)))'
                    self.assertEqual(self.validate_string(expr), [])
                    self.assertEqual(bool(self.validator.warnings), start in ("0", "3"))
            self.assertIn("empty path", self.validate_string(f'(goals ({op} "Empty" 80))')[0])
        for count in (5, 6):
            self.assertEqual(self.validate_string("(goals " + "(ai-chase-any 80)" * count + ")"), [])
            self.assertEqual(bool(self.validator.warnings), count == 6)

    def test_partial_message_groups_are_not_silently_dropped(self):
        fields = ['"#Command"', '"High"', '"Message 1"', '(+ 100 200)']
        for op, prefix in (("send-message-list", ""), ("send-message-chain", '"Event 1"')):
            first = f"({op} {prefix} {' '.join(fields)}"
            for count in range(5):
                with self.subTest(op=op, count=count):
                    errors = self.validate_string(f"{first} {' '.join(fields[:count])})")
                    if count in (0, 4):
                        self.assertEqual(errors, [])
                    else:
                        self.assertEqual(len(errors), 1)
                        self.assertIn("incomplete argument group 2", errors[0])
                        self.assertIn("delay in milliseconds", errors[0])
                        self.assertIn("argument 6" if prefix else "argument 5", errors[0])

    def test_numeric_fallbacks_are_advisory_only(self):
        for expression, expected in (
            ("(/ 12 3 0)", "zero divisor at argument 3"),
            ("(mod 12 -0)", "zero divisor at argument 2"),
            ("(rand 5 1)", "returns 5"),
            ("(rand-multiple 1 -2)", "returns 1"),
            ("(functional-switch 2 11 22)", "returns zero"),
            ("(switch -1 (do-nothing))", "takes no action"),
            ('(subsys-set-random "Alpha 1" 101 120)', "skips the action"),
            ('(set-wing-formation "Default" 0 "Alpha")', "100 percent"),
        ):
            with self.subTest(expression=expression):
                self.assertEqual(self.validate_string(expression, SexpReturnType.AMBIGUOUS), [])
                self.assertIn(expected, self.validator.warnings[0])

    def test_numeric_checks_allow_valid_bounds_dynamic_values_and_nan_handlers(self):
        for expression in (
            "(/ 0 1)", "(mod 0 2)", "(/ 1 (rand 0 2))", "(is-nan (/ 1 0))",
            "(nan-to-number (mod 1 0))", "(rand 1 1)", "(rand-multiple -1 1 0)",
            "(functional-switch 1 10 20)", "(switch 0 (do-nothing))",
            '(subsys-set-random "Alpha 1" 0 100)', '(set-wing-formation "Default" 100 "Alpha")',
        ):
            with self.subTest(expression=expression):
                self.assertEqual(self.validate_string(expression, SexpReturnType.AMBIGUOUS), [])
                self.assertEqual(self.validator.warnings, [])

    def test_variadic_operators_require_complete_pairs_after_fixed_arguments(self):
        for op, fixed, key, value in (
            ("set-sound-environment", '"Cave"', '"Volume"', "100"),
            ("update-sound-environment", "", '"Volume"', "100"),
            ("set-explosion-option", '"Alpha 1"', '"Damage"', "0"),
            ("tech-add-intel-xstr", "", '"Entry"', "-1"),
            ("tech-remove-intel-xstr", "", '"Entry"', "-1"),
            ("add-to-map", '"Map"', '"Key"', '"Value"'),
        ):
            with self.subTest(op=op):
                partial = f"({op} {fixed} {key} {value} {key}"
                self.assertIn("incomplete argument group 2", self.validate_string(partial + ")")[0])
                self.assertEqual(self.validate_string(f"{partial} {value})"), [])
        self.assertEqual(self.validate_string('(set-sound-environment "Cave")'), [])
        self.assertEqual(self.validate_string('(send-random-message "#Command" "Normal" "Message 1")'), [])

    def test_known_class_without_model_entries_rejects_named_parts(self):
        self.ctx.ships.add("Buoy")
        self.ctx.ship_to_class.update({"Buoy": "Terran NavBuoy", "Alpha 1": "GTF Apollo"})
        expression = '(is-subsystem-destroyed-delay "Buoy" "navigation" 0)'
        self.assertIn("does not have a subsystem", self.validate_string(expression, SexpReturnType.BOOL)[0])
        expression = '(add-ship-goal "Buoy" (ai-dock "Alpha 1" "rearming dock" "rearming dock" 89))'
        self.assertIn("does not have a dockpoint", self.validate_string(expression)[0])

    def test_valid_subsystem(self):
        errors = self.validate_string('(when (is-subsystem-destroyed-delay "Alpha 1" "navigation" 0) (do-nothing))', SexpReturnType.NULL)
        self.assertEqual(errors, [])

    def test_invalid_weapon_name(self):
        errors = self.validate_string('(allow-weapon "SuperMegaLaser")', SexpReturnType.NULL)
        self.assertTrue(any("Invalid Weapon" in e for e in errors), f"Expected Invalid Weapon error, got: {errors}")

    def test_invalid_subsystem_name(self):
        errors = self.validate_string('(when (is-subsystem-destroyed-delay "Alpha 1" "flux_capacitor" 0) (do-nothing))', SexpReturnType.NULL)
        self.assertTrue(any("Invalid Subsystem" in e for e in errors), f"Expected Invalid Subsystem error, got: {errors}")

    def test_invalid_ship_class(self):
        errors = self.validate_string('(allow-ship "StarDestroyer")', SexpReturnType.NULL)
        self.assertTrue(any("Invalid Ship Class" in e for e in errors))

    def test_invalid_iff(self):
        errors = self.validate_string('(change-iff "Borg" "Alpha 1")', SexpReturnType.NULL)
        self.assertTrue(any("Invalid Team" in e for e in errors))

    def test_invalid_ship_name(self):
        errors = self.validate_string('(is-destroyed-delay 0 "NonExistentShip")', SexpReturnType.BOOL)
        # Note: Depending on OPF type (SHIP vs SHIP_WING), error might differ
        self.assertTrue(
            any("Invalid Ship name" in e for e in errors) or 
            any("Invalid Ship/Wing name" in e for e in errors), 
            f"Errors: {errors}"
        )

    def test_valid_ship_flag(self):
        errors = self.validate_string('(alter-ship-flag "cargo-known" (true) (true) "Alpha 1")', SexpReturnType.NULL)
        self.assertEqual(errors, [])

    def test_invalid_ship_flag(self):
        errors = self.validate_string('(alter-ship-flag "invalid-flag" (true) (true) "Alpha 1")', SexpReturnType.NULL)
        self.assertTrue(any("Invalid Ship Flag" in e for e in errors))

    def test_runtime_flags_are_available_to_sexps(self):
        ship = '(alter-ship-flag "glowmaps-disabled" (true) (true) "Alpha 1")'
        wing = '(alter-wing-flag "waypoints-no-formation" (true) "Alpha")'
        self.assertEqual(self.validate_string(ship), [])
        self.assertEqual(self.validate_string(wing), [])

    def test_valid_music(self):
        errors = self.validate_string('(change-soundtrack "1: Genesis")', SexpReturnType.NULL)
        self.assertEqual(errors, [])

    def test_invalid_music(self):
        errors = self.validate_string('(change-soundtrack "Invalid Track")', SexpReturnType.NULL)
        self.assertTrue(any("Invalid Soundtrack Name" in e for e in errors))

    # --- New Tests for Wildcards and Special Tokens ---

    def test_who_from_valid_ship(self):
        # send-message arg 0 is WHO_FROM
        # (send-message "Alpha 1" "High" "Message 1")
        errors = self.validate_string('(send-message "Alpha 1" "High" "Message 1")', SexpReturnType.NULL)
        self.assertEqual(errors, [])

    def test_who_from_valid_wing(self):
        errors = self.validate_string('(send-message "Alpha" "High" "Message 1")', SexpReturnType.NULL)
        self.assertEqual(errors, [])

    def test_who_from_valid_special(self):
        errors = self.validate_string('(send-message "#Command" "High" "Message 1")', SexpReturnType.NULL)
        self.assertEqual(errors, [])
        errors = self.validate_string('(send-message "<any wingman>" "High" "Message 1")', SexpReturnType.NULL)
        self.assertEqual(errors, [])

    def test_who_from_invalid_special(self):
        errors = self.validate_string('(send-message "#InvalidSource" "High" "Message 1")', SexpReturnType.NULL)
        self.assertTrue(
            any("Invalid Message Sender" in e for e in errors) or
            any("Invalid Special Message Sender" in e for e in errors),
            f"Errors: {errors}"
        )
        
        errors = self.validate_string('(send-message "<any nobody>" "High" "Message 1")', SexpReturnType.NULL)
        self.assertTrue(
            any("Invalid Message Sender" in e for e in errors) or
            any("Invalid Special Message Sender" in e for e in errors),
            f"Errors: {errors}"
        )

    def test_who_from_invalid_generic(self):
        errors = self.validate_string('(send-message "RandomString" "High" "Message 1")', SexpReturnType.NULL)
        self.assertTrue(any("Invalid Message Sender" in e for e in errors), f"Errors: {errors}")

    def test_ship_invalid_wildcard(self):
        # ai-chase returns SexpReturnType.AI_GOAL
        errors = self.validate_string('(ai-chase "<any friendly>" 0)', SexpReturnType.AI_GOAL)
        self.assertEqual(errors, [])

        errors = self.validate_string('(ai-chase "<invalid>" 0)', SexpReturnType.AI_GOAL)
        self.assertTrue(any("Invalid Ship" in e for e in errors) or any("Invalid Wing" in e for e in errors) or any("Invalid Ship/Wing" in e for e in errors), f"Got: {errors}")

    # --- Tests for Points and Waypoints (OPF_POINT, OPF_SHIP_POINT) ---

    def test_valid_point_waypoint(self):
        self.ctx.waypoints["Path1"] = 3
        # ai-waypoints uses OPF_WAYPOINT_PATH
        errors = self.validate_string('(ai-waypoints "Path1" 89)', SexpReturnType.AI_GOAL)
        self.assertEqual(errors, [])

    def test_valid_point_specific(self):
        self.ctx.waypoints["Path1"] = 3
        # distance can use OPF_SHIP_WING_POINT
        errors = self.validate_string('(distance "Alpha 1" "Path1:1")', SexpReturnType.NUMBER)
        self.assertEqual(errors, [])

    def test_invalid_point_bounds(self):
        self.ctx.waypoints["Path1"] = 3
        
        # Point out of bounds
        errors = self.validate_string('(distance "Alpha 1" "Path1:4")', SexpReturnType.NUMBER)
        self.assertEqual(len(errors), 1)
        self.assertIn("out of bounds for path 'Path1' (has 3 points)", errors[0])
        
        # Invalid index type
        errors = self.validate_string('(distance "Alpha 1" "Path1:abc")', SexpReturnType.NUMBER)
        self.assertEqual(len(errors), 1)
        self.assertIn("Must be an integer", errors[0])
        
        # Invalid path name
        errors = self.validate_string('(distance "Alpha 1" "Path99:1")', SexpReturnType.NUMBER)
        self.assertEqual(len(errors), 1)
        self.assertIn("Invalid waypoint path: 'Path99'", errors[0])

    def test_invalid_point(self):
        # distance can use OPF_SHIP_WING_POINT
        errors = self.validate_string('(distance "Alpha 1" "NonExistentPath:1")', SexpReturnType.NUMBER)
        self.assertTrue(
            any("Invalid Ship/Wing/Point" in e for e in errors) or
            any("Invalid waypoint path" in e for e in errors),
            f"Errors: {errors}"
        )

    def test_valid_ship_point(self):
        self.ctx.waypoints["Path1"] = 3
        # is-facing arg 1 uses OPF_SHIP_POINT
        # (is-facing "Alpha 1" "Path1:1" 0)
        errors = self.validate_string('(is-facing "Alpha 1" "Path1:1" 0)', SexpReturnType.BOOL)
        self.assertEqual(errors, [])
        errors = self.validate_string('(is-facing "Alpha 1" "Alpha 1" 0)', SexpReturnType.BOOL)
        self.assertEqual(errors, [])

    def test_invalid_ship_point(self):
        # is-facing arg 1 uses OPF_SHIP_POINT
        errors = self.validate_string('(is-facing "Alpha 1" "InvalidTarget" 0)', SexpReturnType.BOOL)
        self.assertTrue(any("Invalid Ship/Point" in e for e in errors))

    # --- Tests for Player Orders and AI Goals Applicability ---

    def test_valid_player_order(self):
        errors = self.validate_string('(set-player-orders "Alpha 1" (true) "Attack Target")', SexpReturnType.NULL)
        self.assertEqual(errors, [])

    def test_invalid_player_order(self):
        errors = self.validate_string('(set-player-orders "Alpha 1" (true) "Do a barrel roll")', SexpReturnType.NULL)
        self.assertTrue(any("Invalid Player AI Order" in e for e in errors), f"Got: {errors}")

    def test_fighter_bomber_only_goals_on_large_and_utility_ships(self):
        self.ctx.ships.add("Escort")
        self.ctx.ship_to_class["Alpha 1"] = "GTF Ulysses"
        goals = (
            'ai-guard "Alpha 1" 89', 'ai-guard-wing "Alpha" 89',
            'ai-chase-wing "Alpha" 89', 'ai-chase-any 89',
            'ai-chase-ship-type "Fighter" 89', 'ai-chase-ship-class "GTF Ulysses" 89',
            'ai-disable-ship "Alpha 1" 89', 'ai-disable-ship-tactical "Alpha 1" 89',
            'ai-disarm-ship "Alpha 1" 89', 'ai-disarm-ship-tactical "Alpha 1" 89',
            'ai-destroy-subsystem "Alpha 1" "engines" 89', 'ai-evade-ship "Alpha 1" 89',
            'ai-ignore "Alpha 1" 89', 'ai-ignore-new "Alpha 1" 89',
            'ai-fly-to-ship "Alpha 1" 89', 'ai-form-on-wing "Alpha 1"',
        )
        for goal in goals:
            order = f'(add-ship-goal "Escort" ({goal}))'
            for ship_class in ("GTD Orion", "GTC Fenris", "GTT Elysium", "GTS Centaur", "Terran NavBuoy"):
                with self.subTest(goal=goal, ship_class=ship_class):
                    self.ctx.ship_to_class["Escort"] = ship_class
                    error, = self.validate_string(order)
                    self.assertIn("invalid for non-fighter/non-bomber ship 'Escort'", error)
                    self.assertIn(ship_class, error)
                    self.assertIn(goal.split()[0], error)
                    self.assertEqual(self.validator.warnings, [])
                    self.assertEqual(self.validate_string(f'(remove-goal "Escort" ({goal}))'), [])
            for ship_class in ("GTF Ulysses", "GTB Medusa"):
                with self.subTest(goal=goal, ship_class=ship_class):
                    self.ctx.ship_to_class["Escort"] = ship_class
                    self.assertEqual(self.validate_string(order), [])
                    self.assertEqual(self.validator.warnings, [])

    def test_fighter_bomber_only_goals_on_fighter(self):
        self.ctx.ship_to_class["Ulysses 1"] = "GTF Ulysses"
        self.ctx.ships.add("Ulysses 1")
        self.ctx.ships.add("Beta 1")
        errors = self.validate_string('(add-goal "Ulysses 1" ( ai-guard "Beta 1" 89 ))', SexpReturnType.NULL)
        self.assertEqual(errors, [])
        self.assertEqual(self.validator.warnings, [])

    def test_large_ship_orders_and_fighter_escort_remain_valid(self):
        self.ctx.ships.add("Transport")
        self.ctx.ship_to_class.update({"Transport": "GTT Elysium", "Alpha 1": "GTF Apollo"})
        self.ctx.waypoints["Convoy"] = 2
        for goal in (
            'ai-chase "Alpha 1" 80', 'ai-dock "Alpha 1" "topside docking" "rearming dock" 80',
            'ai-undock 80', 'ai-warp-out 80', 'ai-stay-near-ship "Alpha 1" 80',
            'ai-stay-still "Alpha 1" 80', 'ai-play-dead 80',
            'ai-waypoints "Convoy" 80', 'ai-waypoints-once "Convoy" 80',
        ):
            with self.subTest(goal=goal):
                self.assertEqual(self.validate_string(f'(add-goal "Transport" ({goal}))'), [])
                self.assertEqual(self.validator.warnings, [])
        self.assertEqual(self.validate_string('(add-goal "Alpha 1" (ai-guard "Transport" 80))'), [])

    # --- Tests for OPF_POSITIVE semantics (non-negative, not strictly positive) ---

    def test_opf_positive_zero_is_valid(self):
        """
        FSO OPF_POSITIVE means 'positive or zero' (non-negative).
        Literal 0 must be accepted wherever OPF_POSITIVE is expected.
        has-time-elapsed takes one OPF_POSITIVE argument.
        """
        errors = self.validate_string('(has-time-elapsed 0)', SexpReturnType.BOOL)
        positive_errors = [e for e in errors if "non-negative" in e or "must be positive" in e]
        self.assertFalse(positive_errors, f"0 should be valid for OPF_POSITIVE, got: {positive_errors}")

    def test_opf_positive_positive_integer_is_valid(self):
        """A normal positive integer must be accepted for OPF_POSITIVE."""
        errors = self.validate_string('(has-time-elapsed 30)', SexpReturnType.BOOL)
        positive_errors = [e for e in errors if "non-negative" in e or "must be positive" in e]
        self.assertFalse(positive_errors, f"30 should be valid for OPF_POSITIVE, got: {positive_errors}")

    def test_opf_positive_negative_is_invalid(self):
        """
        A negative number must be rejected for OPF_POSITIVE.
        The error message must mention 'non-negative' (positive or zero), not just 'positive'.
        """
        errors = self.validate_string('(has-time-elapsed -1)', SexpReturnType.BOOL)
        positive_errors = [e for e in errors if "non-negative" in e or "must be positive" in e]
        self.assertTrue(positive_errors,
                        f"Expected a non-negative error for -1 in OPF_POSITIVE slot, got: {errors}")
        # Confirm the new wording is used, not the old 'must be positive'
        self.assertTrue(
            any("non-negative" in e for e in positive_errors),
            f"Error message should contain 'non-negative', got: {positive_errors}",
        )

    # --- Tests for malformed parenthesis detection ---

    def test_extra_closing_paren_top_level(self):
        """An extra ')' after a well-formed expression must raise SyntaxError."""
        with self.assertRaises(SyntaxError):
            self.parser.parse('(when (true) (do-nothing)))')

    def test_leading_closing_paren(self):
        """A bare ')' before any opening expression must raise SyntaxError."""
        with self.assertRaises(SyntaxError):
            self.parser.parse(')(when (true) (do-nothing))')

    def test_extra_closing_paren_between_expressions(self):
        """A stray ')' between two otherwise valid expressions must raise SyntaxError."""
        with self.assertRaises(SyntaxError):
            self.parser.parse('(when (true) (do-nothing))) (do-nothing)')

    def test_balanced_parens_do_not_raise(self):
        """Correctly balanced expressions must not raise."""
        # Should not raise; just verifying symmetry with the error cases above.
        result = self.parser.parse('(when (true) (do-nothing))')
        self.assertTrue(result)

# =============================================================================
# Tests for validate_mission diagnostic label naming (FSIF field names)
# =============================================================================

import logging
from types import SimpleNamespace
from FSIF_to_FS2_Converter.Advanced_SEXP_Validator.advanced_sexp_validator import validate_mission, SexpReturnType as _SRT


def _make_ship(name, arrival_cue=None, departure_cue=None,
               initial_orders=None, ship_class="GTF Ulysses", team="Friendly"):
    """Build a minimal ship-like namespace for validate_mission tests."""
    s = SimpleNamespace()
    s.name = name
    s.ship_class = ship_class
    s.team = team
    s.arrival_cue = arrival_cue
    s.departure_cue = departure_cue
    s.initial_orders = initial_orders
    return s


def _make_wing(name, arrival_cue=None, departure_cue=None,
               initial_orders=None, ship_class="GTF Ulysses", team="Friendly"):
    """Build a minimal wing-like namespace for validate_mission tests."""
    ship = _make_ship(f"{name} 1", ship_class=ship_class, team=team)
    w = SimpleNamespace()
    w.name = name
    w.arrival_cue = arrival_cue
    w.departure_cue = departure_cue
    w.initial_orders = initial_orders
    w.ships = [ship]
    return w


def _make_minimal_mission(ships=None, wings=None):
    """Build a minimal Mission-like namespace with the attrs validate_mission needs."""
    m = SimpleNamespace()
    m.ships = ships or []
    m.wings = wings or []
    m.events = []
    m.goals = []
    m.messages = []
    m.waypoints = {}
    m.jump_nodes = []
    m.debriefing = SimpleNamespace(stages=[])
    return m


class TestFormationOrders(unittest.TestCase):
    def setUp(self):
        self.alpha = _make_wing("Alpha")
        self.alpha.ships.extend(_make_ship(f"Alpha {i}") for i in range(2, 5))
        beta = _make_wing("Beta")
        self.mission = _make_minimal_mission(self.alpha.ships + beta.ships, [self.alpha, beta])
        self.mission.player_setup = SimpleNamespace(start_ship="Alpha 1")

    def check_conflict(self, field, recipient, member):
        with self.assertLogs(validate_mission.__module__, level="ERROR") as logs:
            self.assertFalse(validate_mission(self.mission))
        report = "\n".join(logs.output)
        for detail in (field, "ai-form-on-wing", recipient, member, "itself", "Assign"):
            self.assertIn(detail, report)
        self.assertNotIn("[CRASH]", report)

    def test_wing_initial_orders_use_actual_members_including_non_player(self):
        for member in ("Alpha 1", "Flight lead"):
            with self.subTest(member=member):
                self.alpha.ships[1].name = "Flight lead"
                self.alpha.initial_orders = f'(goals (ai-chase-any 20) (ai-form-on-wing "{member}"))'
                self.check_conflict("Wing 'Alpha' initial_orders", "Alpha", member)

    def test_ship_initial_order(self):
        self.alpha.ships[0].initial_orders = '(goals (ai-form-on-wing "Alpha 1"))'
        self.check_conflict("Ship 'Alpha 1' initial_orders", "Alpha 1", "Alpha 1")

    def test_event_assignments(self):
        for op, recipient in (("add-goal", "Alpha"), ("add-wing-goal", "Alpha"),
                              ("add-goal", "Alpha 1"), ("add-ship-goal", "Alpha 1")):
            with self.subTest(op=op, recipient=recipient):
                self.mission.events = [SimpleNamespace(
                    name="Regroup",
                    formula=f'(when (true) ({op} "{recipient}" (ai-form-on-wing "Alpha 1" 70)))',
                )]
                self.check_conflict("Event 'Regroup' formula", recipient, "Alpha 1")

    def test_other_members_other_wing_and_similar_name(self):
        self.mission.ships.append(_make_ship("Alpha 10"))
        self.alpha.initial_orders = '(goals (ai-form-on-wing "Alpha 10"))'
        self.mission.wings[1].initial_orders = '(goals (ai-form-on-wing "Alpha 1"))'
        orders = " ".join(f'(add-ship-goal "Alpha {i}" (ai-form-on-wing "Alpha 1"))'
                          for i in range(2, 5))
        self.mission.events = [SimpleNamespace(name="Form up", formula=f"(when (true) {orders})")]
        self.assertTrue(validate_mission(self.mission))

    def test_every_possible_formation_choice_conflicts(self):
        for choices, order, recipient in (
            ('"Alpha 1" "Alpha 2"', 'add-wing-goal "Alpha" (ai-form-on-wing "<argument>")', "Alpha"),
            ('"Alpha 1" "Beta 1"', 'add-ship-goal "<argument>" (ai-form-on-wing "<argument>")', "Beta 1"),
            ('"Alpha 1" "Alpha"', 'add-goal "<argument>" (ai-form-on-wing "Alpha 1")', "Alpha"),
        ):
            with self.subTest(order=order):
                self.mission.events = [SimpleNamespace(
                    name="Regroup",
                    formula=f'(when-argument (random-of {choices}) (true) ({order}))',
                )]
                self.check_conflict("Event 'Regroup' formula", recipient, "Alpha 1")

    def test_removal_and_unresolved_values_do_not_imply_assignment(self):
        for formula in (
            '(when (true) (remove-goal "Alpha" (ai-form-on-wing "Alpha 1")))',
            '(when (true) (remove-goal "Alpha 1" (ai-form-on-wing "Alpha 1")))',
            '(when-argument (random-of "Alpha 1" "Beta 1") (true) '
            '(add-goal "Alpha" (ai-form-on-wing "<argument>")))',
            '(when-argument (random-of "Alpha" "Beta") (true) '
            '(add-wing-goal "<argument>" (ai-form-on-wing "Alpha 1")))',
            '(when-argument (random-of "Alpha 1" "Alpha 2") (true) '
            '(remove-goal "Alpha" (ai-form-on-wing "<argument>")))',
            '(when-argument (random-of "Alpha 2" "Alpha 3") (true) '
            '(add-ship-goal "<argument>" (ai-form-on-wing "Alpha 1")))',
            '(when-argument (for-players) (true) (add-goal "Alpha" (ai-form-on-wing "<argument>")))',
        ):
            with self.subTest(formula=formula):
                self.mission.events = [SimpleNamespace(name="Orders", formula=formula)]
                self.assertTrue(validate_mission(self.mission))

    def test_event_changes_team_before_attack(self):
        self.mission.events = [SimpleNamespace(name="Switch", formula="""
            (when (true)
                (change-iff "Hostile" "Alpha")
                (add-goal "Beta" (ai-chase "Alpha 2" 80)))""")]
        self.assertTrue(validate_mission(self.mission))
        self.mission.events[0].formula = '(when (true) (add-goal "Beta" (ai-chase "Alpha 2" 80)))'
        self.assertFalse(validate_mission(self.mission))

    def test_change_iff_does_not_exempt_initial_orders(self):
        self.mission.events = [SimpleNamespace(
            name="Later", formula='(when (has-time-elapsed 10) (change-iff "Hostile" "Beta"))',
        )]
        self.alpha.initial_orders = '(goals (ai-chase "Beta 1" 80))'
        self.assertFalse(validate_mission(self.mission))
        self.mission.wings[1].ships[0].team = "Hostile"
        self.alpha.initial_orders = '(goals (ai-guard-wing "Beta" 80))'
        self.assertFalse(validate_mission(self.mission))

    def test_only_preceding_team_changes_in_the_action_sequence_apply(self):
        attack = '(add-goal "Beta" (ai-chase "Alpha 1" 80))'
        guard = '(add-goal "Beta" (ai-guard "Alpha 1" 80))'
        switch = '(change-iff "Hostile" "Alpha")'
        for actions, expected in (
            (f"{attack} {switch}", False),
            (f"{switch} {attack}", True),
            (f"{switch} {guard}", False),
            (f'{switch} (change-iff "Friendly" "Alpha 1") {attack}', False),
            (f'(change-iff "Friendly" "Alpha 1") {attack}', False),
            (f'(change-iff "Hostile" "Friendly") {attack}', False),
            (f'(when (true) {switch}) {attack}', False),
            (f'{switch} (when (true) {attack})', True),
            (f'(change-iff "Hostile" "Alpha 1") (add-goal "Alpha" (ai-chase "Beta 1" 80))', False),
            (f'(change-iff "Hostile" "Alpha 1") (add-goal "Alpha" (ai-guard "Beta 1" 80))', False),
        ):
            with self.subTest(actions=actions):
                self.mission.events = [SimpleNamespace(name="Orders", formula=f"(when (true) {actions})")]
                self.assertEqual(validate_mission(self.mission), expected)

        self.mission.events = [
            SimpleNamespace(name="Other", formula=f"(when (true) {switch})"),
            SimpleNamespace(name="Orders", formula=f"(when (true) {attack})"),
        ]
        self.assertFalse(validate_mission(self.mission))
        self.mission.events.reverse()
        self.assertFalse(validate_mission(self.mission))

    def test_restricted_orders_always_use_authored_ship_and_wing_classes(self):
        ship = self.mission.wings[1].ships[0]
        ship.ship_class = "GTC Fenris"
        change = '(change-ship-class "GTF Apollo" "Beta 1")'
        guard = '(ai-guard "Alpha 1" 89)'
        self.mission.events = [SimpleNamespace(name="Switch", formula=f'(when (true) {change})')]
        ship.initial_orders = f'(goals {guard})'
        self.assertFalse(validate_mission(self.mission))
        ship.initial_orders = None
        for assignment in (
            f'(add-goal "Beta 1" {guard})',
            '(add-ship-goal "Beta 1" (ai-form-on-wing "Alpha 1"))',
            f'(add-wing-goal "Beta" {guard})',
        ):
            for actions in (f"{change} {assignment}", f"{assignment} {change}"):
                with self.subTest(actions=actions):
                    self.mission.events[0].formula = f"(when (true) {actions})"
                    with self.assertLogs(validate_mission.__module__, level="ERROR") as logs:
                        self.assertFalse(validate_mission(self.mission))
                    self.assertIn("class GTC Fenris", "\n".join(logs.output))

        ship.ship_class = "GTF Apollo"
        self.mission.events[0].formula = f'''(when (true)
            (change-ship-class "GTD Orion" "Beta 1")
            (add-goal "Beta 1" {guard}))'''
        self.assertTrue(validate_mission(self.mission))


class TestValidateMissionDiagnosticLabels(unittest.TestCase):
    """
    Verify that validate_mission() emits FSIF field names in its diagnostics,
    not the old FSO/FS2 labels (Arrival Cue, Departure Cue, AI Goals).
    """

    def _capture_logs(self, mission):
        """Run validate_mission and capture all logged messages."""
        log_records = []
        handler = logging.handlers.MemoryHandler(capacity=10000, flushLevel=logging.CRITICAL)
        handler.buffer = []

        class ListHandler(logging.Handler):
            def emit(self, record):
                log_records.append(self.format(record))

        list_handler = ListHandler()
        # Attach to the advanced_sexp_validator logger
        from FSIF_to_FS2_Converter.Advanced_SEXP_Validator import advanced_sexp_validator as _mod
        logger = logging.getLogger(_mod.__name__)
        logger.addHandler(list_handler)
        original_level = logger.level
        logger.setLevel(logging.DEBUG)
        try:
            validate_mission(mission)
        finally:
            logger.removeHandler(list_handler)
            logger.setLevel(original_level)
        return log_records

    def test_arrival_cue_label_not_arrival_cue(self):
        """
        When a ship has an invalid arrival_cue SEXP, the diagnostic must
        reference 'arrival_cue', not 'Arrival Cue'.
        """
        ship = _make_ship("Alpha 1", arrival_cue="( has-arrived-delay 0 \"NonExistentShip\" )")
        mission = _make_minimal_mission(ships=[ship])
        logs = self._capture_logs(mission)

        combined = "\n".join(logs)
        self.assertIn("arrival_cue", combined,
                      "Expected 'arrival_cue' in validator output")
        self.assertNotIn("Arrival Cue", combined,
                         "Old FSO label 'Arrival Cue' should NOT appear in validator output")

    def test_departure_cue_label_not_departure_cue(self):
        """
        When a ship has an invalid departure_cue SEXP, the diagnostic must
        reference 'departure_cue', not 'Departure Cue'.
        """
        ship = _make_ship("Alpha 1",
                          arrival_cue="( true )",
                          departure_cue="( has-arrived-delay 0 \"NonExistentShip\" )")
        mission = _make_minimal_mission(ships=[ship])
        logs = self._capture_logs(mission)

        combined = "\n".join(logs)
        self.assertIn("departure_cue", combined,
                      "Expected 'departure_cue' in validator output")
        self.assertNotIn("Departure Cue", combined,
                         "Old FSO label 'Departure Cue' should NOT appear in validator output")

    def test_initial_orders_label_not_ai_goals(self):
        """
        When a ship has initial_orders with a detectable issue, the diagnostic must
        reference 'initial_orders', not 'AI Goals'.
        """
        # Use a fighter-only AI goal on a non-fighter ship (GTC Fenris) — this
        # triggers an applicability error and will appear in the logs.
        ship = _make_ship(
            "GTC Fenris 1",
            arrival_cue="( true )",
            initial_orders="( goals\n( ai-guard \"Alpha 1\" 89 )\n)",
            ship_class="GTC Fenris",
            team="Friendly",
        )
        ship2 = _make_ship("Alpha 1", arrival_cue="( true )", ship_class="GTF Ulysses", team="Friendly")
        mission = _make_minimal_mission(ships=[ship, ship2])
        logs = self._capture_logs(mission)

        combined = "\n".join(logs)
        self.assertIn("initial_orders", combined,
                      "Expected 'initial_orders' in validator output")
        self.assertNotIn("AI Goals", combined,
                         "Old FSO label 'AI Goals' should NOT appear in validator output")

    def test_wing_arrival_cue_label(self):
        """Wing diagnostic labels must use 'arrival_cue', not 'Arrival Cue'."""
        wing = _make_wing("Beta",
                          arrival_cue="( has-arrived-delay 0 \"NonExistentShip\" )")
        mission = _make_minimal_mission(wings=[wing])
        logs = self._capture_logs(mission)

        combined = "\n".join(logs)
        self.assertIn("arrival_cue", combined,
                      "Expected 'arrival_cue' in wing validator output")
        self.assertNotIn("Arrival Cue", combined,
                         "Old FSO label 'Arrival Cue' should NOT appear in wing validator output")

    def test_wing_initial_orders_label(self):
        """Wing initial_orders diagnostic must reference 'initial_orders', not 'AI Goals'."""
        wing = _make_wing(
            "Gamma",
            arrival_cue="( true )",
            initial_orders="( goals\n( ai-guard \"Alpha 1\" 89 )\n)",
            ship_class="GTC Fenris",
            team="Friendly",
        )
        player = _make_ship("Alpha 1", arrival_cue="( true )")
        mission = _make_minimal_mission(ships=[player], wings=[wing])
        logs = self._capture_logs(mission)

        combined = "\n".join(logs)
        self.assertIn("[ERROR] [FAIL] Wing 'Gamma' initial_orders", combined)
        self.assertIn("initial_orders", combined,
                      "Expected 'initial_orders' in wing validator output")
        self.assertNotIn("AI Goals", combined,
                         "Old FSO label 'AI Goals' should NOT appear in wing validator output")

    def test_ai_goal_applicability_still_checked_via_initial_orders(self):
        """
        After refactoring subject tracking away from string parsing,
        AI-goal applicability checks must still fire correctly when a
        non-fighter ship has a fighter-only initial_orders goal.
        """
        ship = _make_ship(
            "GTC Fenris 1",
            arrival_cue="( true )",
            initial_orders="( goals\n( ai-guard \"Alpha 1\" 89 )\n)",
            ship_class="GTC Fenris",
            team="Friendly",
        )
        target = _make_ship("Alpha 1", arrival_cue="( true )")
        mission = _make_minimal_mission(ships=[ship, target])
        logs = self._capture_logs(mission)

        combined = "\n".join(logs)
        self.assertIn("[ERROR] [FAIL] Ship 'GTC Fenris 1' initial_orders", combined)
        self.assertIn("'ai-guard' is invalid for non-fighter/non-bomber ship", combined)
        self.assertIn("Validation FAILED", combined)


class TestAtomValidatorWording(unittest.TestCase):
    """
    Verify that atom validator error messages use the improved wording
    introduced in Phase 2 of the naming cleanup.
    """

    def setUp(self):
        self.ctx = MissionContext()
        self.parser = SexpParser()
        self.validator = SexpValidator(self.ctx)

    def _errors(self, sexp_str, expected_type=SexpReturnType.NULL):
        roots = self.parser.parse(sexp_str)
        errors = []
        for root in roots:
            errors.extend(self.validator.validate(root, expected_type=expected_type))
        return errors

    def test_invalid_background_bitmap_wording(self):
        """Invalid background bitmap token message must say 'background bitmap token'."""
        errors = self._errors('(add-background-bitmap-new "bad_bitmap" 0 0 0 100 100 4 4)',
                              SexpReturnType.NULL)
        # There may be multiple errors (argument count / type issues); look for the bitmap one.
        bitmap_errors = [e for e in errors if "bitmap" in e.lower() or "background" in e.lower()]
        self.assertTrue(bitmap_errors,
                        f"Expected a background bitmap error, got: {errors}")
        # None of the bitmap errors should contain the old title-case "Background Bitmap"
        # (the new message uses lowercase "background bitmap token")
        self.assertFalse(
            any("Background Bitmap:" in e for e in bitmap_errors),
            f"Old 'Background Bitmap:' wording found in: {bitmap_errors}"
        )

    def test_invalid_nebula_poof_wording(self):
        """Invalid cloud sprite error must mention 'cloud sprite' and 'nebula poof'."""
        errors = self._errors('(nebula-toggle-poof "bad_poof" (true))', SexpReturnType.NULL)
        self.assertTrue(errors, f"Expected errors, got none")
        poof_errors = [e for e in errors if "poof" in e.lower() or "cloud" in e.lower() or "sprite" in e.lower()]
        self.assertTrue(poof_errors, f"Expected a cloud sprite/nebula poof error, got: {errors}")
        # The new wording must include both "cloud sprite" and "nebula poof"
        self.assertTrue(
            any("cloud sprite" in e.lower() for e in poof_errors),
            f"Expected 'cloud sprite' in error, got: {poof_errors}"
        )
        self.assertTrue(
            any("nebula poof" in e.lower() for e in poof_errors),
            f"Expected 'nebula poof' in error, got: {poof_errors}"
        )

    def test_invalid_nebula_storm_token_is_rejected(self):
        """An invalid nebula-change-storm token must produce an error mentioning 'storm'."""
        errors = self._errors('(nebula-change-storm "s_heavy")', SexpReturnType.NULL)
        self.assertTrue(errors, f"Expected errors for invalid storm token, got none")
        storm_errors = [e for e in errors if "storm" in e.lower()]
        self.assertTrue(storm_errors, f"Expected an error mentioning 'storm', got: {errors}")
        # Error must identify the bad token
        self.assertTrue(
            any("s_heavy" in e for e in storm_errors),
            f"Expected 's_heavy' mentioned in storm error, got: {storm_errors}"
        )

    def test_valid_nebula_storm_tokens_are_accepted(self):
        """Every canonical nebula-change-storm token must pass validation."""
        for token in ("none", "s_standard", "s_medium", "s_active", "s_emp"):
            with self.subTest(storm=token):
                errors = self._errors(f'(nebula-change-storm "{token}")', SexpReturnType.NULL)
                storm_errors = [e for e in errors if "storm" in e.lower()]
                self.assertFalse(
                    storm_errors,
                    f"Token '{token}' should be valid, but got storm error(s): {storm_errors}"
                )


import logging.handlers  # needed by _capture_logs above


# =============================================================================
# Tests for player-ship terminal-state SEXP check
# =============================================================================

class TestPlayerShipTerminalStateCheck(unittest.TestCase):
    """
    Verify that has-departed-delay and is-destroyed-delay with the player
    start ship as an argument are detected as errors, while the same operators
    used with non-player ships pass cleanly.
    """

    def setUp(self):
        self.ctx = MissionContext()
        # Register a player ship and a non-player ship
        self.ctx.ships.add("Alpha 1")
        self.ctx.ships.add("Alpha 2")
        self.ctx.ships.add("GTC Fenris 1")
        self.ctx.player_start_ship = "Alpha 1"

        self.parser = SexpParser()
        self.validator = SexpValidator(self.ctx)

    def _errors(self, sexp_str, expected_type=SexpReturnType.BOOL):
        roots = self.parser.parse(sexp_str)
        errors = []
        for root in roots:
            errors.extend(self.validator.validate(root, expected_type=expected_type))
        return errors

    def test_is_destroyed_delay_with_player_ship_is_error(self):
        """is-destroyed-delay with the player start ship must produce an error."""
        errors = self._errors('(is-destroyed-delay 0 "Alpha 1")')
        self.assertTrue(
            any("Invalid mission-end logic" in e for e in errors),
            f"Expected 'Invalid mission-end logic' error, got: {errors}",
        )

    def test_has_departed_delay_with_player_ship_is_error(self):
        """has-departed-delay with the player start ship must produce an error."""
        errors = self._errors('(has-departed-delay 0 "Alpha 1")')
        self.assertTrue(
            any("Invalid mission-end logic" in e for e in errors),
            f"Expected 'Invalid mission-end logic' error, got: {errors}",
        )

    def test_is_destroyed_delay_with_non_player_ship_is_ok(self):
        """is-destroyed-delay with a non-player ship must pass the terminal-state check."""
        errors = self._errors('(is-destroyed-delay 0 "GTC Fenris 1")')
        terminal_errors = [e for e in errors if "Invalid mission-end logic" in e]
        self.assertFalse(
            terminal_errors,
            f"Non-player ship should not trigger terminal-state error, got: {terminal_errors}",
        )

    def test_has_departed_delay_with_non_player_ship_is_ok(self):
        """has-departed-delay with a non-player ship must pass the terminal-state check."""
        errors = self._errors('(has-departed-delay 0 "GTC Fenris 1")')
        terminal_errors = [e for e in errors if "Invalid mission-end logic" in e]
        self.assertFalse(
            terminal_errors,
            f"Non-player ship should not trigger terminal-state error, got: {terminal_errors}",
        )

    def test_nested_in_when_with_player_ship_is_error(self):
        """
        is-destroyed-delay with the player ship nested inside a when formula
        must still be detected.
        """
        errors = self._errors(
            '(when (is-destroyed-delay 0 "Alpha 1") (do-nothing))',
            expected_type=SexpReturnType.NULL,
        )
        self.assertTrue(
            any("Invalid mission-end logic" in e for e in errors),
            f"Expected 'Invalid mission-end logic' inside 'when', got: {errors}",
        )

    def test_player_ship_not_first_arg_is_detected(self):
        """
        Player ship name appearing after a non-player name must still be caught
        (the check scans all ship arguments, not only the first).
        """
        errors = self._errors('(is-destroyed-delay 0 "GTC Fenris 1" "Alpha 1")')
        self.assertTrue(
            any("Invalid mission-end logic" in e for e in errors),
            f"Expected 'Invalid mission-end logic' when player ship is not the first arg, got: {errors}",
        )

    def test_no_player_start_ship_in_context_does_not_crash(self):
        """
        When player_start_ship is None (no player setup configured), the check
        must silently pass without errors or exceptions.
        """
        ctx = MissionContext()
        ctx.ships.add("Alpha 1")
        # player_start_ship intentionally left as None
        validator = SexpValidator(ctx)
        roots = self.parser.parse('(is-destroyed-delay 0 "Alpha 1")')
        errors = []
        for root in roots:
            errors.extend(validator.validate(root, expected_type=SexpReturnType.BOOL))
        terminal_errors = [e for e in errors if "Invalid mission-end logic" in e]
        self.assertFalse(
            terminal_errors,
            f"No player_start_ship set — should not produce terminal-state error, got: {terminal_errors}",
        )

    def test_error_message_names_the_operator(self):
        """The error message must include the offending operator name."""
        errors = self._errors('(has-departed-delay 0 "Alpha 1")')
        self.assertTrue(
            any("has-departed-delay" in e for e in errors),
            f"Error message should mention 'has-departed-delay', got: {errors}",
        )

    def test_error_message_names_the_player_ship(self):
        """The error message must include the player start ship name."""
        errors = self._errors('(is-destroyed-delay 0 "Alpha 1")')
        self.assertTrue(
            any("Alpha 1" in e for e in errors),
            f"Error message should mention 'Alpha 1', got: {errors}",
        )


class TestPlayerShipTerminalStateViaValidateMission(unittest.TestCase):
    """
    Integration-level tests: verify that validate_mission() rejects FSIF missions
    that use has-departed-delay / is-destroyed-delay on the player start ship,
    and accepts them on non-player ships.
    """

    def _make_mission_with_event(self, formula: str, player_start: str = "Alpha 1"):
        """Build a minimal mission namespace whose single event uses the given formula."""
        from types import SimpleNamespace

        event = SimpleNamespace()
        event.name = "TestEvent"
        event.formula = formula

        ship = SimpleNamespace()
        ship.name = player_start
        ship.ship_class = "GTF Ulysses"
        ship.team = "Friendly"
        ship.arrival_cue = None
        ship.departure_cue = None
        ship.initial_orders = None

        ps = SimpleNamespace()
        ps.start_ship = player_start

        m = SimpleNamespace()
        m.ships = [ship]
        m.wings = []
        m.events = [event]
        m.goals = []
        m.messages = []
        m.waypoints = {}
        m.jump_nodes = []
        m.debriefing = SimpleNamespace(stages=[])
        m.player_setup = ps
        return m

    def test_validate_mission_rejects_is_destroyed_delay_on_player(self):
        """validate_mission returns False when an event checks is-destroyed-delay on the player ship."""
        import logging
        logging.disable(logging.CRITICAL)
        try:
            from FSIF_to_FS2_Converter.Advanced_SEXP_Validator.advanced_sexp_validator import validate_mission
            mission = self._make_mission_with_event(
                '( when ( is-destroyed-delay 0 "Alpha 1" ) ( do-nothing ) )'
            )
            result = validate_mission(mission)
        finally:
            logging.disable(logging.NOTSET)
        self.assertFalse(result, "Expected validate_mission to fail for is-destroyed-delay on player ship")

    def test_validate_mission_rejects_has_departed_delay_on_player(self):
        """validate_mission returns False when an event checks has-departed-delay on the player ship."""
        import logging
        logging.disable(logging.CRITICAL)
        try:
            from FSIF_to_FS2_Converter.Advanced_SEXP_Validator.advanced_sexp_validator import validate_mission
            mission = self._make_mission_with_event(
                '( when ( has-departed-delay 0 "Alpha 1" ) ( do-nothing ) )'
            )
            result = validate_mission(mission)
        finally:
            logging.disable(logging.NOTSET)
        self.assertFalse(result, "Expected validate_mission to fail for has-departed-delay on player ship")

    def test_validate_mission_accepts_is_destroyed_delay_on_non_player(self):
        """validate_mission does not fail when is-destroyed-delay checks a non-player ship."""
        import logging
        from types import SimpleNamespace
        logging.disable(logging.CRITICAL)
        try:
            from FSIF_to_FS2_Converter.Advanced_SEXP_Validator.advanced_sexp_validator import validate_mission

            event = SimpleNamespace()
            event.name = "TestEvent"
            event.formula = '( when ( is-destroyed-delay 0 "GTC Fenris 1" ) ( do-nothing ) )'

            player_ship = SimpleNamespace()
            player_ship.name = "Alpha 1"
            player_ship.ship_class = "GTF Ulysses"
            player_ship.team = "Friendly"
            player_ship.arrival_cue = None
            player_ship.departure_cue = None
            player_ship.initial_orders = None

            npc_ship = SimpleNamespace()
            npc_ship.name = "GTC Fenris 1"
            npc_ship.ship_class = "GTC Fenris"
            npc_ship.team = "Friendly"
            npc_ship.arrival_cue = None
            npc_ship.departure_cue = None
            npc_ship.initial_orders = None

            ps = SimpleNamespace()
            ps.start_ship = "Alpha 1"

            m = SimpleNamespace()
            m.ships = [player_ship, npc_ship]
            m.wings = []
            m.events = [event]
            m.goals = []
            m.messages = []
            m.waypoints = {}
            m.jump_nodes = []
            m.debriefing = SimpleNamespace(stages=[])
            m.player_setup = ps

            result = validate_mission(m)
        finally:
            logging.disable(logging.NOTSET)
        self.assertTrue(result, "Expected validate_mission to pass when is-destroyed-delay targets a non-player ship")


# =============================================================================
# Tests for the argument-provider guard (DOMAIN_LITERAL_OPFS check)
# =============================================================================

class TestArgumentProviderGuard(unittest.TestCase):
    """
    Verify that dynamic <argument>-expansion operators (any-of, for-players,
    random-of, for-ship-class, etc.) are rejected when placed in domain-literal
    argument slots (ship names, message names, weapon names, waypoint paths, etc.)
    outside of their legitimate when-argument / every-time-argument contexts.

    Before this fix, the validator silently passed these as false negatives
    because for-players, any-of, etc. carry AMBIGUOUS return types that matched
    the coarse STRING requirement produced by map_opf_to_opr().

    These tests also verify that:
    - Normal literal domain values still pass unchanged.
    - Argument-provider operators are accepted where they legitimately belong.
    """

    def setUp(self):
        self.ctx = MissionContext()
        self.ctx.ships.add("Alpha 1")
        self.ctx.ships.add("Alpha 2")
        self.ctx.wings.add("Alpha")
        self.ctx.messages.add("Message 1")
        self.ctx.waypoints["Path1"] = 3
        self.parser = SexpParser()
        self.validator = SexpValidator(self.ctx)

    def _errors(self, sexp_str, expected_type=SexpReturnType.NULL):
        roots = self.parser.parse(sexp_str)
        errors = []
        for root in roots:
            errors.extend(self.validator.validate(root, expected_type=expected_type))
        return errors

    def _provider_errors(self, sexp_str, expected_type=SexpReturnType.NULL):
        """Return only errors that mention 'argument-provider'."""
        return [e for e in self._errors(sexp_str, expected_type) if "argument-provider" in e]

    # ---- False-negative regression tests: these must now FAIL ----

    def test_for_players_rejected_in_ship_wing_slot(self):
        """
        ( is-destroyed-delay 0 ( for-players ) ) used to pass silently.
        After the fix it must produce an argument-provider error.
        This is the canonical false-negative example documented in the README.
        """
        errs = self._provider_errors(
            "(is-destroyed-delay 0 (for-players))",
            SexpReturnType.BOOL,
        )
        self.assertTrue(errs, "Expected argument-provider error for 'for-players' in ship/wing slot")

    def test_for_ship_class_rejected_in_ship_wing_slot(self):
        """for-ship-class is an argument provider and must be rejected in OPF_SHIP_WING slots."""
        errs = self._provider_errors(
            '(is-destroyed-delay 0 (for-ship-class "GTF Ulysses"))',
            SexpReturnType.BOOL,
        )
        self.assertTrue(errs, "Expected argument-provider error for 'for-ship-class' in ship/wing slot")

    def test_any_of_rejected_in_ship_wing_slot(self):
        """any-of used in place of a ship/wing argument must be rejected."""
        errs = self._provider_errors(
            '(is-destroyed-delay 0 (any-of "Alpha 1" "Alpha 2"))',
            SexpReturnType.BOOL,
        )
        self.assertTrue(errs, "Expected argument-provider error for 'any-of' in ship/wing slot")

    def test_random_of_rejected_in_ship_wing_slot(self):
        """random-of used in place of a ship/wing argument must be rejected."""
        errs = self._provider_errors(
            '(is-destroyed-delay 0 (random-of "Alpha 1" "Alpha 2"))',
            SexpReturnType.BOOL,
        )
        self.assertTrue(errs, "Expected argument-provider error for 'random-of' in ship/wing slot")

    def test_for_ship_team_rejected_in_ship_wing_slot(self):
        """for-ship-team used in place of a ship/wing argument must be rejected."""
        errs = self._provider_errors(
            '(is-destroyed-delay 0 (for-ship-team "Hostile"))',
            SexpReturnType.BOOL,
        )
        self.assertTrue(errs, "Expected argument-provider error for 'for-ship-team' in ship/wing slot")

    def test_for_players_rejected_in_weapon_name_slot(self):
        """
        allow-weapon expects OPF_SHIP_CLASS_NAME/OPF_WEAPON_NAME (domain literal).
        A for-players provider must be rejected there.
        """
        errs = self._provider_errors("(allow-weapon (for-players))")
        self.assertTrue(errs, "Expected argument-provider error for 'for-players' in weapon name slot")

    def test_any_of_rejected_in_message_slot(self):
        """any-of must be rejected in the OPF_MESSAGE (message name) slot of send-message."""
        errs = self._provider_errors(
            '(send-message "Alpha 1" "High" (any-of "Message 1"))'
        )
        self.assertTrue(errs, "Expected argument-provider error for 'any-of' in message slot")

    def test_random_of_rejected_in_who_from_slot(self):
        """random-of must be rejected in the OPF_WHO_FROM (sender) slot of send-message."""
        errs = self._provider_errors(
            '(send-message (random-of "Alpha 1") "High" "Message 1")'
        )
        self.assertTrue(errs, "Expected argument-provider error for 'random-of' in who-from slot")

    def test_in_sequence_rejected_in_ship_wing_slot(self):
        """in-sequence must be rejected in OPF_SHIP_WING slots."""
        errs = self._provider_errors(
            '(protect-ship (in-sequence "Alpha 1" "Alpha 2"))',
        )
        self.assertTrue(errs, "Expected argument-provider error for 'in-sequence' in ship slot")

    def test_for_ship_type_rejected_in_ship_wing_slot(self):
        """for-ship-type must be rejected in OPF_SHIP_WING slots."""
        errs = self._provider_errors(
            '(protect-ship (for-ship-type "Fighter"))',
        )
        self.assertTrue(errs, "Expected argument-provider error for 'for-ship-type' in ship slot")

    # ---- Error message quality ----

    def test_error_message_names_the_provider_operator(self):
        """The error message must include the specific argument-provider operator name."""
        errs = self._provider_errors(
            "(is-destroyed-delay 0 (for-players))",
            SexpReturnType.BOOL,
        )
        self.assertTrue(
            any("for-players" in e for e in errs),
            f"Error should name 'for-players', got: {errs}",
        )

    def test_error_message_names_the_opf_slot(self):
        """The error message must include an OPF identifier for the bad slot."""
        errs = self._provider_errors(
            "(is-destroyed-delay 0 (for-players))",
            SexpReturnType.BOOL,
        )
        self.assertTrue(
            any("OPF_" in e for e in errs),
            f"Error should include OPF identifier, got: {errs}",
        )

    # ---- Non-regression: valid patterns must still pass ----

    def test_literal_ship_wing_still_accepted(self):
        """Normal literal ship/wing names must continue to pass unchanged."""
        errs = self._provider_errors(
            '(is-destroyed-delay 0 "Alpha 1")',
            SexpReturnType.BOOL,
        )
        self.assertFalse(errs, f"Literal ship name should not trigger guard, got: {errs}")

    def test_literal_ship_wing_not_in_context_still_gives_ship_error(self):
        """A bad literal ship name must still produce its existing error (not a guard error)."""
        errs = self._errors('(is-destroyed-delay 0 "NonExistentShip")', SexpReturnType.BOOL)
        # Should have a ship/wing name error, not an argument-provider error
        provider_errs = [e for e in errs if "argument-provider" in e]
        ship_errs = [e for e in errs if "Invalid Ship" in e or "Invalid Ship/Wing" in e]
        self.assertFalse(provider_errs, f"Literal bad ship name should NOT trigger argument-provider guard: {errs}")
        self.assertTrue(ship_errs, f"Bad literal ship name should still produce ship validation error: {errs}")

    def test_literal_message_still_accepted_in_send_message(self):
        """Literal message names in send-message must continue to pass."""
        errs = self._provider_errors(
            '(send-message "Alpha 1" "High" "Message 1")',
        )
        self.assertFalse(errs, f"Literal message name should not trigger guard, got: {errs}")

    def test_literal_weapon_still_accepted_in_allow_weapon(self):
        """Literal weapon names in allow-weapon must continue to pass."""
        errs = self._provider_errors('(allow-weapon "Avenger")')
        self.assertFalse(errs, f"Literal weapon name should not trigger guard, got: {errs}")

    def test_boolean_expression_in_bool_slot_not_affected(self):
        """Boolean nested expressions in boolean slots must not be affected by the guard."""
        errs = self._provider_errors(
            '(when (is-destroyed-delay 0 "Alpha 1") (do-nothing))',
            SexpReturnType.NULL,
        )
        self.assertFalse(errs, f"Boolean nested expression should not trigger guard, got: {errs}")

    def test_number_expression_in_number_slot_not_affected(self):
        """Arithmetic nested expressions in numeric slots must not be affected by the guard."""
        errs = self._provider_errors(
            "(< (distance \"Alpha 1\" \"Alpha 2\") 500)",
            SexpReturnType.BOOL,
        )
        self.assertFalse(errs, f"Numeric nested expression should not trigger guard, got: {errs}")


if __name__ == '__main__':
    unittest.main()
