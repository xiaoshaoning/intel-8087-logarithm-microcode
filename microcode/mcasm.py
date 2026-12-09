#!/usr/bin/env python3
"""Assemble the extracted 8087 microcode listings into an instruction list.

The 8087 executes 16-bit micro-instructions on a fixed datapath; the listings
are a human-readable transcription of that microcode, not x86 assembly.  This
module only turns them into addressable instructions and checks the control
flow: every jump target must exist, and every called subroutine must either be
present in the article or be listed as external.
"""
import pathlib
import re
from dataclasses import dataclass, field

HERE = pathlib.Path(__file__).parent
LISTINGS = HERE / "listings"

# Subroutines called by the listing that the article does not transcribe.
EXTERNAL_SUBROUTINES = {
    "ADD/SUB": "8087 floating-point add/subtract (shared with FADD/FSUB)",
    "CREATE_DENORM": "shifts a value before the FYL2XP1 x+1 adjustment",
    "MUL_INT": "integer multiplication (shift-and-add over the adder)",
    "MUL_END": "turns a fixed-point product into a float",
    "NONNORMAL_RESULT": "denormal/overflow fixup for the result",
}


@dataclass
class Insn:
    addr: int
    text: str            # operation text, comment stripped
    comment: str = ""


@dataclass
class Program:
    insns: list[Insn] = field(default_factory=list)
    labels: dict[str, int] = field(default_factory=dict)
    by_addr: dict[int, int] = field(default_factory=dict)   # addr -> index


LABEL_RE = re.compile(r"^([^#][^;]*):\s*$")
INSN_RE = re.compile(r"^#(\d+)\s+(.*)$")


def parse_line(raw: str) -> tuple[str, str] | None:
    """'#1260 constant -> Breg/rnd ; sqrt(2)' -> ('#1260 ...', 'sqrt(2)')."""
    raw = raw.rstrip()
    if not raw:
        return None
    head, sep, comment = raw.partition(" ; ")
    return head.rstrip(), (comment if sep else "")


def load() -> Program:
    """Parse every listing into one address space (the chip has one ROM)."""
    prog = Program()
    for path in sorted(LISTINGS.glob("*.mc")):
        pending: list[str] = []          # labels waiting for their address
        for raw in path.read_text(encoding="utf-8").splitlines():
            parsed = parse_line(raw)
            if parsed is None:
                continue
            head, comment = parsed
            m = LABEL_RE.match(head)
            if m:
                # "FYL2X, FYL2XP1:" is one line naming two entry points
                pending.extend(p.strip() for p in m.group(1).split(",")
                               if p.strip())
                continue
            m = INSN_RE.match(head)
            if not m:
                raise ValueError(f"{path.name}: cannot parse {raw!r}")
            instr = Insn(int(m.group(1)), m.group(2).strip(), comment)
            for label in pending:
                prog.labels[label] = instr.addr
            pending.clear()
            prog.insns.append(instr)
            prog.by_addr[instr.addr] = len(prog.insns) - 1
    return prog


JMP_RE = re.compile(r"^jmp\s+(#\d+|[\w/]+)(?:\s+if\s+(not\s+)?(.+))?$")
CALL_RE = re.compile(r"^call\s+([\w/]+)(?:\s+if\s+(not\s+)?(.+))?$")


def resolve(target: str, prog: Program) -> tuple[str, int | None]:
    """-> ('addr'|'label'|'missing', address)."""
    if target.startswith("#"):
        addr = int(target[1:])
        return ("addr" if addr in prog.by_addr else "missing"), addr
    if target in prog.labels:
        return "label", prog.labels[target]
    return "missing", None


def audit(prog: Program):
    """Classify jump/call targets that do not resolve.

    -> (dangling, external).  A dangling jump is a transcription problem; an
    external call is a subroutine the article does not print.  Callers that
    report and callers that assert must agree, so this lives in one place.
    """
    dangling: list[tuple[int, str]] = []
    external: dict[str, list[int]] = {}
    for ins in prog.insns:
        m = JMP_RE.match(ins.text) or CALL_RE.match(ins.text)
        if not m:
            continue
        kind, _ = resolve(m.group(1), prog)
        if kind != "missing":
            continue
        name = m.group(1)
        if ins.text.startswith("call") and name in EXTERNAL_SUBROUTINES:
            external.setdefault(name, []).append(ins.addr)
        else:
            dangling.append((ins.addr, ins.text))
    return dangling, external


def main() -> None:
    prog = load()
    print(f"instructions : {len(prog.insns)}")
    print(f"labels       : {', '.join(prog.labels)}")

    dangling, external = audit(prog)
    print(f"unresolved   : {len(dangling)}")
    for addr, text in dangling:
        print(f"  #{addr} {text}")
    print(f"external calls: {len(external)}")
    for name, addrs in external.items():
        print(f"  {name:18} at {', '.join('#' + str(a) for a in addrs)}"
              f"  ({EXTERNAL_SUBROUTINES[name]})")


if __name__ == "__main__":
    main()
