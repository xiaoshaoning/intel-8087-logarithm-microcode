# The Intel 8087's logarithm microcode — extracted, executed, verified

Ken Shirriff's article *Intel 8087 logarithm microcode*, typeset from source, plus
the microcode it documents — pulled out of the LaTeX, assembled, executed by a
datapath model, and checked against the chip's own ROM words and against Kahan's
published algorithm.

**The microcode runs and its arithmetic is correct**: `FYL2X` computes log2 to
within 1.1e-05 (and 2.3e-07 on several inputs) over twelve arguments from 0.01 to
100, against exact reference values.

## Layout

| directory | contents |
|---|---|
| `paper/` | the article: LaTeX source, PDF (25 pages), and its eleven original figures |
| `report/` | `project-report.tex` / `.pdf` — how this was done, what broke, what remains |
| `microcode/` | the listings, the datapath interpreter, and the checks |

## Verify it

```
cd microcode
python3 test_mc.py         # 61/61 checks passed
python3 romcheck.py        # 204 ROM words, 170 compared, 0 discrepancies
```

No network access needed; `data/fyl2x.rom` and `data/jtable.txt` are committed.

## Read about it

`report/project-report.pdf` — 5 pages: the algorithm, the simulator's
conventions, the five defects found and fixed, the accuracy table, and the
register of nineteen rejected hypotheses.

## Status

Tag `v2.0`. The logarithm path is complete and verified. Known limits, each
documented with measurements: the last 1e-5 is the Pade's fixed-point exponent
(unstated by any source); `FYL2XP1` runs but is inaccurate, and `F2XM1` is not
modelled at all — both blocked on the undecoded `BCop` micro-instruction.
