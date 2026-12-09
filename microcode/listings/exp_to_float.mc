EXP_TO_FLOAT:
#0868 expconst 0x3fff ; exponent bias value
#0869 expConst -> Breg/rnd ; to b register
#0870 adder: tmpA:exp - Breg cin=1, roundmode ; subtract bias from tmpA exp
#0871 0 -> tmpB sign ; clear tmpB sign
#0872 jmp #0876 if adder pos ; test sign of unbiased exponent
#0873 sumreg:frac -> Breg ; if negative, complement result
#0874 adder: zero - Breg cin=1 ; sumreg holds abs(unbiased tmpA exp)
#0875 1 -> tmpB sign ; set negative sign
#0876 jmp #0885 if Sum register is zero ; fallthrough for negative case
#0877 call NORMALIZE_INT ; nonzero case: remove leading zeros from sumreg
#0878 shift L -> tmpB:frac ; tmpB holds shifted value
#0879 expConst -> tmpA:exp ; tmpA:exp = 3fff (i.e. unbiased exp is 0)
#0880 expconst 0x403e ; compute exponent of result
#0881 expConst -> tmpB:exp
#0882 adder: tmpB:exp - Breg cin=1 ; 403e - leading zero count
#0883 sumreg:frac -> tmpB:exp ; into tmpB exp
#0884 return
#0885 zero -> tmpB ; exp 0 case: return 0 in tmpB
#0886 return ; end of J19
