NORMALIZE_INT:
#0801 lzcount -> shiftcountH
#0802 shift sumreg:frac,rnd L count byte ; sumreg passes value in
#0803 shift L -> sumreg:frac,rnd
#0804 lzcount -> shiftcountL
#0805 shift sumreg:frac,rnd L count bit ; shifter has value with leading zeros removed
#0806 shiftcount -> Breg ; Breg holds number of leading zeros
#0807 return ; end of J21
