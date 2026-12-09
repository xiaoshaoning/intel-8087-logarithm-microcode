DIV_INT:
#0859 1L divY -> sum shift ctrl ; configure sum shifter for division
#0860 #63 -> loopcounter ; 63 division cycles
#0861 adder: sumreg:sign,frac,rnd, loop ; run adder in a loop
#0862 adder: sumreg:sign,frac, sign -> sumReg2 ; save guard bit
#0863 adder: sumreg:sign,frac, sign -> sumReg1 ; save round bit
#0864 set sumShift
#0865 adder: sumreg:sign,frac, sign -> sumReg0 ; save sticky bit
#0866 quotient -> sumreg:frac,sign ; save quotient in sum register
#0867 return
