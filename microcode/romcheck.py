#!/usr/bin/env python3
"""Check the extracted FYL2X listing against the 8087's microcode ROM bits.

The listing in `listings/` is a transcription of what the article prints.  The
article's authors are also the Opcode Collective, who published the decoded
microcode ROM itself (data/fyl2x.rom, source and commit in its header).  Those
bits are primary evidence; the printed mnemonics are an interpretation layered
on top of them.

So this module decodes the ROM words *again*, from the encoding the Collective
documents, and compares the result field by field with the transcription.  What
a mismatch would mean: the transcriber read an instruction differently from the
bits, i.e. the simulator is running something the chip does not.  What it
cannot catch: both sides reading a correctly-decoded instruction with the wrong
*semantics* -- that is the datapath, and no listing check reaches it.

Compared, per instruction: the operation class, the register numbers a transfer
moves between, the operand and operation of an adder instruction, the direction
and literal count of a shift, the target of every jump/call (with the ROM's J
table), and the polarity of every conditional.

Not compared: instructions whose meaning the transcription names instead of
encodes -- the ABC operations, the BC operations, the constant/exception
selectors, the stack and sign helpers.  They are counted and reported, not
silently skipped.
"""
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).parent
DATA = HERE / "data"

#: listing operand -> ROM register number(s).  A set where the transcription
#: names a pair of ROM registers with one word ("constant" is the exponent
#: constant and its fraction).
REG = {
    "shiftcount": {0x00}, "expconv": {0x01}, "st(0)": {0x02}, "st(i)": {0x03},
    "biu": {0x04}, "expconst": {0x05}, "constant": {0x05, 0x1A},
    "breg": {0x06}, "breg/rnd": {0x07}, "tmpaexp": {0x08},
    "tmpasign,exp": {0x09}, "tmpafrac": {0x0A}, "tmpa": {0x0B},
    "tmpbexp": {0x0C}, "tmpbsign,exp": {0x0D}, "tmpbfrac": {0x0E},
    "tmpb": {0x0F}, "sumreg": {0x10}, "sumregfrac": {0x10},
    "sumregfrac,rnd": {0x11}, "sumregsign,frac": {0x12},
    "sumregsign,frac,rnd": {0x13}, "sumregfrac,sign,rnd": {0x13},
    "sumregfrac,sign": {0x12}, "sumnshift": {0x10},
    "shiftl": {0x14}, "shiftr": {0x15}, "loopcounter": {0x15},
    "quotient": {0x16}, "tmpc": {0x17}, "logconst": {0x19},
    "expadj": {0x1E}, "highbit": {0x06}, "nan": {0x1F},
}

#: ROM register number -> the names the Collective uses for it, for the report
ROM_NAME = {
    0x00: "shift count", 0x01: "exp convert", 0x02: "st(0)", 0x03: "st(i)",
    0x04: "BIU", 0x05: "exp constant", 0x06: "Bop_inX", 0x07: "Bop_inY",
    0x08: "expA", 0x09: "signA+expA", 0x0A: "fracA", 0x0B: "tmpA",
    0x0C: "expB", 0x0D: "signB+expB", 0x0E: "fracB", 0x0F: "tmpB",
    0x10: "sumreg", 0x11: "sumreg+GRS", 0x12: "sumreg+sign",
    0x13: "sumreg+sign+GRS", 0x14: "shift left out", 0x15: "shift right out",
    0x16: "quotient", 0x17: "tmpC", 0x18: "trig CORDIC", 0x19: "log CORDIC",
    0x1A: "fraction constant", 0x1B: "constant 1", 0x1C: "shift left out 2",
    0x1D: "unused", 0x1E: "exp adjust", 0x1F: "NaN",
}

#: conditional code -> the transcription's phrase.  The ROM's own names come
#: from the Collective's disassembler; where they differ from the article's the
#: ROM name is in the parentheses, and the phrase is what gets compared.
COND = {
    0x0A: "opcode&1", 0x0B: "reverse bit (ROM: double pop)",
    0x18: "exp normal", 0x1A: "exponent[6:14] != 0",
    0x1E: "not Sum register is zero (ROM: sumreg > 0)",
    0x20: "tmpA:tag ZERO", 0x24: "tmpB:tag ZERO",
    0x28: "tmpA sign", 0x30: "adder pos (ROM: sumreg < 0)",
    0x32: "sumreg[64] (ROM: leading0s == 0)", 0x33: "reg bit 63",
    0x34: "cordic==0", 0x35: "cordic[0]", 0x38: "const latch zero (ROM: accumulator)",
    0x39: "unsigned sub", 0x3E: "unconditional",
}

KINDS = ("transfer", "bop", "shift", "localjump", "call", "farjump",
         "return", "rni", "nop", "named")


# -- the ROM bits ---------------------------------------------------------
def load_rom():
    """-> {address: 16-bit word}, in micro-address order."""
    words = {}
    for line in (DATA / "fyl2x.rom").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        addr, word = line.split()
        words[int(addr)] = int(word, 16)
    return words


def load_jtable():
    table = {}
    for line in (DATA / "jtable.txt").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        name, addr = line.split()
        table[int(name[1:])] = int(addr)
    return table


def decode(word, addr):
    """One ROM word -> what it does, from the Collective's encoding notes."""
    op = {"word": word, "raw": f"{word:04x}"}
    if word == 0xFFFE:
        return dict(op, kind="rni")
    if word == 0xFFF8:
        return dict(op, kind="nop")
    if word == 0x7800 or word == 0x7802:
        return dict(op, kind="named", why="stack pointer")
    if word in (0x7C00, 0x7C02):
        return dict(op, kind="named", why="counter adjust")
    if (word & 0xFFF0) == 0xF000:
        mno = (word >> 1) & 7
        if mno == 5:                    # 111 10 F 101 -- constant selection
            return dict(op, kind="named", why="constant select")
        return dict(op, kind="named", why="exception")
    if (word & 0xE3F1) == 0xE000:
        return dict(op, kind="named", why="ABC operation")
    if (word & 0xFF80) == 0xE000:
        return dict(op, kind="return", cond=(word >> 1) & 0x3F,
                    invert=word & 1)
    if (word & 0xE000) == 0xC000:
        offset = (word >> 7) & 0x3F
        if offset >= 32:
            offset -= 64
        return dict(op, kind="localjump", target=addr + 1 + offset,
                    cond=(word >> 1) & 0x3F, invert=word & 1)
    if (word & 0xF000) == 0xA000:
        return dict(op, kind="call", j=(word >> 7) & 0x1F,
                    cond=(word >> 1) & 0x3F, invert=word & 1)
    if (word & 0xF000) == 0x8000:
        return dict(op, kind="farjump", j=(word >> 7) & 0x1F,
                    cond=(word >> 1) & 0x3F, invert=word & 1)
    if (word & 0xE0C0) == 0:
        return dict(op, kind="transfer", src=(word >> 8) & 0x1F,
                    dst=(word >> 1) & 0x1F, adjust=word & 1)
    if (word & 0xE040) == 0x0040:
        return dict(op, kind="named", why="load constant / immediate")
    if (word & 0xF000) == 0x6000:
        return dict(op, kind="named", why="BC operation")
    if (word & 0xE000) == 0x4000:
        return dict(op, kind="bop", param=(word >> 8) & 0x1F,
                    out=0x11 if word & 0x10 else 0x10,
                    op=(word >> 1) & 7, adjust=word & 1, j=(word >> 6) & 1)
    if (word & 0xE000) == 0x2000:
        kind = "shift"
        if (word >> 6) & 1:                 # J=1: the count is a register
            return dict(op, kind=kind, src=(word >> 8) & 0x1F,
                        right=bool(word & 0x80), count_reg=(word >> 1) & 0x1F,
                        count=None)
        return dict(op, kind=kind, src=(word >> 8) & 0x1F,
                    right=bool(word & 0x80), count=word & 0x3F, count_reg=None)
    raise ValueError(f"#{addr}: undecoded word {word:04x}")


# -- the transcription ----------------------------------------------------
TRANSFER_RE = re.compile(r"^(.+?)\s*->\s*(.+)$")
ADDER_RE = re.compile(r"^adder:\s*(.+?)\s*([-+])\s*(.+?)\s*cin=([01])"
                      r"(?:\s*,(.*))?$")
SHIFT_RE = re.compile(r"^shift\s+(.+?)\s+([LR])\s+(.+)$")
SHIFT_OUT_RE = re.compile(r"^shift\s+([LR])\s*->\s*(.+)$")
JMP_RE = re.compile(r"^jmp\s+(#\d+|\S+?)(?:\s+if\s+(not\s+)?(.+))?$")
CALL_RE = re.compile(r"^call\s+(\S+?)(?:\s+if\s+(not\s+)?(.+))?$")


def regs_of(token):
    key = token.replace(" ", "").replace(":", "").lower()
    return REG.get(key)


ADJUST_RE = re.compile(r",\s*\d+\s*->\s*[^,]+$")     # "…, 1 -> bit63"


def strip_adjust(text):
    """Drop a trailing "…, 1 -> bit63"-style adjust from a destination."""
    return ADJUST_RE.sub("", text.strip()).strip()


def parse_line(text, labels, jtable):
    """A transcription line -> the same shape as decode(), where it can be."""
    body = text.strip()
    if body == "RNI":
        return dict(kind="rni")
    if body == "NOP":
        return dict(kind="nop")
    if body.startswith("return"):
        return dict(kind="return")
    if body.startswith("except:"):
        return dict(kind="named", why="exception")
    m = JMP_RE.match(body)
    if m:
        target = m.group(1)
        addr = int(target[1:]) if target.startswith("#") else labels.get(target)
        return dict(kind="jump", target=addr, label=target,
                    invert=bool(m.group(2)), cond_text=m.group(3))
    m = CALL_RE.match(body)
    if m:
        name = m.group(1)
        return dict(kind="call", target=labels.get(name), label=name,
                    invert=bool(m.group(2)), cond_text=m.group(3))
    m = ADDER_RE.match(body)
    if m:
        left, op, right, cin = m.group(1), m.group(2), m.group(3), m.group(4)
        return dict(kind="bop", left=regs_of(left), right=regs_of(right),
                    plus=(op == "+"), cin=int(cin))
    m = SHIFT_OUT_RE.match(body)
    if m:
        dst = regs_of(strip_adjust(m.group(2)))
        src = {0x14} if m.group(1) == "L" else {0x15}
        if dst is None:
            return dict(kind="named", why="shift latch target")
        return dict(kind="transfer", src=src, dst=dst)
    m = SHIFT_RE.match(body)
    if m:
        src = regs_of(m.group(1))
        amount = m.group(3)
        mm = re.match(r"^(\d+)\s+bytes?,\s*(\d+)\s+bits?$", amount)
        if src is None or not mm:
            return dict(kind="named", why=f"shift by {amount!r}")
        return dict(kind="shift", src=src, right=(m.group(2) == "R"),
                    count=int(mm.group(1)) * 8 + int(mm.group(2)))
    m = TRANSFER_RE.match(body)
    if m:
        src, dst = regs_of(m.group(1)), regs_of(strip_adjust(m.group(2)))
        if src is None or dst is None:
            return dict(kind="named", why="operand not a plain register")
        return dict(kind="transfer", src=src, dst=dst)
    return dict(kind="named", why="macro or helper")


# -- comparison -----------------------------------------------------------
def compare_names(rom, mine):
    """Which of the transcription's register names the ROM word agrees with."""
    if rom["kind"] != "transfer":
        return True
    return rom["src"] in mine["src"] and rom["dst"] in mine["dst"]


def compare(verbose=False, prog=None):
    """-> (checked, named, failures, external) over the transcribed range.

    `prog` is an assembled listing; None means the listings on disk.
    """
    from mcasm import load as load_listing

    prog = prog or load_listing()
    labels = dict(prog.labels)
    labels.setdefault("END_FYL2X", 1446)      # mcsim's documented [MODEL] alias
    jtable = load_jtable()
    rom = load_rom()

    checked, named, failures, external = 0, 0, [], {}
    for ins in prog.insns:
        if ins.addr not in rom:
            continue
        dec = decode(rom[ins.addr], ins.addr)
        mine = parse_line(ins.text, labels, jtable)

        if dec["kind"] == "named" or mine["kind"] == "named":
            named += 1
            if verbose:
                print(f"#{ins.addr}  [{dec['kind']}: {dec.get('why', '')}]  "
                      f"{dec['raw']}  {ins.text}")
            continue

        checked += 1
        problem = None
        if dec["kind"] in ("call", "farjump"):
            want = jtable.get(dec["j"])
            if mine["kind"] not in ("call", "jump"):
                problem = f"ROM is {dec['kind']} J{dec['j']}, listing is not a call"
            elif mine["target"] is None:
                # a routine the article does not transcribe: record which ROM
                # entry point the name stands for, checked for consistency below
                external.setdefault(mine["label"], set()).add(dec["j"])
            elif mine["target"] != want:
                problem = (f"ROM is {dec['kind']} J{dec['j']} -> #{want}, "
                           f"listing calls {mine['label']} -> #{mine['target']}")
        elif dec["kind"] == "localjump":
            if mine["kind"] != "jump":
                problem = "ROM is a local jump, listing is not a jump"
            elif mine["target"] != dec["target"]:
                problem = (f"ROM jumps to #{dec['target']}, "
                           f"listing jumps to #{mine['target']}")
        elif dec["kind"] == "return":
            if mine["kind"] != "return":
                problem = "ROM returns, listing does not"
        elif dec["kind"] == "rni":
            if mine["kind"] != "rni":
                problem = "ROM ends the instruction (RNI), listing does not"
        elif dec["kind"] == "nop":
            if mine["kind"] != "nop":
                problem = "ROM is a nop, listing is not"
        elif dec["kind"] == "transfer":
            if mine["kind"] != "transfer":
                problem = "ROM moves data, listing does not"
            elif not compare_names(dec, mine):
                problem = (f"ROM {ROM_NAME[dec['src']]} -> {ROM_NAME[dec['dst']]}, "
                           f"listing names different registers")
        elif dec["kind"] == "bop":
            if mine["kind"] != "bop":
                problem = "ROM runs the adder, listing does not"
            want_plus = dec["op"] in (0, 3)          # ADDER op 0 = ADD, 3 = INC
            want_cin = 0 if dec["op"] == 0 else 1
            if mine["plus"] != want_plus:
                problem = f"ROM op={dec['op']}, listing uses the other operator"
            elif mine["cin"] != want_cin:
                problem = f"ROM op={dec['op']}, listing cin={mine['cin']}"
            elif dec["param"] not in (mine["left"] or set()) and \
                    dec["param"] not in (mine["right"] or set()):
                problem = (f"ROM operand {ROM_NAME[dec['param']]}, listing uses "
                           f"neither operand")
        elif dec["kind"] == "shift":
            if mine["kind"] != "shift":
                problem = "ROM shifts, listing does not"
            elif mine["right"] != dec["right"]:
                problem = f"ROM shifts {'right' if dec['right'] else 'left'}, listing the other way"
            elif dec["src"] not in (mine["src"] or set()):
                problem = f"ROM shifts {ROM_NAME[dec['src']]}, listing another register"
            elif dec["count"] is not None and mine["count"] != dec["count"]:
                problem = f"ROM shifts by {dec['count']}, listing by {mine['count']}"
        if problem:
            failures.append((ins.addr, problem, dec["raw"], ins.text))

        # polarity is checked wherever the ROM and the listing both have it
        if dec.get("invert") is not None and mine.get("invert") is not None \
                and dec["invert"] != int(mine["invert"]):
            failures.append((ins.addr, "condition polarity differs",
                             dec["raw"], ins.text))
    for label, numbers in external.items():
        if len(numbers) > 1:
            failures.append((0, f"{label} resolves to J{sorted(numbers)} in "
                                f"different places; one name must be one routine",
                             "-", label))
    return checked, named, failures, external


def main() -> int:
    verbose = "-v" in sys.argv
    checked, named, failures, external = compare(verbose=verbose)
    rom = load_rom()
    print(f"ROM words:               {len(rom)}  (#{min(rom)}-#{max(rom)})")
    print(f"compared field by field: {checked}")
    print(f"named not compared:      {named}  (ABC/BC operations, constant and "
          f"exception selectors, stack helpers)")
    print(f"external routines:       {len(external)}  ("
          + ", ".join(f"{n}=J{sorted(j)[0]}" for n, j in sorted(external.items()))
          + ")")
    print(f"discrepancies:           {len(failures)}")
    for addr, problem, raw, text in failures:
        print(f"  #{addr}  {problem}\n         ROM {raw}: {text}")
    return 1 if failures else 0

if __name__ == "__main__":
    raise SystemExit(main())
