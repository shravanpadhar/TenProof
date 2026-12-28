"""Deterministic maths. The model only names an operation and its inputs; it never does arithmetic."""
from decimal import Decimal, ROUND_HALF_UP

OPS = {
    "pct_change": (2, "percent"),    # [new, old]
    "difference": (2, "same"),       # [a, b] -> a - b
    "share_pct": (2, "percent"),     # [part, whole], e.g. a margin
    "sum": (None, "same"),
}


class CalcError(ValueError):
    pass


def run(op, inputs):
    """inputs: evidence dicts with 'value' (Decimal) and 'unit'. Returns (value, unit)."""
    if op not in OPS:
        raise CalcError(f"unknown operation {op}")
    count, out = OPS[op]
    if (count and len(inputs) != count) or len(inputs) < 2:
        raise CalcError(f"{op} received {len(inputs)} inputs")
    if len({i["unit"] for i in inputs}) != 1:
        raise CalcError("inputs have different units")
    v = [Decimal(str(i["value"])) for i in inputs]
    if op == "pct_change":
        if v[1] <= 0:
            raise CalcError("percent change needs a positive base")
        value = (v[0] - v[1]) / v[1] * 100
    elif op == "share_pct":
        if v[1] == 0:
            raise CalcError("division by zero")
        value = v[0] / v[1] * 100
    elif op == "difference":
        value = v[0] - v[1]
    else:
        value = sum(v)
    return value, ("percent" if out == "percent" else inputs[0]["unit"])


def fmt(value, unit, absolute=False):
    v = Decimal(str(value))
    if absolute:
        v = abs(v)
    sign, a = ("-" if v < 0 else ""), abs(v)

    def r(x, places):
        return f"{x.quantize(Decimal(1).scaleb(-places), ROUND_HALF_UP):,}"

    if unit == "percent":
        return f"{sign}{r(a, 1)}%"
    if unit == "USD/shares":
        return f"{sign}${r(a, 2)}"
    prefix = "$" if unit == "USD" else ""
    for size, word in ((10**12, "trillion"), (10**9, "billion"), (10**6, "million")):
        if a >= size:
            return f"{sign}{prefix}{r(a / size, 2)} {word}"
    return f"{sign}{prefix}{r(a, 0)}"
