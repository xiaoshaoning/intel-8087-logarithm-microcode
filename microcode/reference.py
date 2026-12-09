#!/usr/bin/env python3
"""The logarithm algorithm the microcode encodes, in exact decimal arithmetic.

This is the independent check on the microcode: same pseudo-division, same
Padé approximation, same base-2 conversion, but written from the article's
prose instead of from the datapath.  It reproduces the worked table printed in
the article and hits ~2**-64 accuracy, which is what the microcode is aiming
at; if this matches and the simulator does not, the gap is the datapath model,
not the algorithm.
"""
from decimal import Decimal, getcontext

getcontext().prec = 80

LN2 = Decimal(2).ln()
ONE = Decimal(1)


def log2(x: Decimal) -> Decimal:
    return x.ln() / LN2


def log2_cordic(x: Decimal, imax: int = 15):
    """Pseudo-divide x in (0,1), then pseudo-multiply the log constants.

    Returns (rows, total, estimate).  Each row is
    (i, factor, candidate_product, quotient_bit, log2_factor).
    """
    product = x
    rows = []
    total = Decimal(0)
    for i in range(2, imax + 1):
        factor = ONE + ONE / (2 ** i)
        candidate = product * factor
        q = 1 if candidate <= ONE else 0
        if q:
            product = candidate
            total += log2(factor)
        rows.append((i, factor, candidate, q, log2(factor)))

    # the CORDIC loop leaves a residual; the Padé [2,2] approximant of ln(1-r)
    # is (-6r+3r^2)/(6-6r+r^2), then convert to base 2
    r = ONE - product
    pade = (-6 * r + 3 * r * r) / (6 - 6 * r + r * r)
    estimate = pade / LN2 - total
    return rows, total, estimate


#: the table printed in the article, page 9 of the PDF
ARTICLE_TABLE = [
    (2, "1.250000", "0.912500", 1, "0.321928"),
    (3, "1.125000", "1.026563", 0, None),
    (4, "1.062500", "0.969531", 1, "0.087463"),
    (5, "1.031250", "0.999829", 1, "0.044394"),
    (6, "1.015625", "1.015451", 0, None),
    (7, "1.007812", "1.007640", 0, None),
    (8, "1.003906", "1.003735", 0, None),
    (9, "1.001953", "1.001782", 0, None),
    (10, "1.000977", "1.000805", 0, None),
    (11, "1.000488", "1.000317", 0, None),
    (12, "1.000244", "1.000073", 0, None),
    (13, "1.000122", "0.999951", 1, "0.000176"),
    (14, "1.000061", "1.000012", 0, None),
    (15, "1.000031", "0.999982", 1, "0.000044"),
]
ARTICLE_SUM = "0.454005"


def check_table():
    """Reproduce the article's worked table for x = 0.73, row by row."""
    rows, total, _ = log2_cordic(Decimal("0.73"))
    failures = []
    for row, (i, factor, product, q, logf) in zip(rows, ARTICLE_TABLE):
        if row[0] != i:
            failures.append(f"row order i={row[0]} vs {i}")
            continue
        # the article prints six decimals, rounding half away from zero
        if abs(row[1] - Decimal(factor)) > Decimal("5e-7"):
            failures.append(f"i={i} factor {row[1]} != {factor}")
        if abs(row[2] - Decimal(product)) > Decimal("5e-7"):
            failures.append(f"i={i} product {row[2]:.7f} != {product}")
        if row[3] != q:
            failures.append(f"i={i} q={row[3]} != {q}")
        if logf is not None and abs(row[4] - Decimal(logf)) > Decimal("5e-7"):
            failures.append(f"i={i} log {row[4]:.7f} != {logf}")
    if f"{total:.6f}" != ARTICLE_SUM:
        failures.append(f"sum {total:.6f} != {ARTICLE_SUM}")
    return failures, total
