CREATE_DENORM:
#0522 sumreg:frac -> expConv ; hand the exponent to the converter
#0523 sumreg:frac -> shiftcount ; and the shift count
#0524 jmp #0528 if exponent[6:14] != 0 ; nonzero exponent: shift by the count byte
#0525 zero -> Breg ; exponent zero: no shift
#0526 shift tmpA:frac L 0 bytes, 0 bits
#0527 jmp #0532
#0528 shift tmpA:frac R count byte bit ; right-shift by the count
#0529 shift R -> Breg
#0530 shift tmpA:frac L ~count byte bit ; and left-shift back by its complement
#0531 NOP
#0532 rounding(h) -> Breg[grs] ; [MODEL] BCop op=08 MNO=5 is undecoded; read it as
#0533 return ; the FSCALE article's #0309 "rounding(H) -> sumreg[grs]" analogue
