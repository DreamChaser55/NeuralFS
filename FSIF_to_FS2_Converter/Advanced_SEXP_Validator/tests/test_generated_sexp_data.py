import pytest

from FSIF_to_FS2_Converter.Advanced_SEXP_Validator.advanced_sexp_validator import SexpReturnType
from FSIF_to_FS2_Converter.Advanced_SEXP_Validator.generated_code import opf_definitions as opf
from FSIF_to_FS2_Converter.Advanced_SEXP_Validator.generated_code.sexp_argument_logic import get_argument_type
from FSIF_to_FS2_Converter.Advanced_SEXP_Validator.generated_code.sexp_definitions import SEXP_DEFINITIONS
from FSIF_to_FS2_Converter.Advanced_SEXP_Validator.generation_tools.generate_argument_logic import (
    transpile_cpp_to_python,
)


@pytest.mark.parametrize("name", [
    "is-in-box", "is-nan", "directive-value", "is-container-empty",
    "list-has-data", "map-has-key", "map-has-data-item", "primary-fired-since",
    "secondary-fired-since", "turret-fired-since", "shield-quad-low", "time-elapsed-last-order",
])
def test_boolean_return_types_match_engine_lookup(name):
    assert SEXP_DEFINITIONS[name]["return_type"] == SexpReturnType.BOOL


@pytest.mark.parametrize(("name", "maximum"), [
    ("set-squadron-wings", 5),
    ("damaged-escort-priority-all", 20),
    ("ship-turret-target-order", 4),
    ("turret-set-target-order", 5),
])
def test_symbolic_argument_limits_match_engine_constants(name, maximum):
    assert SEXP_DEFINITIONS[name]["max_args"] == maximum


def test_generated_beam_arguments_follow_the_stacked_case_labels():
    types = [get_argument_type("OP_BEAM_FLOATING_FIRE", index) for index in range(9)]
    assert types == [
        opf.OPF_WEAPON_NAME, opf.OPF_SHIP_OR_NONE, opf.OPF_IFF,
        opf.OPF_NUMBER, opf.OPF_NUMBER, opf.OPF_NUMBER,
        opf.OPF_SHIP_OR_NONE, opf.OPF_SUBSYSTEM_OR_NONE, opf.OPF_NUMBER,
    ]


def test_inner_switch_returns_and_inequality_survive_transpilation():
    source = """\
    switch (op) {
        case OP_FIRST:
            switch (argnum) {
                case 0: return OPF_BOOL;
                default: return OPF_NUMBER;
            }
        case OP_SECOND:
            if (argnum != 1)
                return OPF_STRING;
            return OPF_NONE;
    }
    """
    generated = transpile_cpp_to_python(source)
    assert generated.count('"OP_FIRST"') == 1
    assert "arg_index != 1" in generated
    compile(generated, "<generated argument lookup>", "exec")
    assert SEXP_DEFINITIONS["for-players"]["return_type"] == SexpReturnType.FLEXIBLE_ARGUMENT
