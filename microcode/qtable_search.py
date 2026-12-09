#!/usr/bin/env python3
"""Score the CORDIC loop's conventions against the article's published q table.

The article prints, for x = 0.73, the quotient bits of its worked table: ones
at i = 2, 4, 5, 13, 15.  That is independent source data -- 14 bits, not one
float -- so a convention that reproduces it is evidence, where one that only
reproduces log2(0.73) could be a coincidence.

Structural choices the listing leaves open:
  push   : the bit pushed at #1363 is the carry, or its complement
  store  : tmpC takes the sum when the carry is set, or when it is clear
  forced : #1361 sets bit 63 of the addend ("1 -> bit63"), or does not
  double : #1366 doubles tmpC always / only after a store / never
  shift  : #1360 shifts by the loop counter, or by that counter + 2
"""
import itertools
import sys

sys.path.insert(0, r"D:\Projects\codes\logarithm\microcode")
import mcsim

ARTICLE_ONES = {2, 4, 5, 13, 15}


class Conv(mcsim.Machine):
    def __init__(self, conv):
        super().__init__()
        self.conv = conv
        self.pushes = []
        self.stored = False

    def do_shift(self, body):
        # #1361 "shift R -> Breg/rnd, 1 -> bit63"
        if "-> bit63" in body and not self.conv["forced"]:
            bare = body.split("->", 1)[1].split(",")[0].strip()
            self.dp.write_operand(bare, self.dp.shifter)
            return
        return super().do_shift(body)

    def do_move(self, src, dst):
        # #1363 "sumreg sign -> cordic, shl"
        if dst.startswith("cordic"):
            bit = self.dp.get(src) & 1
            if self.conv["push"] == "not":
                bit ^= 1
            self.dp.r["cordic"] = ((self.dp.r["cordic"] << 1) | bit) & 0xFFFF
            return
        return super().do_move(src, dst)

    def cond(self, expr, negate):
        # #1364 tests sumreg[64]; "store=clear" swaps which way it branches
        if expr.strip() == "sumreg[64]" and self.conv["store"] == "clear":
            negate = not negate
        return super().cond(expr, negate)

    def step(self, ins):
        r = self.dp.r
        before = r["cordic"]
        if ins.addr == 1359:
            self.stored = False
        if ins.text == "shift tmpC R loopcount":
            delta = 2 if self.conv["shift"] == "+2" else 0
            if not 0 <= r["loopcounter"] + delta < 64:
                raise mcsim.NotModeled("shift by %d" % (r["loopcounter"] + delta))
            r["loopcounter"] += delta
            try:
                out = super().step(ins)
            finally:
                r["loopcounter"] -= delta
        else:
            if ins.addr in (1366, 1367) and self.conv["double"] != "always":
                if self.conv["double"] == "never" or not self.stored:
                    return False
            out = super().step(ins)
            if ins.addr == 1365:
                self.stored = True
        if ins.addr == 1363 and r["cordic"] != before:
            self.pushes.append((r["loopcounter"], r["cordic"] & 1))
        return out


def run(conv):
    m = Conv(conv)
    m.load_fyl2x(1.46, 0x3FFE)          # x = 0.73
    try:
        m.run(1257, stop_at=1410, max_steps=600)
    except (mcsim.NotModeled, mcsim.Runaway):
        return None
    return m.pushes


rows = []
for push, store, forced, double, shift in itertools.product(
        ("carry", "not"), ("set", "clear"), (True, False),
        ("always", "on-store", "never"), ("k", "+2")):
    conv = dict(push=push, store=store, forced=forced, double=double, shift=shift)
    pushes = run(conv)
    if not pushes:
        continue
    for c in range(4):
        implied = {k + c for k, b in pushes if b}
        rows.append((len(implied ^ ARTICLE_ONES), c, conv, sorted(implied),
                     len(pushes)))

rows.sort(key=lambda row: row[0])
print("article ones: %s  (%d scored configurations)" % (sorted(ARTICLE_ONES), len(rows)))
for dist, c, conv, implied, n in rows[:6]:
    print("  dist=%d i=k+%d pushes=%2d ones=%s\n        %s"
          % (dist, c, n, implied,
             " ".join("%s=%s" % (k2, conv[k2]) for k2 in
                      ("push", "store", "forced", "double", "shift"))))
print("\nexact matches: %d" % sum(1 for r in rows if r[0] == 0))
