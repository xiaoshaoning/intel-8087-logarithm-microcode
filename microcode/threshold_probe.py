#!/usr/bin/env python3
"""Ask what carry threshold the published quotient bits would require.

The divide loop computes, at shift k with tmpC = F,

    sum = F + (F >> k) + 2**63          the forced leading 1
    bit = 1  <=>  sum >= threshold      (condition 32, "reg bit 64")

so each cycle's expected bit constrains the threshold: a 1 requires
`threshold <= sum`, a 0 requires `threshold > sum`.  If one constant threshold
satisfied every cycle, that would be the frame; if the intervals conflict, the
threshold changes per cycle -- which is what an implicit exponent means.

Run it and you get an empty interval for every input and both bit polarities.
That is the evidence behind "no constant frame works" in README.md, and it is
also why the 176-pair sweep in qtable_search.py could never match: the required
1-bits have *smaller* sums than the required 0-bits, so the model's tmpC
trajectory is not the table's trajectory at all.

The table's bits are `conceptual` in the article's own words, so this is a
consistency check on the model, not an oracle for the chip.  The only
bit-exact per-cycle oracle in reach is FPTAN's, which check_datapath uses.
"""
import sys

sys.path.insert(0, str(__import__("pathlib").Path(__file__).parent))
import mcsim

#: The article's table for x = 0.73: quotient bits at i = 2, 4, 5, 13, 15.
#: The pseudo-multiply weighs a bit pushed at shift k with constant 16-k, so
#: those correspond to k = 14, 12, 11, 3, 1.
ARTICLE_ONES_AT_K = {14, 12, 11, 3, 1}

CASES = (("0.73", 1.46, 0x3FFE), ("0.8", 1.6, 0x3FFE), ("3.5", 1.75, 0x4000))


def operands(sig, exp):
    """-> [(k, tmpC)] recorded just before the adder runs at #1362."""
    m = mcsim.Machine()
    r = m.dp.r
    m.load_fyl2x(sig, exp)
    rows = []
    step = m.step

    def hooked(ins):
        if ins.addr == 1362:
            rows.append((r["loopcounter"], r["tmpC.frac"]))
        return step(ins)

    m.step = hooked
    m.run(1257, stop_at=1410, max_steps=600)
    return rows


def interval(rows, invert):
    """-> (lowest threshold that works, highest that works) or None."""
    low, high = 0, None
    for k, f in rows:
        total = f + (f >> k) + (1 << 63)
        want_one = (k in ARTICLE_ONES_AT_K) != invert
        if want_one:
            high = total if high is None else min(high, total)
        else:
            low = max(low, total)
    return low, high


def main():
    print("article's ones, in the model's shift k:", sorted(ARTICLE_ONES_AT_K))
    for name, sig, exp in CASES:
        rows = operands(sig, exp)
        print("x = %-5s %2d cycles, k = %s" % (name, len(rows), [k for k, _ in rows]))
        for invert in (False, True):
            got = interval(rows, invert)
            tag = "complement" if invert else "as published"
            if got is None or got[1] is None:
                print("   %-13s no 1-bits in range" % tag)
                continue
            low, high = got
            print("   %-13s %#x < T <= %#x   %s"
                  % (tag, low, high, "consistent" if high > low
                     else "empty: no threshold yields these bits"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
