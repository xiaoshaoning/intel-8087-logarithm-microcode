#!/usr/bin/env python3
"""Execute the extracted 8087 logarithm microcode on a modelled datapath.

The 8087 has no published micro-assembler; the listings are a transcription of
16-bit micro-instructions aimed at a fixed datapath.  This interpreter executes
the listing text directly against a datapath modelled from the article.

Every decision the article does not pin down is marked [MODEL].  An instruction
that is not modelled raises NotModeled instead of guessing, so a wrong answer
is never silent -- and the stopping point is itself the finding.

Conventions ([MODEL] where the article is silent):
  * a significand is frac / 2**63, in [1, 2): "high bit -> tmpA:frac" is 1.0
    and the NaN pattern 0b1100... is 1.5, matching the article's two tricks.
  * the logarithm code runs at half that scale (footnote 15's implicit factor
    of 2), so its logical 1.0 is stored as 2.0.  "Did this exceed 1.0" is
    therefore ADDER_ONE, not SIGNIFICAND_ONE -- both are named below so the
    docstring and the carry test cannot drift apart again.
  * the shifter is a 68-bit latch: "shift SRC L n bytes, m bits" loads and
    shifts it, "shift L -> DST" stores it.
  * the adder leaves a 69-bit result in sumreg: sign, 64-bit frac, 3 rounding
    bits, and the carry out of the 64th bit, readable as sumreg[64].
"""
import math
import re

import mcasm

M64 = (1 << 64) - 1
M15 = (1 << 15) - 1

SIGNIFICAND_ONE = 1 << 63                      # 1.0 as the float format holds it
LOG_SCALE = 2                                 # [MODEL] footnote 15's factor
ADDER_ONE = SIGNIFICAND_ONE * LOG_SCALE       # logical 1.0 in the adder

#: [MODEL] constant ROM entries the listing names only as "constant".
#: 3/ln2 = 4.328 cannot be held in a 64-bit fraction field (values stay < 2),
#: so the field keeps only its low bits; the real hardware must store it
#: pre-scaled with a compensating shift that this model does not reproduce.
#: This is documented rather than hidden: it is one reason the Pade branch is
#: wrong, and it is listed as an open gap in README.md.
CONST_ROM = {1260: math.sqrt(2.0),
             1397: (3.0 / math.log(2.0)) % 2.0}
#: The 16 CORDIC log constants.  Kahan's fixed-point form (wk_pseudo.tex,
#: section 5) introduces "scaled log-constants lambda_k = 2**(k-1) log(1+2**-k)",
#: which is the scale used here -- sourced, not fitted.  The pseudo-multiply
#: halves its accumulator every iteration (#1406/#1408), so the accumulator
#: ends up holding twice the logarithm; the epilogue divides by two.  The
#: earlier 2**(k-2) made the whole path come out at half the right answer.
LOG_CONST = {k: math.log2(1 + 2.0 ** -k) * 2.0 ** (k - 1) for k in range(16)}

#: register shorthand used by the listing -> explicit field
SCALAR_ALIAS = {
    "Breg": "Breg.frac", "tmpA": "tmpA.frac", "tmpB": "tmpB.frac",
    "tmpC": "tmpC.frac", "sumreg": "sumreg.frac", "st(0)": "st0.frac",
}
#: multi-field operands
FIELD_LISTS = {
    "Breg/rnd": ["Breg.frac", "Breg.rnd"],
    "sumreg:frac,rnd": ["sumreg.frac", "sumreg.rnd"],
    "sumreg:sign,frac,rnd": ["sumreg.sign", "sumreg.frac", "sumreg.rnd"],
    "sumreg:sign,frac": ["sumreg.sign", "sumreg.frac"],
    "sumreg:frac,sign": ["sumreg.frac", "sumreg.sign"],
    "sumreg:frac,sign,rnd": ["sumreg.frac", "sumreg.sign", "sumreg.rnd"],
    "tmpA:sign,exp": ["tmpA.sign", "tmpA.exp"],
    "tmpB:sign,exp": ["tmpB.sign", "tmpB.exp"],
    "tmpA": ["tmpA.sign", "tmpA.exp", "tmpA.frac"],
    "tmpB": ["tmpB.sign", "tmpB.exp", "tmpB.frac"],
    "tmpC": ["tmpC.sign", "tmpC.exp", "tmpC.frac"],
    "st(0)": ["st0.sign", "st0.exp", "st0.frac"],
}


class NotModeled(Exception):
    """The article does not describe this operation; no guess is made."""

    def __init__(self, message: str, op: str | None = None,
                 addr: int | None = None, subroutine: str | None = None):
        super().__init__(message)
        self.op = op                  # instruction text, for diagnostics
        self.addr = addr              # micro-address
        self.subroutine = subroutine  # set when a called routine is missing


class Runaway(Exception):
    """The model never reached a terminal state -- a defect, not a gap."""


def to_frac(value: float) -> int:
    """A constant as a 64-bit fraction: the point sits after bit 63."""
    scaled = int(round(value * SIGNIFICAND_ONE))
    if not 0 <= scaled < (1 << 64):
        raise NotModeled(f"constant {value} does not fit the 64-bit field")
    return scaled


def model_mul_int(dp: "Datapath") -> None:
    """[MODEL] Breg x tmpB -> sumreg.

    The article names MUL_INT but never prints it; it is an integer multiply
    over the adder.  Modelled as an exact fixed-point product truncated back
    to the 64-bit fraction.
    """
    shifted = (dp.r["Breg.frac"] * dp.r["tmpB.frac"]) >> 63
    # The product of two significands can reach 4.0, which does not fit the
    # fraction; the high bit becomes sumreg[64] for the caller to test.  This
    # is the constant-scaling gap in README.md, and truncating here is exactly
    # why the general path is wrong -- so it is flagged, not hidden.
    dp.r["sumreg.frac"] = shifted & M64
    dp.r["sumreg.sign"] = 0
    dp.r["sumreg.rnd"] = 0
    dp.r["sumreg.bit64"] = 1 if shifted >= ADDER_ONE else 0


def model_mul_end(dp: "Datapath") -> None:
    """[MODEL] normalise the product into tmpA, keeping the running exponent."""
    frac = dp.r["sumreg.frac"]
    if frac == 0:
        dp.r["tmpA.frac"] = 0
        dp.r["tmpA.sign"] = 0
        return
    shift = 64 - frac.bit_length()
    dp.r["tmpA.frac"] = (frac << shift) & M64
    dp.r["tmpA.exp"] = (dp.r["tmpA.exp"] - shift) & M15
    # the product's sign was already computed at #1449 ("tmpABsign -> tmpA
    # sign"); normalising the magnitude here must not override it


#: [MODEL] subroutines the article calls but does not print
MODEL_SUBROUTINES = {"MUL_INT": model_mul_int, "MUL_END": model_mul_end}



def clz64(value: int) -> int:
    return 64 - value.bit_length() if value else 64


class Datapath:
    def __init__(self):
        self.r = {
            "tmpA.sign": 0, "tmpA.exp": 0, "tmpA.frac": 0, "tmpA.tag": 1,
            "tmpB.sign": 0, "tmpB.exp": 0, "tmpB.frac": 0, "tmpB.tag": 1,
            "tmpC.sign": 0, "tmpC.exp": 0, "tmpC.frac": 0, "tmpC.tag": 1,
            "st0.sign": 0, "st0.exp": 0, "st0.frac": 0, "st0.tag": 1,
            "st1.sign": 0, "st1.exp": 0, "st1.frac": 0, "st1.tag": 0,
            "Breg.frac": 0, "Breg.rnd": 0,
            "sumreg.frac": 0, "sumreg.rnd": 0, "sumreg.sign": 0,
            "sumreg.bit64": 0,
            "shiftcount": 0, "loopcounter": 0, "expAdj": 0,
            "expConv": 0, "expConst": 0, "cordic": 0, "constSel": 0,
            "sumReg0": 0, "sumReg1": 0, "sumReg2": 0,
        }
        self.shifter = 0
        self.adder_pos = False
        self.adder_carry = False
        self.cur_addr = None

    # -- field access -----------------------------------------------------
    def field(self, name: str) -> str:
        if name.endswith("[grs]"):
            return name[: -len("[grs]")].strip() + ".rnd"
        name = name.strip()
        if name in SCALAR_ALIAS:
            return SCALAR_ALIAS[name]
        if ":" in name:
            return name.replace(":", ".", 1)
        head, _, tail = name.partition(" ")     # "tmpB sign", "sumreg sign"
        if head in ("tmpA", "tmpB", "tmpC", "st0", "sumreg", "Breg") and tail:
            return f"{head}.{tail.strip()}"
        return name

    def get(self, name: str) -> int:
        name = name.strip()
        if name in ("zero", "0"):
            return 0
        if name == "1":
            return 1
        if name in ("shift R", "shift L", "shift"):
            return self.shifter
        if name.startswith("#"):
            return int(name[1:])
        if name == "NaN":
            return 0xC000000000000000          # significand 1.5
        if name == "high bit":
            return 1 << 63
        if name == "lzcount":
            return clz64(self.r["sumreg.frac"])
        if name == "shiftcountH":
            return self.r["shiftcount"] >> 3
        if name == "shiftcountL":
            return self.r["shiftcount"] & 7
        if name == "quotient":
            return self.r["sumreg.frac"]   # [MODEL] the divider's quotient port
        if name == "tmpABsign":
            return self.r["tmpA.sign"] ^ self.r["tmpB.sign"]
        if name == "constant":
            if self.cur_addr not in CONST_ROM:
                raise NotModeled("no constant selected at this address")
            return to_frac(CONST_ROM[self.cur_addr])
        if name == "log const":
            k = self.r["loopcounter"]
            if k not in LOG_CONST:
                raise NotModeled(f"no log constant for counter {k}")
            return to_frac(LOG_CONST[k])
        if name == "rounding(h)":
            return self.r["sumreg.rnd"]
        if name in ("1L divY", "empty"):
            return 0
        key = self.field(name)
        if key in self.r:
            return self.r[key]
        raise NotModeled(f"read of unknown register {name!r}")

    def set(self, name: str, value: int) -> None:
        name = name.strip()
        if name in ("sum shift ctrl", "const latch"):
            return
        if name == "shiftcountH":
            self.r["shiftcount"] = ((value >> 3) << 3) | (self.r["shiftcount"] & 7)
            return
        if name == "shiftcountL":
            self.r["shiftcount"] = (self.r["shiftcount"] & ~7) | (value & 7)
            return
        if name == "loopcounter" and self.cur_addr == 1345:
            # K advance: Kahan's recurrence starts at K+1, so the exponent-derived
            # counter takes one more step to cover the table's fourteen
            # constants, k = 2..15.
            self.r["loopcounter"] = value + 1
            return
        if name.startswith("sumReg"):
            self.r[name] = value & 1
            return
        key = self.field(name)
        if key not in self.r:
            raise NotModeled(f"write to unknown register {name!r}")
        width = {"sign": 1, "tag": 2, "exp": 15}.get(key.split(".")[-1], 64)
        self.r[key] = int(value) & ((1 << width) - 1)

    def fields(self, spec: str) -> list[str] | None:
        spec = spec.strip()
        if spec in FIELD_LISTS:
            return FIELD_LISTS[spec]
        return None

    def read_operand(self, spec: str):
        names = self.fields(spec)
        if names and len(names) > 1:
            return [self.get(n) for n in names]
        return self.get(spec)

    def magnitude(self, spec: str) -> int:
        """The number an adder or shifter works on.

        [MODEL] The 8087 adds and shifts magnitudes and carries the sign
        alongside, so a field list operand means its frac field -- taking
        element 0 would operate on the sign bit instead.
        """
        names = self.fields(spec)
        if not names:
            return self.get(spec)
        frac = next((n for n in names if n.endswith(".frac")), names[0])
        return self.get(frac)

    def write_operand(self, spec: str, value) -> None:
        names = self.fields(spec)
        if names:
            values = value if isinstance(value, list) else [value] * len(names)
            if len(values) != len(names):
                raise NotModeled(f"operand {spec!r} arity {len(values)}")
            for name, val in zip(names, values):
                self.set(name, val)
            return
        self.set(spec, value[0] if isinstance(value, list) else value)


class Machine:
    def __init__(self, dp: Datapath | None = None, trace: bool = False):
        self.prog = mcasm.load()
        self.dp = dp or Datapath()
        self.stack = []
        self.trace = trace
        self.log = []
        self.steps = 0
        self.insns = [i for i in self.prog.insns if i.addr is not None]
        self.addr_to_idx = {ins.addr: n for n, ins in enumerate(self.insns)}
        self.label_to_idx = {
            label: self.addr_to_idx[addr]
            for label, addr in self.prog.labels.items()
        }

    def load_fyl2x(self, sig, exp):
        """Load a FYL2X argument: ST(0) = sig * 2**(exp - 0x3fff), ST(1) = 1.0.

        This is the one place the model's argument convention lives -- a
        significand is a 64-bit fraction with the point after bit 63, and ST(1)
        holds the multiplier 1 so that FYL2X computes log2(ST(0)) alone.  Every
        caller used to repeat these five assignments, so a change to the
        convention meant changing five files.
        """
        r = self.dp.r
        r["st0.sign"], r["st0.exp"], r["st0.frac"] = 0, exp, int(round(sig * 2 ** 63))
        r["st1.sign"], r["st1.exp"], r["st1.frac"], r["st1.tag"] = (
            0, 0x3FFF, 1 << 63, 1)
        return self

    # -- control ----------------------------------------------------------
    def target_index(self, target: str) -> int:
        if target.startswith("#"):
            addr = int(target[1:])
            if addr not in self.addr_to_idx:
                raise NotModeled(f"jump to #{addr}, outside the extracted listing")
            return self.addr_to_idx[addr]
        if target in self.label_to_idx:
            return self.label_to_idx[target]
        if target == "END_FYL2X":
            # [MODEL] the excerpt never defines END_FYL2X.  Both special cases
            # (exact power of two, exact sqrt(2)) join the epilogue, which
            # pops the saved exponent and stores the result, at #1446.
            return self.addr_to_idx[1446]
        raise NotModeled(
            f"jump to {target!r}, a label the article never defines"
        )

    def run(self, entry, max_steps: int = 5000, stop_at: int | None = None) -> None:
        self.pc = self.target_index(entry) if isinstance(entry, str) else \
            self.addr_to_idx[entry]
        while self.steps < max_steps:
            ins = self.insns[self.pc]
            if stop_at is not None and ins.addr == stop_at:
                return
            self.dp.cur_addr = ins.addr
            if self.trace:
                self.log.append(f"#{ins.addr} {ins.text}")
            self.steps += 1
            try:
                done = self.step(ins)
            except NotModeled as exc:
                raise NotModeled(f"#{ins.addr} {ins.text!r}: {exc}",
                                 op=ins.text, addr=ins.addr,
                                 subroutine=exc.subroutine) from None
            if done:
                return
            self.pc += 1
        raise Runaway(f"no terminal state after {max_steps} instructions")

    # -- one instruction --------------------------------------------------
    def step(self, ins) -> bool:
        text = ins.text

        m = re.match(r"^jmp\s+(\S+)(?:\s+if\s+(not\s+)?(.+))?$", text)
        if m:
            cond_text, negate = m.group(3), bool(m.group(2))
            if cond_text is None or self.cond(cond_text, negate):
                self.pc = self.target_index(m.group(1)) - 1
            return False

        m = re.match(r"^call\s+([\w/]+)(?:\s+if\s+(not\s+)?(.+))?$", text)
        if m:
            if m.group(3) is not None and not self.cond(m.group(3), bool(m.group(2))):
                return False
            name = m.group(1)
            if name in self.label_to_idx:
                self.stack.append(self.pc + 1)
                self.pc = self.label_to_idx[name] - 1
                return False
            model = MODEL_SUBROUTINES.get(name)
            if model is None:
                raise NotModeled(f"calls {name}, which the article does not print",
                                 subroutine=name)
            model(self.dp)
            return False

        if text == "RNI":
            return True
        if text == "return":
            if not self.stack:
                return True          # entered at a subroutine label: done
            self.pc = self.stack.pop() - 1
            return False
        if text == "NOP":
            return False
        if text == "expAdj--":
            self.dp.r["expAdj"] = (self.dp.r["expAdj"] - 1) & M64
            return False
        if text == "cordic shr":
            self.dp.r["cordic"] >>= 1
            return False
        if text == "set sumShift":
            return False        # configures the sum shifter; no state here
        if text.startswith("except:"):
            return False        # raises a flagged exception; nothing reads it
        if text == "stackPtr++":
            # pop: the next slot rises to the top (the 8087 is a stack machine)
            for field_name in ("sign", "exp", "frac", "tag"):
                self.dp.r[f"st0.{field_name}"] = self.dp.r[f"st1.{field_name}"]
                self.dp.r[f"st1.{field_name}"] = 0
            return False
        if text == "xchg tmp":
            # [MODEL] tmpA <-> tmpB: #1275 uses this to move EXP_TO_FLOAT's
            # result into tmpA before #1269 copies its fraction into tmpC
            for f in ("sign", "exp", "frac", "tag"):
                self.dp.r[f"tmpA.{f}"], self.dp.r[f"tmpB.{f}"] = (
                    self.dp.r[f"tmpB.{f}"], self.dp.r[f"tmpA.{f}"])
            return False

        m = re.match(r"^expconst\s+0x([0-9a-fA-F]+)$", text)
        if m:
            self.dp.r["expConst"] = int(m.group(1), 16) & M15
            return False

        if text.startswith("adder:"):
            self.do_adder(text[len("adder:"):].strip())
            return False

        if text.startswith("shift "):
            self.do_shift(text[len("shift "):].strip())
            return False

        if " -> " in text:
            src, dst = text.split(" -> ", 1)
            self.do_move(src.strip(), dst.strip())
            return False

        raise NotModeled("instruction not modelled")

    # -- moves ------------------------------------------------------------
    def do_move(self, src: str, dst: str) -> None:
        dp = self.dp
        if dst.startswith("cordic"):
            dp.r["cordic"] = ((dp.r["cordic"] << 1) | (dp.get(src) & 1)) & 0xFFFF
            return
        if dst in ("sumReg0", "sumReg1", "sumReg2"):
            dp.set(dst, dp.r["sumreg.sign"])      # the adder's GRS save ports
            return
        if dst == "SP(0) tag":
            dp.r["st0.tag"] = 0
            return
        src_fields, dst_fields = dp.fields(src), dp.fields(dst)
        by_name = ({n.rsplit(".", 1)[-1]: dp.get(n) for n in src_fields}
                   if src_fields else {})
        if src_fields and dst_fields:
            # field moves align by name, not position: "sumreg:frac,rnd -> tmpC"
            # fills tmpC's fraction and skips fields it does not have
            for name in dst_fields:
                key = name.rsplit(".", 1)[-1]
                if key in by_name:
                    dp.set(name, by_name[key])
            return
        if src_fields:
            # A whole register into a single field: "tmpC -> tmpB:frac" must
            # move tmpC's *fraction*, not its first field.  Taking the first
            # field moved the sign (0) instead, so MUL_INT at #1378 squared
            # zero and the entire Pade block silently computed nothing.
            key = dp.field(dst).rsplit(".", 1)[-1]
            if key in by_name:
                dp.set(dst, by_name[key])
                return
        dp.write_operand(dst, dp.read_operand(src))

    # -- shifter ----------------------------------------------------------
    def do_shift(self, body: str) -> None:
        dp = self.dp
        m = re.match(r"^(L|R)\s*->\s*(.+)$", body)
        if m:
            dst = m.group(2).strip()
            if "-> bit63" in dst:
                bare = dst.split(",")[0]
                dp.write_operand(bare.strip(), dp.shifter)
                dp.r["Breg.frac"] |= 1 << 63
                return
            dp.write_operand(dst, dp.shifter)
            return

        m = re.match(r"^(.+?)\s+(L|R)\s+(.+)$", body)
        if not m:
            raise NotModeled(f"shift form {body!r}")
        src, direction, amount = m.group(1).strip(), m.group(2), m.group(3).strip()
        value = dp.magnitude(src)

        mm = re.match(r"^(\d+)\s+bytes?,\s*(\d+)\s+bits?$", amount)
        if mm:
            n = int(mm.group(1)) * 8 + int(mm.group(2))
        elif amount.startswith("count byte bit"):
            # both shifter stages: the byte count and the bit count, which
            # together are the shift count register itself
            n = ((dp.r["shiftcount"] >> 3) * 8) + (dp.r["shiftcount"] & 7)
        elif amount.startswith("~count"):
            n = 63 - dp.r["shiftcount"]
        elif amount.startswith("count byte"):
            n = (dp.r["shiftcount"] >> 3) * 8
        elif amount.startswith("count bit"):
            n = dp.r["shiftcount"] & 7
        elif amount == "loopcount":
            # Kahan's factor index: the loop runs k = K+1 .. L (wk_pseudo.tex,
            # section 5) and the counter counts down from L, so the factor the
            # shift applies is 16 - counter.  Shifting by the counter itself
            # gives the wrong quotient bits -- verified against
            # verify_pseudo_division.pseudo_divide_log_z, which reproduces the
            # article's bits exactly.
            n = 16 - dp.r["loopcounter"]
        else:
            raise NotModeled(f"shift amount {amount!r}")
        if not 0 <= n < 64:
            raise NotModeled(f"shift by {n} bits")
        dp.shifter = (value << n) & M64 if direction == "L" else (value >> n)

    # -- adder ------------------------------------------------------------
    def do_adder(self, body: str) -> None:
        """One adder operation.

        Operands can be field lists ("sumreg:sign,frac,rnd"), so the body is
        matched as a whole: splitting it on commas truncates the operand and
        silently drops everything after it.
        """
        dp = self.dp
        if body.endswith("loop"):
            return self.do_div_loop()
        if "->" in body and body.rsplit("->", 1)[1].strip().startswith("sumReg"):
            # "adder: ..., sign -> sumReg2": the adder's GRS save ports.  Only
            # those -- an option like "adder: zero + Breg cin=0, 1 -> bit63"
            # also contains an arrow and must fall through to the option parser.
            dst = body.rsplit("->", 1)[1].strip()
            dp.set(dst, dp.r["sumreg.sign"])
            return

        m = re.match(r"^(.*?)\s*([-+])\s*(.*?)\s*cin=([01])(?:\s*,(.*))?$", body)
        if not m:
            raise NotModeled(f"adder form {body!r}", op=body)
        left, op, right = m.group(1).strip(), m.group(2), m.group(3).strip()
        cin, opts = int(m.group(4)), (m.group(5) or "")

        a = dp.magnitude(left)
        b = dp.magnitude(right)
        if op == "+":
            result = a + b + cin
        else:
            # the adder is ones'-complement: a + ~b + cin, so cin=1 means
            # "no borrow" and the result is exactly a - b
            result = a - b + (cin - 1)

        # the adder is 65 bits wide (64-bit fraction + carry): a sum that
        # reaches 2.0 carries out of the fraction and reads back as negative,
        # so the sign bit IS the carry the CORDIC loop tests and pushes.
        carry = result >= ADDER_ONE or result < 0
        dp.adder_pos = result >= 0
        dp.adder_carry = carry
        dp.r["sumreg.bit64"] = 1 if carry else 0
        dp.r["sumreg.sign"] = 1 if carry else 0
        dp.r["sumreg.frac"] = result & M64
        dp.r["sumreg.rnd"] = 0
        if "-> bit63" in opts:                 # "add 1 by setting high bit"
            dp.r["sumreg.frac"] |= SIGNIFICAND_ONE

    def do_div_loop(self) -> None:
        """[MODEL] 63 shift-and-subtract cycles == exact fixed-point division."""
        dividend, divisor = self.dp.r["sumreg.frac"], self.dp.r["Breg.frac"]
        if divisor == 0:
            raise NotModeled("division by zero")
        self.dp.r["sumreg.frac"] = ((dividend << 63) // divisor) & M64
        self.dp.r["sumreg.sign"] = 0
        self.dp.r["sumreg.rnd"] = 0
        self.dp.r["sumreg.bit64"] = 0

    # -- conditions -------------------------------------------------------
    def cond(self, expr: str, negate: bool) -> bool:
        dp = self.dp
        e = expr.strip()
        if e == "adder pos":
            value = dp.adder_pos
        elif e == "Sum register is zero":
            value = dp.r["sumreg.frac"] == 0 and dp.r["sumreg.rnd"] == 0
        elif e == "sumreg[64]":
            value = dp.r["sumreg.bit64"] == 1
        elif e == "cordic[0]":
            value = (dp.r["cordic"] & 1) == 1
        elif e == "cordic==0":
            value = dp.r["cordic"] == 0
        elif e == "const latch zero":
            # [MODEL] the hardware loop counter counts down per iteration;
            # evaluating the loop condition is what advances it here
            if dp.r["loopcounter"]:
                dp.r["loopcounter"] -= 1
            value = dp.r["loopcounter"] == 0
        elif e == "reg bit 63":
            value = ((dp.r["Breg.frac"] >> 63) & 1) == 1
        elif e == "tmpA sign":
            value = dp.r["tmpA.sign"] == 1
        elif e == "tmpA:tag ZERO":
            value = dp.r["tmpA.tag"] == 0
        elif e == "tmpB:tag ZERO":
            # [MODEL] a zero float: the tag, or an all-zero significand
            value = dp.r["tmpB.tag"] == 0 or dp.r["tmpB.frac"] == 0
        elif e == "exponent[6:14] != 0":
            # [MODEL] bits 6..14 of the exponent field, not of the fraction
            value = ((dp.r["tmpA.exp"] >> 6) & 0x1FF) != 0
        elif e == "unsigned sub":
            # Condition 0x39 is "tmpA vs tmpB sign, flipped for subtraction"
            # (the conditions article).  At #1436-#1439 it chooses between
            # adding and subtracting the argument's integer part; reading it as
            # the adder's carry made the > sqrt(2) path add where it must
            # subtract.
            value = dp.r["tmpA.sign"] != dp.r["tmpB.sign"]
        elif e == "exp normal":
            # [MODEL] a result exponent inside the normal (non-denormal) range
            value = 0 < dp.r["tmpA.exp"] < 0x7FFF
        elif e == "reverse bit":
            value = False            # running FYL2X, whose reverse bit is 0
        else:
            raise NotModeled(f"condition {e!r}")
        return not value if negate else value
