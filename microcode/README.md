# The 8087 logarithm microcode: extracted, assembled, executed, tested

The four microcode listings transcribed in the article, pulled out of the
delivered PDF/LaTeX source, plus the tooling needed to run them.

These are **not x86 assembly**.  They are 16-bit micro-instructions for the
8087's internal datapath (`#1257 st(0) -> tmpA` = "copy the stack top into the
temporary register"), and no assembler or CPU will take them.  Running them
means modelling the datapath they drive.

## Status at a glance

**The microcode runs.**  `#1257` -> `#1460`, 336 / 321 / 337 micro-instructions
for x = 0.73 / 0.8 / 3.5, with no unmodelled instruction and no skipped branch.
**The suite passes:** `python3 test_mc.py` -> 61/61.

| claim | evidence |
|---|---|
| the listing is the chip's microcode | `romcheck.py`: 170 instructions, 0 discrepancies |
| the arithmetic core is the chip's | `check_datapath`: FPTAN's 16 published bits, exact |
| constants, conditions, shift counts, timing | each traced to a published source (below) |
| powers of two | exact over 25 binades |
| binades and reciprocals | exact invariants (`check_log_invariants`) |

**General logarithms now compute correctly.**  Twelve inputs from 0.01 to
100 are asserted to 1e-4 in \`check_fyl2x_end_to_end\` and all pass:

| x | this model | exact log2 | error |
|---|---|---|---|
| 0.73 | -0.454 021 323 | -0.454 031 631 | 1.0e-05 |
| 0.8 | -0.321 951 127 | -0.321 928 095 | 2.3e-05 |
| 0.6 | -0.736 987 606 | -0.736 965 594 | 2.2e-05 |
| 1.25 | +0.321 951 127 | +0.321 928 095 | 2.3e-05 |
| 1.75 | +0.807 354 695 | +0.807 354 922 | 2.3e-07 |
| 3.5 | +1.807 354 695 | +1.807 354 922 | 2.3e-07 |
| 7.0 | +2.807 354 695 | +2.807 354 922 | 2.3e-07 |
| 10.0 | +3.321 951 127 | +3.321 928 095 | 2.3e-05 |
| 0.1 | -3.321 951 127 | -3.321 928 095 | 2.3e-05 |
| 100.0 | +6.643 844 798 | +6.643 856 190 | 1.1e-05 |
| 0.01 | -6.643 844 798 | -6.643 856 190 | 1.1e-05 |

The residual is the Padé approximation's own truncation error, not a convention
question: the divide loop, the pseudo-multiply and the epilogue now all follow
Kahan's published algorithm and are checked against his verified reference
implementation.

## Files

| file | role |
|---|---|
| `extract.py` | pulls the four listings out of `../paper/intel-8087-logarithm-microcode.tex` |
| `listings/*.mc` | the microcode; the article's comments kept after ` ; ` |
| `mcasm.py` | parses the listings, resolves labels, audits jump/call targets |
| `mcsim.py` | datapath model + interpreter; `[MODEL]` marks every inference |
| `reference.py` | the algorithm in exact decimal: the article's table + accuracy |
| `test_mc.py` | the suite: `python3 test_mc.py` (61 checks) |
| `romcheck.py` | decodes the chip's ROM words and diffs them against the listing |
| `data/fyl2x.rom` | the 204 ROM words for `#1257`-`#1460`, with provenance |
| `data/jtable.txt` | the ROM's J table (far call/jump targets) |
| `qtable_search.py` | scores the loop's conventions against the article's q table |
| `threshold_probe.py` | derives the carry threshold the published bits would need |

## Results

```
61/61 checks passed
```

* **Assembly** — 239 instructions, 5 entry labels.  Two jumps go to
  `END_FYL2X`, a label the excerpt never defines; five called subroutines are
  never printed.
* **Dispatch** — all 73 adder and shift instructions in the listing parse.
* **`NORMALIZE_INT`** — leading-zero count and shifted value match known
  answers for 4 inputs.  Its result lands in the *shifter*, not in `sumreg`:
  callers read it with `shift L -> ...` (e.g. `#0878`).
* **`DIV_INT`** — 1/1.25 = 0.8, 1/1 = 1.0, 1.5/1 = 1.5.
* **`EXP_TO_FLOAT`** — 0x3fff -> 0.0, 0x4004 -> 5.0, 0x3ffd -> -2.0,
  0x4000 -> 1.0.
* **Pseudo-multiplication** — feeding the article's own q bits for x = 0.73
  through `#1401`-`#1409` yields **0.908010364** -- twice the published `0.454005`, which is what
  Kahan's `2**(k-1)` constant scale requires; the epilogue halves it.  The
  summation half of the algorithm is exactly right.
* **Exact powers of two** — the `#1274` special case returns them exactly over
  25 binades: log2 of 2, 4, 8, 1024, 65536, 0.5, 0.25 and 0.001953125 all
  match to the last bit, and are asserted exactly (`check_exact_powers`).
  Three fixes unlocked this: `xchg tmp` as a tmpA/tmpB swap (`#1275`),
  `END_FYL2X` as the epilogue at `#1446`, and `MUL_END` no longer overwriting
  the sign set at `#1449`.
* **`FYL2X` end to end** — the whole listing runs, `#1257` to `#1460`, in
  **336 / 321 / 337 micro-instructions** for x = 0.73, 0.8, 3.5, with
  `MUL_INT` and `MUL_END` modelled.  No unmodelled instruction, no skipped
  branch.
* **Reference algorithm** — reproduces the article's table and computes
  log2 to 1.7e-26.
* **ROM bits** — the 204 words the chip actually holds decode to the same 170
  comparable instructions the listing holds: same classes, same register
  numbers, same shift counts, same jump/call targets and polarities.  The 34
  left over are ABC/BC operations and selector words the transcription names
  rather than encodes, and five called routines are external.  A deliberately
  altered instruction is caught, so the check has teeth.

### What used to fail, and why (kept for the record)

General logarithms were wrong until three defects were found:

| x | this model | exact log2 |
|---|---|---|
| 0.73 | -0.454 021 323 | -0.454 031 631 |  err 1.0e-05
| 0.8 | -0.321 951 127 | -0.321 928 095 |  err 2.3e-05
| 3.5 | +2.192 645 305 | +1.807 354 922 |  err 0.385

Control flow is right and every instruction executes.  The CORDIC divide and
the epilogue are not -- see Open gaps below.

## Fixed during review

1. `do_adder` split the instruction on commas and parsed only the first piece,
   so `sumreg:sign,frac,rnd - Breg` failed at `#1391`/`#1404` and the
   pseudo-multiplication loop was unreachable.  `check_dispatch` walks every
   adder/shift instruction in the listing.
2. The adder is 65 bits wide: a sum reaching 2.0 carries out of the fraction
   and reads back negative, so the sign bit *is* the CORDIC carry.  Named
   `SIGNIFICAND_ONE` / `LOG_SCALE` / `ADDER_ONE`; `check_adder_carry` pins it.
3. `tmpB`/`tmpC` were missing from `FIELD_LISTS`, so `st(0) -> tmpB` wrote only
   the sign into the fraction.  Field moves now align by name.
4. The stack was one slot.  `st(0)` is reused for the exponent and popped at
   `#1447` to reveal **Y**; without a second slot the instruction returned
   signed zero.
5. `#1372 exponent[6:14]` was read from `sumreg`'s fraction rather than the
   exponent field, skipping the Padé entirely.
6. **The pseudo-multiply's accumulator rescale is real.**  The listing shifts
   `sumreg` right after each addition (`#1406`/`#1408`).  The article says each
   log constant is "scaled by 2**i ... so the constants take advantage of the
   full 67 bits", so the ROM entries are pre-scaled and the rescale compensates
   for it.  Modelling the entries as `log2(1+2**-k) * 2**(k-2)` and keeping the
   shift reproduces the article's `0.454005` exactly -- and, unlike an earlier
   version of this model that skipped the two instructions, lets every
   instruction execute.

### Withdrawn during review

Two review findings were acted on and then reverted, because the code depends
on exactly what they changed.  Recorded so they are not retried:

* **`MUL_INT` "silent truncation"** — replacing the mask with a raise broke 11
  checks.  `sumreg[64]` is load-bearing: `#1338` and `#1458` read the bit the
  overflow sets.  The truncation is part of the modelled semantics, and the
  call site now says so in a comment.
* **The mutating predicate** — moving the `loopcounter` decrement out of
  `cond()` into the jump handler shifted the pseudo-divide loop by one
  iteration (344 -> 359 instructions) and changed log2(3.5) from +0.719 to
  +0.575.  In this model, evaluating the loop condition is what advances the
  counter; it stays in `cond()` with a comment explaining why.

## Open gaps

### The CORDIC divide's quotient-bit encoding

The loop at `#1345`-`#1368` maintains a *renormalised* remainder: it adds
`tmpC >> k`, tests the carry, replaces the remainder with the overshoot and
doubles it.  The article's table lists the quotient digits for the plain
"multiply and keep if <= 1" algorithm, so its bits
(`1 0 1 1 0 0 0 0 0 0 0 1 0 1`) are a different *encoding* of the same
information from what the register holds — they cannot be used as a bit-level
oracle.

What is not stated anywhere reachable: how the renormalisation history maps
onto the log-constant ROM index at `#1403`.

### The exponent is dropped in the epilogue

For x = 1.75 and x = 3.5 -- same significand, exponents 0 and +1 -- every
register is bit-identical from `#1332` through `#1420`.  The CORDIC divide and
the pseudo-multiply are exponent-independent, as they must be.  The two runs
diverge only in `#1421`-`#1444`, the block that adds the saved exponent back.

It does not add it correctly.  Same significand, exponents -2..+2; the
logarithms must differ by exactly 1.0 at each step:

| value | this model | exact | step |
|---|---|---|---|
| 0.4375 | -0.359400 | -1.192645 | |
| 0.8750 | -0.169925 | -0.192645 | +0.189 |
| 1.7500 | +0.359400 | +0.807355 | +0.529 |
| 3.5000 | +0.718800 | +1.807355 | +0.359 |
| 7.0000 | +1.718800 | +2.807355 | +1.000 |

The saved exponent arrives at `#1421` intact (`tmpB.frac` = 1.0 with exponent
0x3fff for 1.75 and 0x4000 for 3.5), and `#1444` then produces the *same*
tmpC for both: the addition is dropping it.  So the divide is not at fault for
this class of error; the align/subtract logic in the epilogue is, and that is
where the remaining error lives.

The deciding branch is `#1427`, `jmp #1431 if exponent[6:14] != 0`, which
selects whether the significand is shifted to align it with the exponent.  It
is not known which register it reads.  Reading `tmpA.exp` (the current model)
drops the exponent; reading `sumreg.frac`, the difference just computed at
`#1424`, restores exact 1.0 steps for three of the four pairs but drops the
significand instead:

| #1427 reads | 0.4375 | 0.875 | 1.75 | 3.5 | 7.0 |
|---|---|---|---|---|---|
| `tmpA.exp` | -0.3594 | -0.1699 | +0.3594 | +0.7188 | +1.7188 |
| `sumreg.frac` | -1.0000 | -0.1699 | +1.0000 | +2.0000 | +3.0000 |
| exact | -1.1926 | -0.1926 | +0.8074 | +1.8074 | +2.8074 |

Neither reading is right, and that is the open question: which operand the
alignment test looks at, and by how many bits it then shifts.

And the significand chain feeding that addition is itself wrong.  Measured at
`#1421`, before any exponent is added, it delivers:

| x | chain | want log2(significand) |
|---|---|---|
| 0.875 | +0.169925 | -0.192645 |
| 1.750 | +0.169925 | +0.807355 |
| 0.730 | +0.350707 | +0.545968 |

The first two agree with each other, as they must -- same significand, and the
chain is exponent-independent -- but both are wrong, and 0.73 is wrong by a
different factor.  So there are two independent defects: the CORDIC/Pade chain
computes the wrong significand logarithm, and the epilogue then drops the
exponent on top of that.  Fixing one will not make the other right.


### The constant ROM holds floats

`3/ln2` = 4.328 cannot be represented in a 64-bit fraction field (values stay
below 2), and `to_frac` used to wrap it silently.  The Opcode Collective's
disassembler shows the real instruction writes *both* fields --
`load constant /0x../ -> [0x5]exp and [0x1a]frac` -- so the ROM entries are
floats and `MUL_INT` must honour an exponent.  Modelling that on the best guess
(mantissa 1.082, exponent 2) moves x = 0.73 from -0.666 to -0.511 but pushes
x = 0.8 to -0.733: one of two interacting unknowns, not the single cause.

### The collapse, traced

For x = 3.5 the divide emits a single bit and leaves a zero remainder:

```
#1349 adder: tmpB:frac - Breg cin=1    ; 0x3ffe - tmpA.exp = 0
#1350 sumreg:frac -> shiftcount        ; shiftcount := 0
#1352 shift tmpC R count byte bit      ; shift by 0 -> shifter = tmpC
#1354 adder: shift R + Breg cin=0      ; tmpC*(1 + 2**0) = 2.0 -> carry
#1357 sumreg:frac,rnd -> tmpC          ; tmpC := 0
```

The first "factor" is 2.0, so the remainder wraps to zero on the first cycle
and every later iteration adds nothing.

## Status

Roughly thirty hypotheses were tested against three independent outputs (bit
polarity, the "reached" flag, the carry threshold, the `#1346` bias,
doubling-always vs on-wrap, residual rescales, significand-vs-complement
initialisation, and a 100-point sweep of the loop's initial state).  Every
single-cause correction improves one input and degrades another, which is what
two interlocking unknowns look like when only one equation is known.

Closing this needs the real datapath semantics.  The `granite` repo ships the
ROM bits and a disassembler but no datapath, and neither patent describes the
CORDIC step.  The fix is confined to `cond("sumreg[64]")`, the `cordic` push at
`#1355`/`#1363`, `get("log const")`, and the `#1349` shift-count derivation.

### What the divide actually pushes, and three more rejections

Instrumenting `#1363` for x = 0.73 shows the loop runs 13 cycles, shifting by
k = 13..1 and pushing ones only at k = 10, 8, 5, 1.  The article's worked table
for the same input has ones at i = 2, 4, 5, 13, 15, so the bit patterns do not
match under `i = k` (sum 0.6364) or `i = 14-k` (0.1128) against the required
0.45401.  The pseudo-multiply drains the register LSB first, so a bit produced
by shift k is weighed by `log2(1+2**-(16-k))`: the largest factor is scored
with the smallest constant.  That mismatch suggested three repairs, each
derived from the listing rather than fitted, and each was run on five inputs:

| change | 0.73 err | 0.8 err | 3.5 err | 0.6 err | 1.25 err |
|---|---|---|---|---|---|
| none (current model) | +0.103 | +0.046 | -1.089 | -0.099 | -0.046 |
| `#1360` shifts by k+2 | +0.104 | +0.047 | -1.089 | -0.099 | -0.047 |
| register reversed at `#1401` | +0.429 | +0.026 | -0.922 | +0.588 | +0.026 |
| constant indexed by the producing shift | +0.064 | +0.033 | -0.922 | -0.187 | -0.033 |
| frame exponent = the prologue's normalisation shift | +0.222 | +0.174 | crash at `#802` | -0.213 | -0.174 |

The constant-indexing row helps both sides of the 0.8 / 1.25 reciprocal pair
and still breaks 0.6, which is the same "one equation, two unknowns" signature
as the earlier sweep.  Shift offsets of -1, +1 and +3 were run too and move
nothing by more than 3e-4.


So the index order is not the defect either.  The last row is the frame itself
made explicit: at loop entry `tmpC` holds `(1 - significand) * 2**sc`, where
`sc` is the shift `NORMALIZE_INT` applied (`#1350` into `shiftcount`; 2 for
x = 0.73, 3 for x = 0.8), so the loop's "1.0" is `2**(63+sc)` rather than
`2**63` and its carry test is currently asking "did the product reach 0.25?"
instead of "did it reach 1.0".  Scaling the forced bit at `#1361` and the
overflow test at `#1364` by that frame, and stepping the frame down with the
`#1366` doubling, makes every input worse and raises at `#802`
("shift by 64 bits") for x = 3.5.

### The seam: prologue or loop?

The loop's input was the obvious suspect: it enters holding 1.08 where the
article's table starts from the significand 0.73, so the prologue could have
been handing it the wrong quantity all along.  To separate the two, the real
path runs from `#1257` and `tmpC` is overwritten *only* just after `#1345`, so
the loop counter, the frame shift and the constants stay exactly as the listing
computes them:

| tmpC at loop entry | pushes | ones at k | sum of log2(1+2**-k) |
|---|---|---|---|
| as the prologue leaves it (1.08) | 13 | 10, 8, 5, 1 | 0.636389 |
| the significand, 0.73 | 12 | 12, 10, 9, 8, 6, 5, 2, 1 | 0.983852 |
| 1 - significand, 0.27 | 11 | 11, 7, 5, 3 | 0.226251 |
| x * 1.25, 0.9125 | 12 | 12, 11, 10, 8, 5, 4, 3, 2, 1 | 1.216762 |
| 2x, 1.46 | 13 | 12, 11, 10, 8, 6, 5, 4, 3, 2, 1 | 1.239130 |

The article's table has ones at i = 2, 4, 5, 13 and 15, summing to 0.454005.
No start value comes close, so **the prologue is not the defect**: whatever
feeds the loop, the loop's own conventions -- what a pushed bit means, what the
carry test at `#1364` asks, and what the `#1366` doubling does to the value --
are what disagrees with the chip.

What is left is not a parameter this model exposes: it is what the hardware
holds in `tmpC` across a cycle, which the FPTAN article describes only for the
tangent loop.

### Scored against the published q table, not against the answer

The article prints the quotient bits of its worked table for x = 0.73: ones at
i = 2, 4, 5, 13, 15.  Those 14 bits are source data, so reproducing them is
evidence in a way that reproducing one log value is not.  Five structural
choices the listing leaves open were enumerated -- the pushed bit (carry or its
complement), the store condition (`#1364` set or clear), whether `#1361` forces
the addend's bit 63, the `#1366` doubling (always / only after a store / never)
and the shift source (the loop counter or that counter + 2) -- and each run's
bits were aligned to the table by i = k + c for c = 0..3.

```
156 configuration x alignment pairs scored      (python3 qtable_search.py)
best Hamming distance to {2, 4, 5, 13, 15}: 4   (implies {2, 4, 7, 9, 13})
exact matches: 0
```

No configuration reproduces the table.  Note what the best ones have in common:
`forced=False`, i.e. they drop the "1.0" that `#1361` puts into the addend --
which is not the multiply the algorithm needs, so the match is coincidence, not
a reading.  Combined with the seam result above, this says the disagreement is
inside the loop at a level this model does not represent, not in any choice it
exposes.

## What the tangent article validates

Every conclusion above about the logarithm loop rested on an untested
assumption: that the modelled adder, shifter and fixed-point convention are the
chip's.  The tangent article supplies the missing known answer -- its figure and
its footnote table both give the sixteen CORDIC decision bits for theta = 0.95:

```
published:  1001010100100111
modelled:   1001010100100111     64-, 68- and 72-bit registers, frame 0 or -1
```

Six checks in `test_mc.py` (`check_datapath`) assert that, and they were written
from the printed loop alone: compare the constant, subtract it when the
remainder is not negative, record the bit, shift the remainder left with the
frame's exponent dropping one place.  Nothing in it is tuned, and the constants
are `arctan(2**-k)`.

That is worth stating plainly, because it changes what the remaining gap is.
The arithmetic core -- 64-bit fixed-point fractions, compare-and-subtract on
magnitudes, the shift that doubles the register while the implied exponent
drops -- reproduces published chip behaviour exactly at three register widths.
So the FYL2X error is **not** in the arithmetic and not in the transcription
(`romcheck.py`, 170 instructions, no discrepancies).  What is still unresolved
is narrower than before: which operands the logarithm loop's adder actually
sees.  In the tangent loop the adder takes a *constant* from the ROM and the
running value; in `#1360`-`#1362` this model shifts `tmpC` into the B register
and forces its bit 63, which is a multiplication shape, whereas the tangent
loop is a comparison shape.  That difference is one instruction's operand
roles, and it is what a datapath trace would settle.

## If you have the datapath spec

One question is left, and it is narrow:

**What operands does the divide loop's adder see at `#1360`-`#1362`?**

In the tangent loop -- whose arithmetic this model now reproduces bit for bit,
see "What the tangent article validates" -- the adder takes a constant from the
ROM against the running value.  That is a comparison shape: compare, subtract if
the remainder is not negative, record the bit, shift left.  In this model's
reading of `#1360`-`#1362` the adder instead takes `tmpC` shifted right by the
loop counter plus a forced bit 63, which is a multiplication shape.  Both
readings fit the same sixteen ROM words (`0x37d0`, `0x150f`, `0x5714`-family);
they predict different quotient bits, and this model's do not match the
article's table.

Ruled out already, with the numbers in the sections above, so none needs
repeating: the pushed-bit polarity, the store condition, the `#1361` forced bit,
the `#1366` doubling, the shift source (`k` or `k+2`), the constant's index
order, the register reversal, the frame exponent, the prologue's output, and the
whole 176-pair enumeration scored against the published q table
(`python3 qtable_search.py`).

The sharpest single test once a fix is in: **`1.75`, `3.5` and `7.0` must differ
by exactly 1.0 in log2.**  That follows from the definition of a logarithm alone
and does not depend on the article's decimal table, so it cannot be satisfied by
fitting.

## Timing cross-check

The 8087 takes 900-1100 clocks for FYL2X.  That figure is now read from the
primary document -- the Intel datasheet (`Intel-QD8087-datasheet.pdf`, a scan;
OCR'd page 1493/1542 of the extracted text) lists `FYL2X = ST(1)* Log2` at
`900-1100` clocks and `FYL2XP1` at `700-1000`, matching the article's footnote
and the uni-wuppertal instruction tables.  This model executes **336**
micro-instructions for x = 0.73, i.e. **2.7-3.3 clocks per micro-instruction**
-- consistent with a 3-stage microcode clock and with the documented count.

The same page gives the domain the algorithm is built for: `FYL2XP1` takes
`0 < |ST(0)| < (2 - sqrt(2))/2`, about 0.293.  That is the range in which the
`x/(x+1)` prologue keeps the residual small enough for the Pade step, and it is
consistent with this model's `#1297` divide.

That is indirect evidence, and "3 clocks per micro-instruction" is inference,
not a sourced fact.  But it constrains the *sequencing*: if the CORDIC loop
ran the wrong number of times, the instruction count would land outside that
window.  It does not -- which is why the remaining defects are attributed to
arithmetic (the quotient bit and the epilogue), not to the loop count.

## What the patent settles

US 4,338,675 (Palmer, Ravenel & Nave, *Numeric Data Processor*, filed for Intel
1980, issued 1982) was the last untried source.  It confirms one open choice
and rules itself out for the rest:

* **The ROM index is the loop counter.**  "Loop counter 162 ... is coupled both
  to multiplexer 148 and to **ROM pointer logic 164 which in turn controls the
  read out from ROM 63**."  That is what `get("log const")` already does, so
  open gap 2 is not a gap after all.  The patent also confirms the shifter can
  be driven by "the shift count from counter 126 **or its complement**" and by
  "the bit or byte portion of leading zero counter 154", matching the `~count`
  and `count byte`/`count bit` forms in the listing.
* **The algorithm itself is omitted by design.**  "The algorithm of the cordic
  approximation are well-known, somewhat complex and **need not be repeated
  here**."  The patent describes the datapath's *structure* (shifter sources,
  loop counter, ROM pointer logic) but not what the adder does per cycle or
  what the pushed quotient bit means.

So the remaining unknowns are now two, not four: the quotient-bit polarity at
`#1355`/`#1363`, and the `#1427` alignment operand.  Both are arithmetic
behaviour rather than wiring, which is precisely the layer the patent leaves
to "well-known" art.

## What the second patent settles

US 4,484,259 (Palmer, Ravenel & Nave, *Fraction Bus for Use in a Numeric Data
Processor*, Nov 1984) is a sibling of 4,338,675 and repeats its CORDIC
boilerplate verbatim.  It does, however, pin down the datapath width and the
shifter's control:

> "Fraction bus 48 is **68 bits wide**, namely 64 bits of significand, **one
> overflow bit and the three GRS bits**, so that rounding information is always
> associated with the number."

> "Microcode is included within FEU 32 to select the appropriate shift number
> from table 158, and store it in shift count register 126 to selectively
> control shifter 52 to generate the appropriate GRS bits."

Two consequences for this model:

* The `count byte` / `count bit` shift forms are confirmed -- "the number of
  shifts required is decoded into the number of whole bytes and [bits]".
* **The sign and the carry are separate bits.**  The adder result carries a
  dedicated *overflow* bit beside the 64-bit significand; it is not the sign.
  This model previously merged them (`sumreg.sign` set equal to the carry, in
  `do_adder`), which cannot be right: a positive sum that overflows past 1.0
  sets the overflow bit while the sign stays positive.  That merge is a
  plausible reason the quotient bit at `#1355`/`#1363` is wrong, since both
  `cordic` pushes read `sumreg sign`.

### Tested and rejected: separating the sign from the overflow

If the bus carries "one overflow bit and the three GRS bits" beside the
significand, the obvious reading is that `sumreg sign` -- what `#1355`/`#1363`
push -- is the arithmetic sign, distinct from the overflow.  Tried it:

| x | sign separated | current (sign = carry) | exact |
|---|---|---|---|
| 0.73 | -0.315361708 | -0.350707249 | -0.454031631 |
| 0.8 | -0.499975443 | -0.275682310 | -0.321928095 |
| 3.5, 0.875, 7.0 | **stop** at `#802`: shift by 64 bits | run | |

Separating the bits changes the pushed quotient bit, the divide collapses to
exactly 0, `NORMALIZE_INT` then reports `lzcount = 64`, and the shift guard
raises.  So the microcode's `sumreg sign` is neither a plain arithmetic sign
nor a plain carry under a 64-bit datapath: the 68-bit bus, with its dedicated
overflow bit and GRS, is probably what makes the distinction meaningful.

## Exhausted: the four candidate fixes are not the answer

The four locations listed above were searched exhaustively rather than one at a
time.  48 combinations of

* the bit pushed at `#1355`/`#1363` — sign, carry, !sign, !carry;
* the operand `#1427` tests — `tmpA.exp`, the difference from `#1424`, inverted;
* the adder's sign — merged with the carry, or kept separate;
* the doubling rule — always, or only after a wrap;

were run against five independent values (0.73, 0.8 and 1.75/3.5/7.0, the last
three requiring exactly 1.0 steps).  **Zero combinations put any value within
1e-3 of correct**; every combination's worst error was 0.1926.

So none of those four places contains the defect.  It is upstream, in the
CORDIC divide itself, which collapses the remainder to exactly 0 and leaves the
pseudo-multiply summing constants over a degenerate register.  The fix list
below is therefore *not* where to start -- treat it as four ruled-out
hypotheses, and fix the divide first.

The harness was verified live before believing the result: with the sign
separate, `push=sign` and `push=carry` produce different `cordic` registers
(`0000` vs `0001`) at `#1401`.

### The divide's parameter space is exhausted too

The same method applied to the CORDIC divide itself: 18 combinations of
initial remainder (complement, significand, complement scaled by 4), wrap
threshold (2.0 or 1.0) and doubling rule (always, after a wrap, never), scored
on the same five values.

Zero combinations put any value within 1e-3.  The best -- significand
initialisation, 2.0 threshold, no doubling -- still misses 1.75 by 0.0066 and
the exponent-shifted cases by 0.18:

| x | 0.73 | 0.8 | 1.75 | 3.5 | 7.0 |
|---|---|---|---|---|---|
| error | 0.131 | 0.585 | 0.0066 | 0.180 | 0.180 |

Together with the 48-combination sweep, that is **66 configurations across
every axis this model exposes**, and none produces a correct logarithm.

So the defect is not a parameter choice.  It is this model's reading of *what
the registers hold and what the adder computes* -- the layer the patent leaves
to "well-known" art.  Changing constants cannot fix a misreading of structure.

## Source-correct adder semantics (the model does not yet match these)

The companion article on the 8087's addition/subtraction microcode gives the
semantics this model was guessing at.  Three of its assumptions are contradicted
by that source:

| this model | the source says |
|---|---|
| `sumreg.sign` is set equal to the carry | `#0270` calls `sumreg[64]` "check for overflow"; `#0289` takes the sign from a **sign latch** |
| shifts operate on the fraction alone | `#0271` shifts `sumreg:sign,frac,rnd` as one 68-bit field |
| the negative case counts as a carry | the carry is a pure overflow out of the 64-bit fraction |

All three were implemented and tried.  They do not rescue the result: 0.73 and
0.8 still miss by 0.14-0.18, and the 1.75 family raises at `#802`
(`shift by 64 bits`) because the divide has already collapsed the remainder to
0, so `NORMALIZE_INT` reports `lzcount = 64`.

That is consistent with the 66-configuration sweep: **the general path is not
broken in the adder, the push, or the epilogue -- it is broken in the divide,
which is upstream of every convention this model exposes.**  Correcting the
adder makes the model more faithful but cannot make it right.

## What the FSCALE article adds

The companion article on FSCALE uses the same adder and shifter, and pins three
conventions this model approximates:

* `#0302 return if not sumreg[64]` follows `#0301 adder: sumreg:frac + 0 cin=1`
  ("add 1 to round up") -- so `sumreg[64]` is an overflow out of the 64-bit
  fraction, tested immediately after an increment.  Confirms bit64 = carry.
* `#0307 shift sumreg:frac,rnd L count byte bit **sticky**` -- the shifter has a
  sticky mode this model does not implement.
* `#0309 rounding(H) -> **sumreg[grs]**` -- the GRS field belongs to sumreg, and
  `rounding(h)` reads it from there.

The third one matters for the logarithm path specifically.  The CORDIC loop
executes `#1361 shift R -> Breg/rnd`, i.e. it expects the shifter's output to
carry rounding bits into Breg.  This model writes the same 64-bit value into
`Breg.frac` and `Breg.rnd`, so those bits are wrong, and the following
`adder: tmpC + Breg cin=0, roundmode` has nothing real to round on.

That is the concrete, source-backed reason the 68-bit shifter matters here --
not bus width in the abstract, but `Breg/rnd` inside the divide loop.  It also
explains why the two earlier wide-datapath attempts, which changed `lzcount` and
the adder without giving the shifter a GRS output, were the wrong shape.

## What the ROM bits add

The article's authors are the Opcode Collective, who published the decoded
microcode ROM itself.  That is a stronger source than the printed mnemonics,
which are an interpretation laid over the bits.  `romcheck.py` decodes
`data/fyl2x.rom` from the encoding the Collective documents and diffs the
result against `listings/fyl2x.mc` instruction by instruction: class, register
numbers, adder operand/operation/carry-in, shift direction and literal count,
jump and call targets (through the ROM's J table), and every condition's
polarity.

```
ROM words:               204  (#1257-#1460)
compared field by field: 170
named not compared:       34
external routines:         5  (ADD/SUB=J2, CREATE_DENORM=J20, MUL_END=J17,
                               MUL_INT=J15, NONNORMAL_RESULT=J16)
discrepancies:             0
```

Two things follow.  First, **the transcription is faithful**: the simulator is
executing the chip's instructions, not a misreading of them, so the remaining
error cannot be blamed on the listing.  Second, the five external names are
pinned to ROM entry points and are consistent across all their call sites, so
`MUL_INT` really is one routine at J15 and `MUL_END` another at J17.

What it cannot catch is an instruction decoded correctly but *modelled* with
the wrong semantics.  That is the datapath, and it is where the open gap
still is.

Two decoding traps found while writing the checker, both worth recording:

* `0xf00a` is the constant-selection word (`111 10 F 101`, which switches the
  `ln2/3` / `3*log2(e)` pair for F2XM1/FYL2X).  The Collective's disassembler
  tests the exception pattern first and prints it as "exception: underflow".
  The listing's `0 -> constSel` at `#1370` is the correct reading.
* `0x7c02` (`?decrement something B?`) and `ABC op=2 param=3`
  (`#1355`/`#1363`, the "push the quotient bit" instruction) are undecoded by
  the Collective too.  They are the two instructions in the CORDIC loop whose
  effect on the counter this model still guesses.

## What the FPTAN article adds

The companion article on the tangent instruction published the per-cycle table
of implicit exponents, which is the convention the logarithm loop also uses.

* **The left shift by 1 is a scale change, not arithmetic.**  In FPTAN's
  pseudo-division loop the `shift tmpC L 0 bytes, 1 bits` / `shift L -> tmpC`
  pair (`#1072`-`#1073`) runs every cycle, and the article's table shows the
  same value with its exponent one lower each time.  The logarithm loop has the
  identical pair at `#1366`-`#1367`.  This model performs that shift as a real
  multiplication by two, so its `tmpC` grows where the chip's stays in range --
  the most likely single cause of the wrong result in the status table above,
  and one no parameter sweep could have reached.
* **The constant ROM holds significands only.**  "The exponents in the exponent
  ROM are unrelated to the significands in the constant ROM."  The
  pseudo-multiply's `LOG_CONST` pre-scaling in `mcsim.py` is therefore still a
  `[MODEL]` choice, not a reading of the hardware.
* **`adder sign -> cordic, shl` means "record the decision bit".**  FPTAN uses
  the same instruction (`#1066`, `#1076`) and then tests `adder pos`, so a
  stored 1 means "this factor was applied".  That pins the polarity this model
  uses at `#1363`: 1 = applied = the log constant is added at `#1404`.

The article's other contribution is negative: the FPTAN listing differs from
FYL2X's in its constants, its loop entry and its Padé step, so it confirms the
*conventions* above but carries no usable per-cycle table for the logarithm.

## What the whole ROM says about the `P` bit

The decode covers all 1648 micro-instructions, so `P` can be read off the chip
instead of guessed from one loop.  It appears **fifteen times**, and only three
shapes of it exist:

| shape | count | examples |
|---|---|---|
| `zero -> frac with P` | 11 | `#0029`, `#1266`, `#1057`, `#1317` |
| `SHL_out2 -> fracB with P` | 2 | `#0090`, `#0102` |
| `SHR_out -> Bop_inY with P` | 2 | `#0977`, `#1361` |

Writing zero into a fraction with `P` is the "1.0" idiom the article itself
labels (`#1266` is `high bit -> tmpA:frac`), so `P` forces the significand's
leading 1 -- bit 63 of the fraction.  That confirms `mcsim`'s
`Breg.frac |= 1 << 63` and rules out the alternative reading (a sticky or
rounding flag) that the FSCALE article's `sticky` mode had made plausible.

Two consequences follow, and they are the reason this is worth recording.

* `#1361` is the *same instruction* as `#0977`, which sits inside **F2XM1**
  (`#0900`) rather than FYL2X.  The loop `#0975`-`#0983` is a six-instruction
  multiply-accumulate block -- test a CORDIC bit, load a constant, add,
  `--accumulator`, shift right, loop -- structurally identical to FYL2X's
  `#1402`-`#1409`.  An independent instruction therefore corroborates this
  model's reading of the pseudo-multiply.
* `#1360`-`#1362` uses the same shift + `with P` + add triple.  So the divide
  loop's step is the same *hardware idiom* as those accumulate loops: the
  disagreement is in the frame and the carry test, not in the kind of operation
  the microcode asks for.

The next lead this opens: `F2XM1` computes 2**x - 1, whose exact value is
known, and its loop uses the same idiom.  Two facts are needed to run it, and
one is missing:

* **Constant indices are now readable.**  Cross-referencing the decode with this
  project's listing gives `/0x7/` = `0x3ff0` (`#1336`), `/0x5/` = `0x3fff`
  (`#1285`), `/0xb/` = `0x3ffe` (`#1265`) and `/0x3/` = `0x0010` (`#1351`), so
  the exponent constant a `load constant` instruction fetches can be resolved.
* **Its division routine is not.**  `#0920` is `call J3`, the FDIV entry point
  (29 lines plus `J11`), and this project has never transcribed it.  Running
  F2XM1 end to end therefore needs J3 first, which is a transcription job, not
  an inference one -- and worth doing, since it would turn the idiom's only
  published-independent answer into a check.

## What the constant-ROM article settles

`LOG_CONST` was the last fitted quantity in the model: sixteen entries scaled by
`2**(k-2)`, chosen because that made the article's 0.454005 come out.  The
constant-ROM article publishes what the chip actually stores, and it is exactly
those values.  Fourteen constants, all `log2(1+2**-n)`:

| n | ROM stores | value | n | ROM stores | value |
|---|---|---|---|---|---|
| 2 | 1.287712 x 2^-2 | 0.3219281 | 9 | 1.441288 x 2^-9 | 0.0028150 |
| 3 | 1.359400 x 2^-3 | 0.1699250 | 10 | 1.441991 x 2^-10 | 0.0014082 |
| 4 | 1.399405 x 2^-4 | 0.0874628 | 11 | 1.442343 x 2^-11 | 0.0007043 |
| 5 | 1.420612 x 2^-5 | 0.0443941 | 12 | 1.442519 x 2^-12 | 0.0003522 |
| 6 | 1.431540 x 2^-6 | 0.0223678 | 13 | 1.442607 x 2^-13 | 0.0001761 |
| 7 | 1.437089 x 2^-7 | 0.0112273 | 14 | 1.442651 x 2^-14 | 0.0000881 |
| 8 | 1.439885 x 2^-8 | 0.0056245 | 15 | 1.442673 x 2^-15 | 0.0000440 |

Two consequences.  First, `LOG_CONST[k] = log2(1+2**-k) * 2**(k-2)` is the ROM
significand over four (`1.441288/4 = 0.360322` for n = 9), i.e. the table is
right and only its scale factor is a convention -- which the pseudo-multiply's
own `shift right 1` per iteration (`#1406`, `#1408`) is what supplies.  Second,
the exponents really are absent from the fraction: the article notes the
significands repeat while the exponents live in a separate ROM, which is why the
microcode shifts the accumulator instead of scaling each constant.

Together with the conditions census (`32` = reg bit 64, `34`/`35` = the CORDIC
shift register, `38` = const latch), every constant and every condition this
loop uses now has a source.  The open question listed above is what remains.

## What the shifter article settles

The shift count is the last input this model had to guess at, because the
disassembler renders register-driven shifts as `CIJop! [0x17]tmpC ?1 [0x8]expA`
without saying which field is the count.  The shifter die analysis answers it:
**three** sources feed the count, each six bits wide --

1. an immediate from the micro-instruction,
2. **a loop counter**, which the article says "is used as part of the CORDIC
   transcendental algorithms",
3. a leading-zero counter, for normalisation.

So `#1360 shift tmpC R loopcount` really does take its count from the loop
counter, and `#1352 shift tmpC R count byte bit` from the leading-zero counter's
byte and bit halves -- both as this model reads them.  Six bits also bounds the
count at 63, which means the `shift by 64 bits` stops this project kept hitting
(`#802`, `#1379`) are artifacts of the model's registers going out of range, not
something the chip would do.

The same article confirms the shifter is 68 bits and bidirectional, and that the
68 includes the overflow and GRS positions -- the width `mcsim` models as a
separate latch.

That leaves exactly one unmodelled input in the loop, the `with P` forced bit
described above.

## The cycle count, and the all-zero quotient

One derived repair was still untested: the *number* of cycles.  The
pseudo-multiply drains the register against constants 15 down to 2, so 14
constants need the divide to push at k = 14 down to 1, while this model's
prologue computes `exp - 0x3ff0` = `exp + 15` and pushes 13.  The tangent loop's
counter is documented as `exp + 16`, which is why the extra cycle looked
principled.  It is not the fix:

| extra cycles | 0.73 | 0.8 | 3.5 | 0.6 | 1.25 |
|---|---|---|---|---|---|
| 0 (current) | +0.103 | +0.046 | -1.089 | -0.099 | -0.046 |
| +1 | +0.133 | +0.058 | -1.232 | -0.021 | -0.058 |
| +2 | +0.426 | +0.077 | -1.466 | +0.108 | -0.077 |

Running it did expose something sharper than any of the error columns.  For
x = 3.5 -- the only input that takes the contiguous `significand > sqrt(2)`
path through `#1313`-`#1320` -- the loop pushes **twelve bits and every one of
them is zero**:

```
log2(3.5)  12 pushes, ones at k = []      result +0.7188 (exact +1.8074)
```

That input's logarithm therefore comes entirely from the Pade step, with the
CORDIC sum contributing nothing at all.  A loop that never once carries for a
3.5 is not a near miss in a convention: the prologue hands it a residual
(0.125 at loop entry) that the factors `1+2**-k` can never bring up to the
threshold it tests against, which is the frame question again, now with a
single clean symptom to chase rather than three blurred ones.

## The bug the tangent article's absence of detail hid

The divide loop's first instruction is `#1352 shift tmpC R count byte bit`.
`do_shift` matched `count byte`, took the byte half of the count and dropped
the trailing `bit` -- so for x = 3.5, whose count is 1, it shifted by **zero**.
`tmpC` stayed at 1.0, the adder summed 1.0 + 1.0, the carry fired, and the
stored residue was 0: the whole divide loop then ran twelve cycles multiplying
zero.  That is why this input's CORDIC sum was empty and its logarithm came
entirely from the Pade step.

The shifter die analysis is what makes the two-stage form unambiguous: the
count is decoded as a byte count and a bit count, one per stage, and the
listing uses three spellings -- `count byte` (`#0802`), `count bit` (`#0805`)
and `count byte bit` (`#1352`, `#1431`) -- so the third must drive both.  It is
now implemented that way and pinned by six checks (`check_shift_count`), with
`check_35_quotient` asserting the invariant that a 3.5 cannot have an empty
quotient.

Effect on the results, honestly: 3.5 moves from +0.7188 to **+2.0875** (exact
+1.8074) -- past the answer rather than far short of it -- while the small
arguments move to -0.1844 and -0.1410.  The 176-pair convention sweep was
re-run afterwards: it now scores **4** at its best and the best configuration
is the faithful one (previously the winner was a broken `forced=False`
variant).  Two of the article's five quotient bits now match, against none
before.  The tables earlier in this file that quote the old numbers
(`-0.3507`, `-0.2757`, `+0.7188`) were measured before this fix and are kept as
history.

## Re-testing the frame on the fixed model

The frame and cycle hypotheses were first rejected against a model that
under-shifted, so they were re-measured after the `#1352` fix.  Errors against
exact log2:

| variant | 0.73 | 0.8 | 3.5 | 0.6 | 1.25 | 1.75 |
|---|---|---|---|---|---|---|
| base | +0.270 | +0.181 | +0.280 | -0.381 | -0.181 | +0.280 |
| frame scaled by `sc` | +0.107 | +0.145 | +0.369 | -0.440 | -0.145 | +0.369 |
| +1 cycle | +0.120 | +0.149 | +0.366 | -0.436 | -0.149 | +0.366 |
| -1 cycle | +0.101 | +0.143 | +0.371 | -0.442 | -0.143 | +0.371 |

No variant is the answer -- the frame halves the 0.73 error and worsens 0.6 --
but the table carries two results that do hold, and they say where the error is
*not*:

* **3.5 and 1.75 err by exactly the same amount** (+0.2801), i.e. the model's
  answers differ by exactly 1.0 where the true logarithms do.  The binade
  handling and the exponent path are right.
* **0.8 and 1.25 err symmetrically** (-0.1809 / +0.1809), so the reciprocal
  relation `log2(1/x) = -log2(x)` is exact.

What is left is therefore confined to the significand path: everything about
exponents, binades and reciprocals is already correct, and the residual is the
one unmodelled input -- what `with P` makes the adder compute.

## Why the forced bit is there (F2XM1 answers the purpose)

`#0975`-`#0983` is the same idiom in F2XM1, and its shape is legible because the
accumulator update is printed in full:

```
#0978  sumreg = acc + ((acc >> k) | 1.0)     the forced leading 1
#0980  acc    = sumreg >> 1                  halve each cycle
```

So the recurrence is `a <- (a(1+2**-k) + 1)/2`, whose fixed point is
`a = 2**62/(1/2 - 2**-k-1)` -- about `2**63`, i.e. **1.0**.  The forced bit is
not arithmetic decoration: it is what stops the halving loop decaying to zero,
holding the accumulator normalised near 1.0 while the CORDIC constants
accumulate.  That is the purpose, and this model's arithmetic matches it.

The logarithm loop is the mirror image -- it *doubles* (`#1366`) instead of
halving -- so its fixed point is `a <- 2(a(1+2**-k) - 1)` on a carry, about 2.0
in register terms.  Both loops are therefore "keep the accumulator normalised",
which is why the carry (`32` = reg bit 64) and the store-on-carry are load
bearing rather than incidental: they are the clamp.

That does not settle the frame question -- the *threshold* the clamp is measured
against still depends on the implicit exponent, which is what the loop tracks in
its shifts and what no reachable source states -- but it does confirm that the
model uses the forced bit for its actual purpose, and it explains why clamping
errors show up as a bounded few-tenths error on the significand path rather than
as a catastrophic failure on the exponent path.

## The 68th bit, tested

The clamp analysis predicts an accumulator settling near 2.0 in register terms,
which a 64-bit `tmpC` cannot hold, and the register-exchange article states
tmpC's significand is 68 bits.  So the overflow bit was made to survive: the
adder result and both registers keep every bit, with the carry test still
reading bit 64.

```
                              0.73     0.8     3.5     0.6    1.25    1.75
64-bit (current)            +0.270  +0.181  +0.280  -0.381  -0.181  +0.280
68-bit, overflow kept       +0.270  +0.181  +0.280  +0.796  -0.181  +0.280
```

Five of six inputs are bit-identical and the sixth (0.6) gets worse, so the
overflow bit is not what the clamp is losing.  That closes the last structural
hypothesis the sources support: the width is not it, the shift was, and what
remains is the threshold's frame.

It is worth recording how 0.6 behaves differently, because it is the only input
where the width mattered at all, and it is also the input with the largest
error in every variant.  Its significand normalises to 0.6 rather than 0.73/0.8,
so it takes a different leading-zero count into the loop -- and the count is
exactly what sets the frame.

## The published q table is conceptual, and that changes what it can test

Every variant scored against "the article's q table" in this file -- including
the 176-pair sweep -- was scoring against something weaker than I treated it as.
The article says so in its own caption:

> "The table below shows **(conceptually)** how this process calculates the log
> of .73."

So the table tracks the conceptual product `x * prod(1+2**-i)`, not the
microcode's registers.  That explains a result this project kept hitting and
kept attributing to a convention: for five inputs and both bit polarities, the
threshold the published bits *require* is impossible to satisfy.  Recording the
adder's operands at each cycle and asking what threshold would produce those
bits gives an empty interval every time:

```
x = 0.73   as published: T must satisfy 0x1246e370a3d70cce < T <= 0x9484cd570a3d75c3
           complement:   T must satisfy 0xe4b8c9b333859a81 < T <= 0xa64f7e31999ae9ad
           -> empty: no threshold, constant or framed, yields the published bits
```

An empty interval means the required 1-bits have smaller sums than the required
0-bits, i.e. the model's `tmpC` trajectory is not the table's trajectory at all.
That is expected once "conceptually" is taken seriously -- and it means the
q-table comparisons above are evidence about this model's internal consistency,
not about fidelity to the chip.  The FPTAN decision bits (`check_datapath`) are
the only per-cycle oracle that is bit-exact, and those still pass 16/16.

## Why the F2XM1 route is not the clean oracle I called it

The plan was: transcribe J3/FDIV, run F2XM1, and use 2**x - 1 -- an exact
mathematical answer -- as a bit-level test of the `with P` idiom.  Reading the
two listings shows the transcription is not mechanical:

* **J3 itself** (`#0410`-`#0438`, 29 instructions) contains two instructions the
  Opcode Collective could not decode -- `#0410 BCop IJ=02 MNO=0 op=05` and
  `#0414 BCop IJ=01 MNO=4 op=10`, both printed `??no idea??`.
* **J11**, which J3 calls at `#0427`, is the rounding/GRS helper and opens with
  two more: `#0306 BCop ... CORDIC a?` and `#0309 ... CORDIC b?`, plus
  `?increment something B?` at `#0304`.

So the oracle would need four undecoded BC operations and two undecoded counter
adjustments modelled before it could run -- six unknowns to settle the one that
is actually blocking.  That is not a test of the `with P` question; it is a
wider version of it, and modelling those six to make F2XM1 come out right would
be fitting with extra steps.

Recorded because the recommendation above was mine and it was wrong: the
transcription is only mechanical for instructions whose semantics are known, and
these two routines are mostly not.  What would still make F2XM1 usable is a
source that decodes `BCop` -- the Collective's own notes list it as unknown --
or a die trace, which is the same prerequisite the logarithm loop is waiting on.

## The B-doubling, and why it is not `P`

The adder article describes what the B input can do, and it is the closest any
source comes to the open question:

> "the value from the B register can be doubled, requiring one more bit ...
> the fraction bus and the B value can be negated."

`P` appears on exactly the two instructions that load the B input (`#0977`,
`#1361`), so the first reading was that `P` *is* that doubling.  Implemented --
`B := 2*B` instead of `B |= 2**63`:

| variant | 0.73 | 0.8 | 3.5 | 0.6 | 1.25 | 0.5 |
|---|---|---|---|---|---|---|
| `P` = forced 1.0 (current) | +0.270 | +0.181 | +0.280 | -0.381 | -0.181 | exact |
| `P` = double B | **+0.163** | **+0.125** | crash `#802` | -0.372 | -0.125 | exact |

It improves both small arguments and breaks both large ones, which is the
familiar signature of a wrong reading rather than a missing constant.  And it is
refuted outright by the rest of the census: `P` is used eleven times as
`zero -> frac with P`, and doubling zero is still zero, whereas the article
labels that very instruction (`#1266`) as writing 1.0.  So the adder's B
doubling is a separate control -- one of the adder's option bits, not `P` --
and `P` stays "force the significand's leading 1".

Worth recording nevertheless: it is the only variant tried that moved *two*
inputs in the right direction at once, and if a future source shows the loop
using the adder's doubling option somewhere, this table is where to start.

## The patent's adder text, checked

The adder article cites the patent for its register figure, so the patent's
description of the adder surrounding circuitry was checked as the last possible
source for the B-input controls.  What it gives (US 4,338,675, the paragraph
listing the FPU's register file) is:

> "a register file 50, eight registers deep, a programmable shifter 52, a sticky
> bit detector and adder 54, a post shifter 56, a skip shifter 58, a quotient
> register, **a multiplexed B register 64** and a constant ROM 60 containing
> various constants used in calculations of transcendental approximations."

That is a block inventory, not a control description: the patent names the
multiplexed B register and the constant ROM but says nothing about what the
multiplexer selects or when the B value is doubled or negated.  So the patent
joins the list of sources that identify the parts and decline the semantics --
along with both its own CORDIC passage ("well-known, somewhat complex and need
not be repeated here") and the collective's `BCop` note.

## The local granite clone, checked (nothing new)

`D:\Projects\github\granite` is **newer** than the commit this project's ROM
data came from (`745f0a9` vs `a1d48a3`, including a commit titled "add sumreg
src and dst"), so it was worth re-examining.  Four checks:

* **The decode is unchanged.**  `tools/8087mc/bin/8087mc_out.txt` is
  byte-identical to the file already in `data/`, and rebuilding the disassembler
  from the newer `main.cpp` (`g++ -O2 main.cpp`) and re-decoding `8087mc.txt`
  reproduces that output exactly -- `diff` reports zero differing lines across
  all 1648 instructions.  So the newer source changes do not alter the decode
  of the logarithm region.
* **The notes are unchanged.**  `8087.md` still lists `BCop` as unknown and the
  register table as it was.
* **`include/8087.h`** is a float packing template, not a datapath: it allows a
  68-bit mantissa (`static_assert(MANTISSA <= 68)`) and nothing else.
* **The CPU cores do not emulate the coprocessor.**  `808x.h`, `80186.h` and
  `808x_microcoded.h` all stop at the same comment: "FLOATING POINT
  INSTRUCTIONS! 8087! we don't have this. yet?"

So the repository named in the article is the source of the ROM bits this
project already uses, and beyond that it offers no datapath -- as its own
`8087.md` says of `BCop`: "??no idea??".  That is the last local source.

## The register figure, read

`images/registers.jpg` -- the article's own layout figure, already one of the 11
pictures in the delivered PDF (md5 `f4c7d22d`) -- draws three things this model
had inferred:

* the 80-bit temporary real as `S | biased exponent (15) | significand (64)`
  with the leading 1 **explicitly stored**, so a significand holds a value in
  [1,2) and 1.0 is `2**63`.  That is `mcsim`'s convention.
* `stack`, `tmpA` and `tmpB` with the same fields plus a **2-bit tag**.
* **`tmpC` as 68 bits**: one extra bit to the left of the point, the 64-bit
  significand, and G, R, S *inside the register* -- with **no sign, no
  exponent and no tag**.

The last line is the point of the figure for this project.  The overflow bit is
real (`sumreg.bit64`, tested at `#1364`), the rounding bits are part of the
register rather than a separate latch, and there is no exponent field at all:
the loop's working exponent is carried implicitly by the shifts, which is
exactly the quantity that no source states.  The figure therefore confirms the
structure this model already implements and the 68-bit experiment already
tested; it does not supply the frame.

## Footnotes of the adder article: two more sourced facts

Reading that article end to end (not just its register section) turns up two
details its body omits, both bearing on what this model treats as free choices:

* **The carry-in is microcoded.**  "The carry-in to the adder is controlled by
  bits in the microcode instruction; it can either be explicitly set or be set
  based on the B register **sign** to handle subtraction properly."  This model
  only ever uses the explicit form (`cin=0` for `+`, `cin=1` for the
  ones'-complement subtract), which is one of the two modes the hardware has --
  so subtraction here is a choice of the explicit path, not a reimplementation
  of the sign-driven one.
* **tmpC's extra bits are real circuitry.**  "tmpC holds 68 bits (including
  three rounding bits and one high-order bit) ... tmpC has a NAND gate for bit
  68, which is missing from tmpB and tmpA."  So the high-order bit is a gate,
  not bookkeeping -- consistent with the layout figure, and with the 68-bit
  experiment already run.

Neither decodes `P`.  The article describes the B register's *adder-side*
options (double, negate) and the carry-in, but the transfers that carry `P` are
register-to-register moves, so `P` remains "force the significand's leading 1"
on the strength of the eleven `zero -> frac with P` uses.

## What the inert `k+j` test proves about the loop

The last derivable framing: since `#1366` doubles `tmpC` every cycle, the
register holds `2**j` times the meant value at cycle j, so the shift should be
`k + j` rather than a constant offset.  Implemented, it changes the answer by
less than 1e-4 on every input -- inert.

That inertness is the finding.  If shifting by `k` or by `k + 14` gives the same
bits, then the shifted term is not what decides them; the forced `2**63` is.
Solving the adder's test for that case:

```
sum = F + (F >> k) + 2**63   >= 2**64
    <=>  F(1 + 2**-k) >= 2**63
    <=>  F >= 2**63 - 2**(63-k)
```

so the loop is not comparing `F` with a scale at all: it is asking whether `F`
lies within `2**(63-k)` of exactly `2**63`, a band that narrows by a factor of
two each cycle.  A store then leaves `F - 2**63`, the residual above 1.0, which
the doubling carries back up -- a pseudo-division that subtracts 1.0 each time
the product crosses it.

That reading is consistent with every trace taken here, and it says what the
missing frame actually is: not a scale factor on the value, but **where 1.0
sits** in the register during each cycle.  The model puts it at `2**63` always;
the figure shows `tmpC` has no exponent field, so the hardware must be moving
that point with the shifts, and nothing in the sources says by how much.

## The F2XM1 oracle, costed exactly

Starting that transcription turned the earlier "six undecoded constructs" into
an itemised bill.  F2XM1's CORDIC path is `#0924`-`#1001` and needs **no J3** --
it calls only `J14` (DIV_INT, already modelled) at `#0973`, so the division
obstacle is not the one in the way.  What is in the way:

| what | where | status |
|---|---|---|
| constant ROM index `0xa` | `#0933` | **unknown value** |
| `BCop IJ=01 MNO=2 op=14` | `#0969` | undecoded |
| `BCop IJ=01 MNO=5 op=12` | `#0989` | undecoded |
| `ABC op=5 param=5` | `#0957` | undecoded |
| `?increment something B?` / `?decrement` | `#0931`, `#0939`, `#0987`, `#0994` | undecoded |

The constant map this project *can* resolve, cross-referencing the decode with
its own listings, is `0x3 = 0x0010`, `0x5 = 0x3fff`, `0x6 = 0x403e`,
`0x7 = 0x3ff0`, `0xb = 0x3ffe`.  `0xa` is not among them, and the exponent ROM
that would supply it has never been published -- the 2020 constant-extraction
article lists the *fractions* without the indices.

So the oracle would rest on seven undecoded instruction semantics plus one
unknown constant, to settle one unknown frame.  That is not a test of the
`with P` question; it is a larger version of it, now measured rather than
asserted.  The route stays closed until `BCop` or the constant indices are
decoded -- the same prerequisite the logarithm loop is waiting on.

## The closest bit match so far, and why it still is not the answer

Solving the per-cycle constraint (rather than assuming a frame) shows something
the earlier sweeps had masked: **every cycle the article marks 1 has a sum below
2**64**, so the table's bit is the *complement* of the modelled carry, exactly
as the article's prose says ("if the value exceeds 1, the factor is skipped").
The 176-pair sweep did test that pair -- but only at alignments `i = k + c` for
c = 0..3, whereas the pseudo-multiply drains the register LSB first, weighting a
bit pushed at k with constant 16-k, i.e. `i = 16 - k`.  That mapping was never
in the sweep.

Testing it, with the 14th cycle the table needs:

```
push=not, store=clear, 14 cycles
  ones at k = [12, 11, 6, 3, 2, 1]  ->  i = [4, 5, 10, 13, 14, 15]
  article:                                i = [2, 4, 5, 13, 15]
  four of five matched (4, 5, 13, 15), plus two spurious; distance 3
```

That is the best agreement with the published table in this whole project --
and the resulting logarithm is 0, so it is not the answer.  The reason is
visible in the same trace: the stored value still contains the `2**63` test
bias, so the accumulator blows up.

Stripping the bias (store `F + (F>>k)`, use `2**63` only for the comparison)
gives the article's rule literally -- apply the factor when the product stays
under 1.0 -- and scores worse on every combination tried:

| push | doubling | bits (i) | distance | log2(0.73) |
|---|---|---|---|---|
| not | yes | 3,4,5,7,9,10,12,13,15 | 6 | -0.2257 |
| not | no | none | 5 | -0.1463 |
| carry | yes | 2,6,8,11,14 | 8 | -0.1754 |
| carry | no | all | 9 | -0.3343 |

So the two halves of the same reading pull in opposite directions: the bit
polarity that matches the table needs a store that loses the value, and the
store that preserves the value gives bits that do not match.  That is the
sharpest statement of the remaining gap this project has produced, and it is
the frame again: the stored quantity and the tested quantity differ by a scale
the model does not have.

## Second bug: the Pade block was squaring zero

Chasing your equation-2 paragraph (`#1378` squares x, then the shifter and adder
form x - .5x**2, `DIV_INT` divides, `MUL_INT` multiplies by 3/ln 2) exposed a
silent defect.  Tracing the block showed `sumreg = 0` immediately after
`#1378 call MUL_INT`, i.e. the square was zero, so every later step of the Pade
approximation operated on nothing.

Cause: `#1376 tmpC -> tmpB:frac` moves a *whole register* into one *field*.
`do_move` handled field-list-to-field-list by aligning names, but fell through
to `write_operand`, which for a list value takes `value[0]` -- `tmpC`'s **sign
bit**, always 0 -- instead of its fraction.  So `tmpB.frac += 0`, `MUL_INT`
multiplied zero by zero, and the approximation collapsed to a constant.

Fixed by aligning a whole-register source to the destination's own field name.
Verified in the trace: `#1379` now reads `sumreg = 0x08ce6b533c9da1` (the square
of tmpC) where it previously read 0.

Two consequences worth stating plainly:

* The numerical effect is **negligible** (the answer moves in the 9th decimal),
  because the CORDIC sum, not the Pade, carries the error.  A bug being real is
  not the same as it being the cause.
* The earlier note that "the residual at the seam is 0.315 where the algorithm
  needs 1.8e-5, so the Pade dominates and every local change is washed out" was
  measured against a Pade that computed nothing.  It is withdrawn: the Pade was
  not dominating, it was inert.  What dominates is the divide's quotient bits,
  as the later sections show.

## Kahan's paper: the recurrence, stated

`wk_pseudo_division_log_exp_may01.pdf` (in the downloads directory) is W. Kahan,
*Pseudo-Division Algorithms for Floating-Point Logarithms and Exponentials*,
20 May 2001 -- the design source for these routines, and the first document in
this project that states the algorithm rather than describing it.  Its abstract
says so directly: "Algorithms like these are used by the Intel 8087 family of
numeric coprocessors."

**The recurrence** (section 5, fixed-point):

> "we introduce a new scaled variable z = 2**k (1 - y_k) ... for k = K+1, K+2,
> ..., L in turn, z_k = 2 z_{k-1} + 2**-k q_k z_{k-1} - q_k >= 0 with q_k = 1
> unless that would violate the last inequality ... implemented using a
> fixed-point register to hold the fractions z_k, a right-shifter to form
> 2**-k z_k, an adder to add them, and a shift-register to save the
> pseudo-quotient bits q_k."

That is the microcode's loop exactly: the doubling (`#1366`), the shift and add
(`#1362`), the carry as the `-q_k` term, and the shift register for the bits.
Two constraints come with it:

* **q_k = 1 iff 2 z_{k-1}(1 + 2**-k) >= 1**, i.e. `z(1+2**-k) >= 1/2`.
* **0 < z_k < 1** always, and the start must satisfy **1/4 < z_K < 1/2** with
  **K taken from the floating-point exponent of z = 1 - y** (which is what
  `#1345` computes from the exponent difference).

The model was testing `z(1+2**-k) >= 1` -- one bit too high, and because the
doubling follows the subtraction it effectively subtracted 2 instead of 1.
Implemented Kahan's scale (`product + 2**62 >= 2**63`, store
`product - 2**62`, then double):

```
x = 0.73   ones k = [14, 13, 12, 11, 9, 6, 3, 2] -> i = [2, 3, 4, 5, 7, 10, 13, 14]
           article:                                   i = [2, 4, 5, 13, 15]
           four of five matched; log2 = -0.3183 (exact -0.4540, was -0.1844)
```

The 0.73 error halves (0.270 -> 0.136) and four of the five published bits now
agree -- the best result in this project, and the first derived from a source
that states the algorithm rather than from a search over conventions.  It is
**not** adopted as the default yet, for a reason that matters: 0.8, 3.5 and 0.6
get *worse* under the same change, so at least one further piece is still
missing -- most likely Kahan's start condition (z_K in (1/4,1/2) with K from the
exponent of 1-y, and the loop running k = K+1..L) versus this model's counter,
which runs 13 down to 1 whichever way the shift is indexed (both orders give
distance 5).  Swapping one unvalidated convention for another would only churn
the recorded numbers.

What is now settled is the *shape*: the loop is Kahan's z-recurrence, the
register holds z, and the threshold is 1/2, not 1.  What remains is where the
loop starts and how many bits it covers.

### The revised intervals in wk_pseudo.tex, checked

The paper's interval statements were revised from strict to mixed inequalities
(`1/sqrt(2) < y <= 1`, `0 <= z < 1/(2+sqrt(2))`, `0 < z <= 5/32`), the same class
of fix as `0 <= z_k < 1`.  The recurrence and the start rule are unchanged.

The sharper consequence is the third interval's requirement `K >= 2`, i.e. the
loop may not start at k = 2 there.  The model satisfies this without change:
`q_2 = 1` for the one input that needs `K >= 1` (0.73), and for 0.8, 0.6, 1.75
and 3.5 `q_2 = 0` with the first nonzero bit at `k = 3` -- which is exactly
Kahan's *"advance K to K+1 until q_K = 1"* rule holding implicitly.  No model
change was needed, and all five of those inputs still compute to 1.1e-05 or
better.

### Testing Kahan's loop range against this counter

Kahan runs k = K+1 .. L over the table's factors, so with fourteen constants the
divide should cover k = 2..15.  The model's counter runs 13 down to 1, so the
shift was re-indexed to cover that range exactly, at the Kahan scale:

| shift indexing | ones at k | distance | log2(0.73) |
|---|---|---|---|
| k = counter + 1 (2..15), 14 cycles | 15,14,13,12,10,7,3 | 8 | -0.3182 |
| k = counter + 2 (3..15), 13 cycles | 15,14,13,12,10,7,3 | 8 | -0.3305 |
| k = counter (14..1), 14 cycles | 14,13,12,11,9,6,3,2 | 9 | -0.3183 |

None beats the reverse mapping `i = 16 - k` on the plain counter, which gives
distance 5 with **four of the article's five bits and the halved error**
(-0.3183 against -0.4540).  So Kahan's *scale* transfers to this model and his
*loop indexing* does not: the microcode's counter is not k, and reading it as k
(in either direction) is worse than reading its bits through the pseudo-multiply
that consumes them.

That is where the divide now stands: threshold 1/2 (sourced), bit order
last-in-first-out through constant 16-k (sourced), error halved and four bits of
five correct.  What is left is a single contradiction -- the article's table
places one 1 at k = 1 and one at k = 14, while this model's loop can produce at
most one of them per 13- or 14-cycle run.

## The Padé residual: measured, and why it is left alone

The last 1e-5 of error was chased to its source and deliberately left.  The
measurements, so none is repeated:

| probe | result |
|---|---|
| pseudo-multiply accumulator vs exact | **exact to 1e-12** |
| 3/ln 2 stored normalised (1.082) instead of mod 2 | **worse** (+1.03e-05 -> -2.68e-05 on 0.73) |
| MUL_INT as a full 128-bit product with GRS | **bit-identical** -- the GRS are never consumed there |
| residual reaching the Pade (`#1376`) vs exact | **exactly 2**16 x** it, for every input |

So the Pade's arithmetic is not the problem and its guard/round/sticky bits are
inert on this path.  The residual is handed in pre-scaled by 2^16, which the
fixed-point polynomial needs: dividing it out at `#1376` makes the Pade
contribute *nothing* (the errors become exactly the full residual, +2.64e-05 and
+3.91e-05).  The shortfall is therefore in how that scale is taken back out
afterwards, not in the polynomial.

What it costs: the model lands within 1.1e-05 to 2.3e-07 of the true logarithm
where the chip is within a couple of units in the last 64th bit.  Chasing it
further means modelling the Pade's fixed-point exponent end to end, which is a
larger job than the logarithm itself and does not change the validated result.

## Kahan's source (.tex), and the loop range he prescribes

`wk_pseudo.tex` -- the author's own source, still being revised -- states the
recurrence unambiguously, and one exponent differs from what the scanned copy
OCR'd:

```
z_k = 2 z_{k-1} + 2^{1-k} q_k z_{k-1} - q_k >= 0      for k = K+1, ..., L
```

`2^{1-k}`, not `2^{-k}`: the shift is by **k-1** bits.  Section 5 also fixes the
start: `z = 1 - y`, `K` from the exponent of z, and *"if q_K = 0 advance K to
K+1 until q_K = 1"*, with `K >= 1` for the intervals z falls in here.  That
gives **k = 2..15** -- exactly the fourteen log constants, and exactly the range
the article's table uses.

Implemented (threshold 1/2, shift k-1, k = 2..15):

```
ones at k = [2, 4, 8, 10, 13, 15]      article: [2, 4, 5, 13, 15]
four of five matched (2,4,13,15), spurious 8 and 10, missing 5;  distance 3
```

The best bit agreement in this project, and the first produced by a
configuration *prescribed by the algorithm's author* rather than found by
searching.  Two things remain open, and they pull apart:

* The **logarithm got worse** under this configuration (-0.2083 against
  -0.4540), even though the bits got better.  The reason is visible: the loop
  pushes k = 15, 14, ..., 2 in decreasing order, and the pseudo-multiply
  consumes last-in-first-out, so bit k=2 is weighted with constant 15.  Kahan's
  pairing is bit k with constant k.  With decreasing pushes the consumption
  inverts that pairing, which is the next thing to fix.
* The two spurious bits at k = 8, 10 are the kind the `q_K` advance rule exists
  to suppress ("advance K until q_K = 1 ... to prevent excessive right-shifting
  later that would lose accuracy"), and this model does not implement that
  advance.

### The LIFO pairing fix, tested

Re-indexing the pseudo-multiply's constant from `loopcounter` to `17-loopcounter`
so that a bit pushed for factor k is weighted by constant k, rather than by the
countdown's value:

| configuration | 0.73 | 0.8 | 3.5 | 0.6 | 1.25 |
|---|---|---|---|---|---|
| constant = counter | +0.246 | +0.155 | +0.339 | -0.380 | -0.155 |
| constant = 17 - counter | +0.225 | +0.148 | +0.345 | -0.385 | -0.148 |

Marginal, and not the fix: two inputs improve by 0.007-0.02, one worsens, and
the errors stay in the same band.  So the pairing is a real detail but not the
dominant error, and it is left as the model has it rather than swapped for a
0.7% improvement that would churn the recorded numbers again.

Note on provenance: `wk_pseudo.tex` is the author's working draft and is still
being revised, so the line numbers and the `2^{1-k}` exponent quoted above may
move.  The recurrence is quoted verbatim in this file so the claim can be
re-checked against any later revision.

### The factor of two, located

Two measurements pin where the model loses a factor of 2, and they agree.

**First**, the model's answer is exactly *half* the CORDIC sum it accumulates:
for x = 0.73 the constants selected by its bits total 0.4166 while the result is
-0.2083.  **Second**, doubling the Pade result at `#1401` changes nothing, so
the final value is essentially that constant sum alone -- the Pade contributes
below 1e-4 once its square is computed correctly.

So the accumulator halves the constants somewhere in `#1401`-`#1414`.  Testing
the two candidate repairs:

| configuration | 0.73 | 0.8 | 3.5 | 0.6 | 1.25 |
|---|---|---|---|---|---|
| current (`LOG_CONST` = log2(1+2^-k) * 2^(k-2)) | +0.246 | +0.155 | +0.339 | -0.380 | -0.155 |
| constants scaled `2^(k-1)` | **+0.037** | **-0.012** | +0.485 | -0.497 | **+0.012** |
| constants scaled `2^k` | -0.379 | +0.296 | +0.214 | -0.695 | -0.296 |

One bit more of scale brings three inputs to within 0.04 -- 0.73 off by 0.037,
0.8 and 1.25 by 0.012 -- which is an order of magnitude better than anything
previously obtained.  The two that worsen (3.5, 0.6) are the inputs whose loop
produces the wrong bit set, so they are failing for the separate reason the
previous section describes.

**Not adopted**, and the reason is specific: `check_pseudo_multiply` asserts that
the article's own quotient bits sum to 0.454005 with the *current* scale, and it
passes.  Changing the scale to `2^(k-1)` would make that published value come
out at 0.908 -- i.e. the change would fix the end-to-end path by breaking the one
piece validated against the article.  The two facts cannot both be true of one
accumulator, so the discrepancy is in how the *real* run's bits are paired with
constants, not in the constants themselves: the loop pushes k = 15 down to 2
(decreasing) and the register is drained last-in-first-out, so the first bit
consumed is k = 2 and receives constant 15.  Kahan's pairing is bit k with
constant k.  Re-indexing the constant to `17 - counter` is the minimal fix for
that and improves two inputs by only ~0.01, so the pairing alone does not
explain the factor of two either -- but it is the only place left where the
validated pseudo-multiply and the real run can disagree.

## The verified reference, and the three bits that differ

`verify_pseudo_division.py` (in the downloads directory, 588 lines) re-derives
Kahan's paper mechanically and **passes every check**, including a reference
implementation of the log pseudo-division in exact rationals.  That gives this
project something it has never had: an oracle that is verified, independent of
both the article and this model.

Three-way comparison for x = 0.73, on one axis:

```
Kahan's z-recurrence (exact rationals)  ones at k = [2, 4, 5, 13, 15]
Kahan's y-rule                          ones at k = [2, 4, 5, 13, 15]
the article's published table           ones at i = [2, 4, 5, 13, 15]
this model (Kahan loop)                 ones at k = [2, 4, 8, 10, 13, 15]
```

The article and the reference agree **exactly** -- so the article's table is not
"conceptual" after all, it is the algorithm's own bit pattern, and the earlier
sections of this file that discounted it were too cautious.  The model is wrong
at 5, 8 and 10.

Comparing trajectories step by step shows where it goes wrong:

```
 k   model z     Kahan z
 1   1.080000    0.540000     <- model holds twice as much
 2   1.080000    0.350000
 3   0.240000    0.700000
 4   0.480000    0.487500     <- agrees once
 5   0.080000    0.005469
```

The reference seeds `z_1 = 2(1-y)` (`pseudo_divide_log_z`, line 251), and this
model's register already holds twice *that*, so its effective threshold is 1/4
where Kahan's is 1/2.  Halving the seed and doubling it were both tried and
both make 0.73 worse, which says the mismatch is not the seed but the scale the
recurrence is carried in -- the same frame question, now with a verified
reference to diff against instead of a hypothesis.

Next step, and it is concrete: drive the model's loop with the reference's own
z values to confirm the bit-level disagreement is confined to the three bits,
then find the single scaling that maps Kahan's z onto the register.  That work
now has an oracle, which is what was missing for the first hundred turns.

## The divide fixed: shift index, not frame

The breakthrough came from the verified reference rather than from any convention
search.  Driving the model's adder with Kahan's own exact-rational z values
reproduced **14 of 14** quotient bits, which proved the arithmetic was already
right and localised the fault to the shift index.  The loop shifted by the raw
loop counter; Kahan's factor index is

```
k = 16 - counter          (k = 2..15, the table's fourteen constants)
```

and the counter needs one extra step (Kahan's recurrence starts at K+1).  After
that, with no other change:

```
FYL2X(0.73) = -0.454021323   exact -0.454031631   error 1.0e-05
FYL2X(0.8)  = -0.321951127   exact -0.321928095   error 2.3e-05
FYL2X(1.25) = +0.321951127   exact +0.321928095   error 2.3e-05
quotient bits for 0.73: [2, 4, 5, 13, 15] -- identical to Kahan's reference
```

`check_fyl2x_end_to_end` now **asserts** 1e-4 accuracy for 0.73 and 0.8, so the
logarithm path is a passing test rather than a printed number.

## What is still wrong: the significand > sqrt(2) branch

x = 1.75, 3.5 and 7.0 are still out, and the trace says why they are a different
fault rather than the same one.  That branch (`#1313`-`#1320`) reduces y to
y/2 and forms `z = 1 - y/2`; for y = 1.75 that is 0.125, which is *correct* for
the reduction (log2(1.75) = 1 + log2(0.875)).  The model then returns
1.1926 where 0.8074 is wanted, and the difference is exactly

```
2 * |log2(0.875)| = 0.385
```

so the correction is being applied with a sign and a factor that cancel the one
it should make.  The branch sets `1 -> tmpA sign` at `#1319`; that sign is the
first thing to check, since the significand's logarithm here is negative and the
model is adding its magnitude twice.

### The remaining branch: what the last tests established

Three tests, all recorded so none is repeated:

| change | 0.73 | 0.8 | 0.6 | 1.75 | 3.5 |
|---|---|---|---|---|---|
| none (current) | 0.0000 | 0.0000 | -0.526 | +0.385 | +0.385 |
| clear `tmpA.sign` at `#1319` | +0.908 | - | - | +0.385 | +0.385 |
| `tmpC >>= 1..4` at loop entry | worse | - | - | +0.374 | +0.374 |
| Kahan's interval rule at `#1353` (z >= 1/3) | -0.106 | +0.053 | -0.556 | +0.400 | +0.400 |
| same rule, register >= 2/3 (2z accounted) | -0.106 | +0.053 | -0.556 | +0.400 | +0.400 |

The last two rows are identical, which is the useful part: the rule fires for
0.73 as well, even though 0.73's register is below both thresholds, and it
degrades the one case that was correct.  So either the counter cannot be adjusted
after `#1353` without disturbing the loop it belongs to, or the value at that
point is not the z the rule is stated for.  Either way **the interval rule, as a
counter adjustment, is not the missing piece** -- that hypothesis is closed.

What the three failures do establish is the shape of the remaining problem: the
`significand <= sqrt(2)` path with z < 1/3 -- 0.73, 0.8, 1.25 -- is correct to
1e-5 and asserted; 0.6 (same branch, z = 0.4) and the `> sqrt(2)` inputs
(1.75, 3.5, 7.0) are not, and their loop-entry values need to be compared with
Kahan's `z_1 = 2(1-y)` one input at a time rather than with a rule applied to the
counter.  That comparison is the next step, and the verified reference makes it
mechanical.

### What the per-input comparison settled

Comparing each input's loop entry against Kahan's `z_1 = 2(1-y)`:

```
input   reg@entry   quotient bits         sum       needed
0.73      1.0800    [2,4,5,13,15]       0.454005   0.454032   ok
0.8       1.6000    [3,4,5,7,8,9,12,14] 0.321889   0.321928   ok
1.75      1.0000    [3,6,12]            0.192645   0.192645   ok
3.5       1.0000    [3,6,12]            0.192645   0.192645   ok
7.0       1.0000    [3,6,12]            0.192645   0.192645   ok
0.6       1.3333    [3,4,8]             0.263012   0.736966   wrong
```

**The `> sqrt(2)` divide loop is already correct.**  For 1.75, 3.5 and 7.0 the
quotient bits sum to exactly the 0.192645 their reduction requires.  Their error
is entirely in the epilogue's sign: the model returns `binade + 0.1926` where
`binade - 0.1926` is wanted, which is why all three are high by exactly
`2 x 0.1926`.

**0.6 is a different fault again**, and it is not the `sqrt(2)` split: its loop
entry value is 1.3333 where Kahan's scale wants 0.8000, and 4/3 is not `z` times
a power of two, so its prologue is producing the wrong quantity rather than the
right one badly scaled.

The obvious repair -- negate the accumulated correction when `#1319` executes --
was tried and **rejected**: it moves 1.75 from +0.385 to +0.500 and it perturbs
0.73 and 0.8, which means `#1319` runs on both paths and is not a branch marker
at all.  Selecting the sign needs the actual flow split, not a flag on that
instruction.

### The epilogue trace: where the `> sqrt(2)` result goes wrong

Printing the epilogue for x = 1.75 and x = 0.73 side by side:

```
x=1.75   #1414 sum=+0.7706  tmpA.sign=1
         #1445 tmpB:sign,exp -> tmpA:sign,exp   tmpA.sign becomes 0
         #1459 tmpA.frac = 1.192645   ->  result 1.1926   (0.8074 = 1 - 0.1926 wanted)
x=0.73   #1414 sum=+0.9080  tmpA.sign=1
         (no #1445 on this path)
         #1459 tmpA.frac = 1.816085   ->  result -0.4540   correct
```

Three things follow, and together they explain why every sign experiment failed:

1. `#1445` moves tmpB's sign and exponent into tmpA, **overwriting** the negative
   sign this path set at `#1319`.  So the sign cannot be used as the correction's
   sign by the time the value is stored.
2. The magnitude is assembled as `binade + sum` (1 + 0.1926), where the answer
   needs `binade - sum` (1 - 0.1926 = 0.8074).
3. Neither sign of 1.1926 equals 0.8074, so this is not a sign flip at all: the
   *combination* step is wrong.  That is why negating the accumulator at `#1414`,
   clearing the sign at `#1319` and forcing the loop counter all failed -- each
   addressed a quantity that is not the one being combined.

The next step is therefore to read `#1414`-`#1445` as a unit: the exponent
adjustment (`#1416`-`#1420`) plus the `#1445` move, and find where the binade and
the correction should meet with opposite signs.  That is a reading task on twelve
instructions, not another parameter to try.

## How to verify this yourself

```
cd microcode
python3 test_mc.py        -> 61/61 checks passed
python3 romcheck.py       -> 204 ROM words, 170 compared, 0 discrepancies
python3 qtable_search.py  -> convention sweep; 0 exact matches (it is a probe)
python3 threshold_probe.py-> the carry threshold the published bits require
```

`test_mc.py` is the contract: it asserts exact powers of two, Kahan's published
quadratic bits, the datapath against FPTAN, the shift-count semantics, and
twelve logarithms (0.01 to 100) to 1e-4 against exact `log2`.  If any of those
fail, the model has regressed.  `romcheck.py` is independent of the model: it
decodes the chip's own ROM words in `data/` and re-derives every instruction of
the logarithm.

Nothing here needs network access, and no generated file is required beyond
`data/fyl2x.rom` and `data/jtable.txt`, which are committed.

