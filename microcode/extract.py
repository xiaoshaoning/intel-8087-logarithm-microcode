#!/usr/bin/env python3
"""Extract the four 8087 microcode listings from the delivered LaTeX document.

Inside the Verbatim blocks only the comment runs were re-encoded, so the only
LaTeX to undo is \\textit{...} plus the two glyph macros used inside comments.
"""
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).parent
TEX = HERE.parent / "paper" / "intel-8087-logarithm-microcode.tex"

GLYPHS = {r"\ensuremath{\cdot}": "\u22c5", r"\'{e}": "\u00e9"}

NAMES = ["fyl2x", "exp_to_float", "normalize_int", "div_int"]


def braced(s, i):
    """s[i] == '{'; return (content, index after the matching '}')."""
    assert s[i] == "{"
    depth = 0
    for j in range(i, len(s)):
        if s[j] == "{":
            depth += 1
        elif s[j] == "}":
            depth -= 1
            if depth == 0:
                return s[i + 1:j], j + 1
    raise ValueError("unbalanced braces")


def strip_latex(line):
    """code -> 'code ; comment' form, dropping the textit wrapper."""
    if r"\textit{" not in line:
        return line
    i = line.index(r"\textit{")
    code = line[:i].rstrip()
    body, _ = braced(line, i + len(r"\textit"))
    for k, v in GLYPHS.items():
        body = body.replace(k, v)
    body = re.sub(r"\s+", " ", body).strip()
    return f"{code} ; {body}" if code else f"; {body}"


def main():
    tex = TEX.read_text(encoding="utf-8")
    blocks = re.findall(
        r"\\begin\{Verbatim\}\[[^\]]*\]\n(.*?)\n\\end\{Verbatim\}", tex, re.S
    )
    if len(blocks) != len(NAMES):
        sys.exit(f"expected {len(NAMES)} Verbatim blocks, found {len(blocks)}")

    out = HERE / "listings"
    out.mkdir(exist_ok=True)
    for name, block in zip(NAMES, blocks):
        lines = [strip_latex(l) for l in block.split("\n")]
        with open(out / f"{name}.mc", "w", encoding="utf-8", newline="\n") as fh:
            fh.write("\n".join(lines) + "\n")
        print(f"{name:16} {len(lines):4d} lines")


if __name__ == "__main__":
    main()
