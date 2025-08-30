from collections.abc import MutableMapping

import pint

import math
import json



import re


def implicit_multiplication(expr, unit_names):
    unit_names_sorted = sorted(unit_names, key=len, reverse=True)

    # Convert ^ to **
    expr = expr.replace('^', '**')

    # Pattern to match number + mashed unit + optional exponents
    def replace_number_unit(match):
        num = match.group(1)
        unit_expr = match.group(2)

        tokens = []
        i = 0
        while i < len(unit_expr):
            matched = False
            for unit in unit_names_sorted:
                if unit_expr[i:].startswith(unit):
                    i += len(unit)
                    # Look ahead for exponent
                    if unit_expr[i:].startswith('**'):
                        i += 2
                        exp_match = re.match(r'\d+', unit_expr[i:])
                        if exp_match:
                            exp = exp_match.group(0)
                            i += len(exp)
                            tokens.append(f"{unit} ** {exp}")
                        else:
                            tokens.append(unit)
                    else:
                        tokens.append(unit)
                    matched = True
                    break
            if not matched:
                # Single variable (e.g., x, y)
                tokens.append(unit_expr[i])
                i += 1

        return f"({num} * ({' * '.join(tokens)}))"

    expr = re.sub(r'(\d+)\s*([a-zA-Z][a-zA-Z0-9\*]*)',
                  replace_number_unit, expr)

    # Add * between closing paren and symbol
    expr = re.sub(r'\)\s*([a-zA-Z(])', r') * \1', expr)

    # Add * between number/letter and opening paren
    expr = re.sub(r'([a-zA-Z0-9])\s*\(', r'\1 * (', expr)

    # Auto-fix unmatched parens
    open_parens = expr.count('(')
    close_parens = expr.count(')')
    if open_parens > close_parens:
        expr += ')' * (open_parens - close_parens)
    elif close_parens > open_parens:
        expr = '(' * (close_parens - open_parens) + expr

    return expr


_superscript_map = str.maketrans(
    "0123456789+-=()in",
    "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁱⁿ"
)
_subscript_map = str.maketrans(
    "0123456789+-=()aeoxhklmnps t",
    "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₒₓₔₕₖₗₘₙₚₛₜ"
)


def to_superscript(n: int | str) -> str:
    return str(n).translate(_superscript_map)

def to_subscript(n: int | str) -> str:
    return str(n).translate(_subscript_map)

def pretty_exponents(expr: str) -> str:
    def repl(match):
        num = int(match.group(3))
        return to_superscript(num)
    return re.sub(r"( )*\*\*( )*(\d+)", repl, expr)


ureg = pint.UnitRegistry()


with open('./app_data/settings.json', 'r') as f:
    settings = json.load(f)
    default_length_unit = settings["default_length_unit"]
    default_time_unit = settings["default_time_unit"]
    round_digits = settings["round_digits"]

ureg.formatter.default_format = f"~P.{round_digits}f"


def save_to_settings(d: dict):
    with open('./app_data/settings.json', 'w') as f:
        json.dump(d, f, indent=2)


def update_settings(d: dict):
    with open('./app_data/settings.json', 'r') as f:
        settings: dict = json.load(f)
    settings.update(d)
    save_to_settings(settings)


def set_default_length_unit(v):
    global default_length_unit
    print('Default length unit set to', v)
    default_length_unit = v
    update_ctx()

    update_settings({
        "default_length_unit": default_length_unit,
    })


def set_default_time_unit(v):
    global default_time_unit
    print('Default time unit set to', v)
    default_time_unit = v
    update_ctx()

    update_settings({
        "default_time_unit": default_time_unit,
    })


def set_round_digits(v):
    global round_digits
    round_digits = v
    print('Default digit rounding set to', v)
    update_settings({
        "round_digits": round_digits
    })

    ureg.formatter.default_format = f"~P.{round_digits}f"
    print(f"~P.{round_digits}f")


str_to_ureg_map = {
    "km": ureg.kilometer,
    "m":  ureg.meter,
    'cm': ureg.centimeter,
    'mm': ureg.millimeter,
    's':     ureg.second,
    'sec':   ureg.second,
    'min':   ureg.minute,
    'h':  ureg.hour,
}

# standard for length: meter
# standard for time: second
ureg_to_standard = {
    # length
    "km": 1000,
    "m": 1,
    "cm": 0.01,
    "mm": 0.001,
    # time
    "s": 1,
    "sec": 1,
    "min": 60,
    "h": 3600,
}


def update_ctx():
    ctx.update({
        'km':  ureg_to_standard["km"]/ureg_to_standard[default_length_unit]*str_to_ureg_map[default_length_unit],
        'm':   ureg_to_standard["m"]/ureg_to_standard[default_length_unit]*str_to_ureg_map[default_length_unit],
        'cm':  ureg_to_standard["cm"]/ureg_to_standard[default_length_unit]*str_to_ureg_map[default_length_unit],
        'mm':  ureg_to_standard["mm"]/ureg_to_standard[default_length_unit]*str_to_ureg_map[default_length_unit],
        's':   ureg_to_standard["s"]/ureg_to_standard[default_time_unit]*str_to_ureg_map[default_time_unit],
        'sec': ureg_to_standard["sec"]/ureg_to_standard[default_time_unit]*str_to_ureg_map[default_time_unit],
        'min': ureg_to_standard["min"]/ureg_to_standard[default_time_unit]*str_to_ureg_map[default_time_unit],
        'h':   ureg_to_standard["h"]/ureg_to_standard[default_time_unit]*str_to_ureg_map[default_time_unit],
    })


ctx = {
    'km':  ureg_to_standard["km"]/ureg_to_standard[default_length_unit]*str_to_ureg_map[default_length_unit],
    'm':   ureg_to_standard["m"]/ureg_to_standard[default_length_unit]*str_to_ureg_map[default_length_unit],
    'cm':  ureg_to_standard["cm"]/ureg_to_standard[default_length_unit]*str_to_ureg_map[default_length_unit],
    'mm':  ureg_to_standard["mm"]/ureg_to_standard[default_length_unit]*str_to_ureg_map[default_length_unit],
    's':   ureg_to_standard["s"]/ureg_to_standard[default_time_unit]*str_to_ureg_map[default_time_unit],
    'sec': ureg_to_standard["sec"]/ureg_to_standard[default_time_unit]*str_to_ureg_map[default_time_unit],
    'min': ureg_to_standard["min"]/ureg_to_standard[default_time_unit]*str_to_ureg_map[default_time_unit],
    'h':   ureg_to_standard["h"]/ureg_to_standard[default_time_unit]*str_to_ureg_map[default_time_unit],
}

ctx.update({
    'sqrt': math.sqrt,
    'pi': math.pi,
})


def pint_eval(expression: str):
    print('evaluating', expression)

    expression = implicit_multiplication(
        expression.replace('^', '**'), list(str_to_ureg_map.keys()))

    print('parsed expr to', expression)

    if expression.count('->') == 1:
        evaluated = eval(expression.split(
            '->', 1)[0].strip(), {"__builtins__": None}, ctx).to(expression.split('->', 1)[1].strip())
    else:
        evaluated = eval(expression, {"__builtins__": None}, ctx)

    if type(evaluated) in [float, int]:
        return (str(round(evaluated, round_digits)))
    else:
        return pretty_exponents(format(evaluated)).replace('·', '×')


def clean_name(name: str):
    output = ''
    for c in name:
        if c.isalpha() or c.isdigit():
            output += c
        elif not c.strip() or c in ['-', '_']:
            output += ' '
    return output.lower()


def flatten_dict(d: MutableMapping, key_function=None, value_function=None):
    items = []

    stack = [d]
    while stack:
        current = stack.pop()
        for k, v in current.items():
            if isinstance(v, MutableMapping):
                [items.append((key_function(k) if key_function else k, value_function(v) if value_function else v)) for k, v in flatten_dict(v).items()]
            else:
                items.append((key_function(k) if key_function else k, value_function(v) if value_function else v))
                
    return dict(items)

def dict_apply_recursive(d: MutableMapping, key_function=None, value_function=None):
    processed = dict()
    for k, v in d.items():
        if isinstance(v, MutableMapping):
            processed[key_function(k) if key_function else k] = dict_apply_recursive(v, key_function, value_function)
        else:
            processed[key_function(k) if key_function else k] = value_function(v) if value_function else v

    return processed

def find_paths(d, target_key, target_value, current_path=None):
    if current_path is None:
        current_path = []

    for k, v in d.items():
        new_path = current_path + [k]

        if k == target_key and v == target_value:
            yield new_path

        elif isinstance(v, dict):
            yield from find_paths(v, target_key, target_value, new_path)



if __name__ == "__main__":
    # print(pint_eval('(3*2)(4*5)min'))
    # print(pint_eval('5km/s -> m/hour'))
    # print(pint_eval('5km * 675m -> cm**2'))
    # print(pint_eval('60m^2 / 5s'))
    # print(pint_eval('(60 m) / (5 s)'))
    # print(pint_eval('60(m*s)'))
    # print(pint_eval('(60)(m*s)'))
    # print(pint_eval('60kmcmmmcmm/s'))
    # print(pint_eval('60km**2cm**2/(m*s)'))

    # print(clean_name('8*8jkdjk^_jdk 89'))
    # import get_data
    # print(flatten_dict(get_data.composes()))
    print(flatten_dict( test_dict := {
        "a": {
            "b": 1,
            "d": {
                "e": 3,
                "f": 4
            }
        },
        "c" : 2
    }, str.upper, lambda x: x + 1))

    print(dict_apply_recursive(test_dict, str.upper, lambda x: x + 1))

