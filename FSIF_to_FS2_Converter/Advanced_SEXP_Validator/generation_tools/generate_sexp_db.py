import re
from pathlib import Path

# Paths
BASE_DIR = Path(__file__).resolve().parent
# Up one level to Advanced_SEXP_Validator
VALIDATOR_DIR = BASE_DIR.parent
SOURCE_FILE = VALIDATOR_DIR / "FSO code excerpts" / "sexpdotcpp_excerpts.txt"
OUTPUT_FILE = VALIDATOR_DIR / "generated_code" / "sexp_definitions.py"

# Mapping FSO categories to OPR_* types (integer values from sexp_validator)
# Based on SexpReturnType (IntEnum) in advanced_sexp_validator.py:
# NONE = 0
# NUMBER = 4
# BOOL = 3
# NULL = 2
# AI_GOAL = 11
# POSITIVE = 14
# STRING = 12
# AMBIGUOUS = 17
# FLEXIBLE_ARGUMENT = 18

CATEGORY_MAP = {
    "SEXP_ARITHMETIC_OPERATOR": 4,  # NUMBER
    "SEXP_BOOLEAN_OPERATOR": 3,     # BOOL
    "SEXP_ACTION_OPERATOR": 2,      # NULL
    "SEXP_CONDITIONAL_OPERATOR": 2, # NULL
    "SEXP_INTEGER_OPERATOR": 4,     # NUMBER
    "SEXP_GOAL_OPERATOR": 11,       # AI_GOAL
    "SEXP_ARGUMENT_OPERATOR": 18,   # FLEXIBLE_ARGUMENT
    "SEXP_STRING_OPERATOR": 12,     # STRING
}

# The operator menus categorize these as integer operators. The engine's
# query_operator_return_type() classifies them as Boolean.
BOOLEAN_OVERRIDES = {
    "is-in-box", "is-nan", "directive-value", "is-container-empty",
    "list-has-data", "map-has-key", "map-has-data-item", "primary-fired-since",
    "secondary-fired-since", "turret-fired-since", "shield-quad-low", "time-elapsed-last-order",
}

# FSO 25.0.0 globalincs/globals.h and ship/ship.h.
ARGUMENT_LIMITS = {
    "INT_MAX": 9999,
    "MAX_COMPLETE_ESCORT_LIST": 20,
    "MAX_SQUADRON_WINGS": 5,
    "NUM_TURRET_ORDER_TYPES": 3,
}


def parse_argument_limit(expression):
    terms = [term.strip() for term in expression.split("+")]
    return sum(ARGUMENT_LIMITS[term] if term in ARGUMENT_LIMITS else int(term) for term in terms)


def generate():
    print(f"Reading from {SOURCE_FILE}...")
    try:
        content = SOURCE_FILE.read_text(encoding="utf-8")
    except FileNotFoundError:
        print(f"Error: Source file not found at {SOURCE_FILE}")
        return

    # Regex to find the vector content
    # Matches: { "text", OP_ID, min, max, CATEGORY, }
    # We must be careful with whitespace and comments.
    # The pattern looks for the curly braces and the string literal.
    pattern = re.compile(r'\{\s*"([^"]+)"\s*,\s*(OP_\w+)\s*,\s*([^,\n]+),\s*([^,\n]+),\s*(SEXP_\w+)\s*,')
    
    definitions = {}
    
    for match in pattern.finditer(content):
        text, op_id, min_args_str, max_args_str, category = match.groups()
        
        # Map Category
        return_type = CATEGORY_MAP.get(category, 17) # Default to AMBIGUOUS if unknown
        
        # Specific overrides for FSO operators that behave differently than their basic category
        if text in ["functional-if-then-else", "functional-when", "functional-switch"]:
            return_type = 17  # AMBIGUOUS (or FLEXIBLE_ARGUMENT) to allow in any context
        elif text in ["num-valid-arguments", "get-ets-value", "get-power-output", "get-collision-group"]:
            return_type = 4   # NUMBER
        elif text in BOOLEAN_OVERRIDES:
            return_type = 3

        definitions[text] = {
            "id": op_id,
            "min_args": parse_argument_limit(min_args_str),
            "max_args": parse_argument_limit(max_args_str),
            "return_type": return_type
        }
        
    # Write output
    print(f"Writing to {OUTPUT_FILE}...")
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        f.write("# sexp_definitions.py\n")
        f.write("# Auto-generated from FSO source code. Do not edit manually.\n\n")
        f.write(f"INT_MAX = {ARGUMENT_LIMITS['INT_MAX']}\n\n")
        f.write("SEXP_DEFINITIONS = {\n")
        for text, data in sorted(definitions.items()):
            # Format nicely
            f.write(f'    "{text}": {{"id": "{data["id"]}", "min_args": {data["min_args"]}, "max_args": {data["max_args"]}, "return_type": {data["return_type"]}}},\n')
        f.write("}\n")
        
    print(f"Successfully generated {len(definitions)} operator definitions.")

if __name__ == "__main__":
    generate()
