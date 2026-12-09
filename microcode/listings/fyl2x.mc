FYL2X, FYL2XP1:
#1257 st(0) -> tmpA ; get argument
#1258 1 -> expConv ; initialize exponent converter
#1259 jmp #1285 if reverse bit ; jump if FYL2XP1
#1260 constant -> Breg/rnd ; sqrt(2)
#1261 adder: tmpA:frac - Breg cin=1 ; compare arg to sqrt(2)
#1262 jmp #1271 if not adder pos ; jump for significand < sqrt(2) case
#1263 jmp #1284 if not Sum register is zero ; jump to 1310 significand > sqrt(2) via 1284
#1264 call EXP_TO_FLOAT ; significand == sqrt(2) case
#1265 expconst 0x3ffe ; assemble the constant 0.5
#1266 high bit -> tmpA:frac
#1267 expConst -> tmpA:sign,exp
#1268 call ADD/SUB ; add .5 to the result for the sqrt
#1269 tmpA:frac -> tmpC
#1270 jmp END_FYL2X ; finish up
#1271 shift tmpA:frac L 0 bytes, 1 bits ; significand < sqrt(2) case
#1272 shift L -> sumreg:frac,rnd ; sumreg = significand * 2
#1273 jmp #1277 if not Sum register is zero ; jump if not exact power of 2
#1274 call EXP_TO_FLOAT ; convert exponent to float
#1275 xchg tmp
#1276 jmp #1269
#1277 call NORMALIZE_INT ; significand < sqrt(2) case
#1278 tmpA:frac -> Breg/rnd ; Breg = argument
#1279 adder: shiftcount + 0 cin=1
#1280 sumreg:frac -> tmpA:frac ; tmpA:frac = norm shift + 1
#1281 shift L -> sumreg:frac,sign,rnd ; sumreg = significand - .5
#1282 call DIV_INT ; compute (arg - .5) / arg
#1283 jmp #1310
#1284 jmp #1313 ; jump to significand > sqrt(2) path
#1285 expconst 0x3fff ; FYL2XP1 path
#1286 tmpA:exp -> Breg
#1287 jmp END_FYL2X if tmpA:tag ZERO ; handle 0 as a special case
#1288 expConst -> tmpB:exp
#1289 adder: tmpB:exp - Breg cin=1
#1290 call CREATE_DENORM ; shift before adding 1
#1291 zero -> st(0) ; Use 0 as argument's exponent
#1292 tmpA:frac -> tmpC ; Store argument in tmpC
#1293 jmp #1311 if tmpA sign ; if argument is positive...
#1294 adder: zero + Breg cin=0, roundmode, 1 -> bit63 ; add 1 by setting high bit
#1295 sumreg:frac,rnd -> Breg/rnd
#1296 tmpA:frac -> sumreg:frac,rnd
#1297 call DIV_INT ; compute x / (x+1)
#1298 sumreg:frac,rnd -> tmpC ; result in tmpC for CORDIC loop
#1299 zero -> Breg
#1300 jmp #1308 if reg bit 63
#1301 shift sumreg:frac,rnd L 0 bytes, 1 bits ; normalize by shifting left
#1302 shift L -> tmpC
#1303 1 -> Breg
#1304 adder: shiftcount + Breg cin=0 ; increment shiftcount
#1305 sumreg:frac -> shiftcount
#1306 jmp #1308 if not exponent[6:14] != 0 ; jump if value very small
#1307 sumreg:frac -> expConv ; will adjust exponent later
#1308 tmpA:exp -> sumreg:frac
#1309 jmp #1336 ; go to regular CORDIC loop
#1310 jmp #1321
#1311 zero -> Breg/rnd ; negative argument: 0 adjustment
#1312 jmp #1308
#1313 adder: tmpA:exp + 0 cin=1 ; significand > sqrt(2) case
#1314 sumreg:frac -> tmpA:exp ; inc tmpA exp
#1315 shift tmpA:frac R 0 bytes, 1 bits
#1316 shift R -> Breg/rnd ; Breg = tmpA shifted right one bit
#1317 high bit -> tmpB:frac ; tmpB = 1
#1318 adder: tmpB:frac - Breg cin=1, roundmode ; 1 - (aligned) significand
#1319 1 -> tmpA sign
#1320 zero -> tmpA:frac ; tmpA frac = 0 (no shift on this path)
#1321 sumreg:frac,rnd -> tmpC ; tmpC = 1 - arg significand
#1322 call EXP_TO_FLOAT ; tmpB = tmpA:exp as a float
#1323 tmpB -> st(0) ; put on top of stack
#1324 tmpC -> sumreg:frac,rnd ; see if 1-arg rounded to zero
#1325 jmp #1330 if not Sum register is zero
#1326 NaN -> shiftcount ; all 1's (63) to shiftcount
#1327 shift tmpC L 7 bytes, 7 bits ; shift left by 63: use rounding bits
#1328 shiftcount -> Breg/rnd ; Breg holds shiftcount
#1329 jmp #1333
#1330 call NORMALIZE_INT ; Align 1 - significand
#1331 adder: tmpA:frac + Breg cin=0 ; div shift (if any) + norm shift
#1332 sumreg:frac -> shiftcount ; and put in shiftcount
#1333 shift L -> tmpC ; tmpC = normalized 1 - significand
#1334 adder: tmpA:exp - Breg cin=1
#1335 tmpA:frac -> Breg ; div shift (if any)
#1336 expconst 0x3ff0
#1337 adder: sumreg:frac - Breg cin=1 ; subtract shift value
#1338 sumreg:frac -> tmpA:exp ; and update exponent
#1339 expConst -> Breg ; compare (biased) exponent with 3ff0
#1340 adder: tmpA:exp - Breg cin=1 ; exponent - 3ff0
#1341 jmp #1345 if adder pos ; if exponent is very small...
#1342 adder: tmpA:exp + 0 cin=1 ; increment exponent
#1343 sumreg:frac -> tmpA:exp
#1344 jmp #1370 ; and skip the CORDIC loop
#1345 sumreg:frac -> loopcounter ; initialize CORDIC loop counter
#1346 expconst 0x3ffe ; constant to unbias exponent
#1347 tmpA:exp -> Breg ; get exponent
#1348 expConst -> tmpB:frac
#1349 adder: tmpB:frac - Breg cin=1 ; calculate unbiased exponent
#1350 sumreg:frac -> shiftcount ; and use as shift count
#1351 expconst 0x0010
#1352 shift tmpC R count byte bit ; shift value based on exponent
#1353 tmpC -> Breg/rnd
#1354 adder: shift R + Breg cin=0, roundmode
#1355 sumreg sign -> cordic, shl ; store first quotient bit in shift reg
#1356 jmp #1359 if not sumreg[64] ; skip if quotient bit 0
#1357 sumreg:frac,rnd -> tmpC ; otherwise update current value
#1358 expAdj-- ; update expAdj to adjust exponent at end
#1359 jmp #1360 ; pointless jump?
#1360 shift tmpC R loopcount ; CORDIC pseudo-divide
#1361 shift R -> Breg/rnd, 1 -> bit63
#1362 adder: tmpC + Breg cin=0, roundmode ; add to calculate term product
#1363 sumreg sign -> cordic, shl ; store quotient bit in shift register
#1364 jmp #1366 if not sumreg[64] ; skip if quotient bit 0
#1365 sumreg:frac,rnd -> tmpC ; otherwise update current value
#1366 shift tmpC L 0 bytes, 1 bits ; multiply value by 2 to scale
#1367 shift L -> tmpC
#1368 jmp #1359 if not const latch zero ; loop if counter not zero
#1369 expConst -> shiftcount
#1370 0 -> constSel
#1371 except:precision ; set precision exception
#1372 jmp #1376 if exponent[6:14] != 0
#1373 tmpC -> sumreg:frac,sign,rnd ; very small residual so skip most of Padé
#1374 NaN -> Breg/rnd ; divide by constant 1.5
#1375 jmp #1395
#1376 tmpC -> tmpB:frac ; compute Padé approximation
#1377 tmpC -> Breg/rnd
#1378 call MUL_INT ; square residual (x)
#1379 shift sumreg:frac,rnd R count byte bit
#1380 shift R -> Breg/rnd ; Breg = .5*x^2 (scaled)
#1381 adder: tmpC - Breg cin=1, roundmode
#1382 shift tmpC R count byte bit
#1383 sumreg:frac,rnd -> tmpC ; tmpC = x - .5x^2
#1384 NaN -> tmpA:frac ; tmpA = 1.5 (NaN = top two bits set)
#1385 shift R -> Breg/rnd ; Breg = x (unscaled)
#1386 adder: tmpA:frac - Breg cin=1, roundmode ; 1.5 - x
#1387 shift sumreg:frac,rnd L 0 bytes, 1 bits ; times 2
#1388 shift L -> sumreg:frac,sign,rnd ; sumreg = 3 - 2x
#1389 shift tmpC R count byte bit
#1390 shift R -> Breg/rnd ; Breg = x - .5x^2 (unscaled)
#1391 adder: sumreg:sign,frac,rnd - Breg cin=1, roundmode ; (3-2x) - (x-.5x^2)
#1392 shift sumreg:sign,frac,rnd R 0 bytes, 1 bits ; scale
#1393 shift R -> Breg/rnd ; Breg = (3-2x) - (x-.5x^2)
#1394 tmpC -> sumreg:frac,sign,rnd ; sumreg = x - .5x^2
#1395 call DIV_INT ; divide sumreg by Breg
#1396 sumreg:frac,rnd -> Breg/rnd
#1397 constant -> tmpB:frac ; constant 3/ln(2)
#1398 call MUL_INT ; multiply by constant
#1399 shift sumreg:frac,rnd L 0 bytes, 1 bits ; multiply by 2 to rescale
#1400 shift L -> sumreg:frac,rnd ; and store log(x) approx in sumreg
#1401 #15 -> loopcounter ; set up loop counter for pseudo-multiplication
#1402 jmp #1405 if not cordic[0] ; loop: if CORDIC bit set in shift register...
#1403 log const -> Breg/rnd ; get CORDIC log constant
#1404 adder: sumreg:frac,rnd + Breg cin=0, roundmode ; add to result
#1405 cordic shr ; shift CORDIC shift register
#1406 shift sumreg:sign,frac,rnd R 0 bytes, 1 bits ; shift right to scale
#1407 jmp #1410 if cordic==0 ; exit if CORDIC shift register is all zeros
#1408 shift R -> sumreg:frac,sign,rnd
#1409 jmp #1402 if not const latch zero ; loop if loop counter not zero
#1410 jmp #1414 if not sumreg[64] ; if overflow bit of result set...
#1411 shift sumreg:sign,frac,rnd R 0 bytes, 1 bits ; shift right to make result fit
#1412 shift R -> sumreg:frac,rnd
#1413 expAdj-- ; and adjust exponent by 1
#1414 call NORMALIZE_INT ; normalize the result
#1415 shift L -> tmpC ; tmpC = normalized significand
#1416 adder: tmpA:exp - Breg cin=1 ; adjust exponent of result for scale factors
#1417 expAdj -> Breg
#1418 adder: sumreg:frac - Breg cin=1
#1419 adder: sumreg:frac + 0 cin=1
#1420 sumreg:frac -> tmpA:exp ; tmpA:exp = tmpA:exp - Breg - expAdj + 1
#1421 st(0) -> tmpB ; get exponent of original argument
#1422 jmp #1446 if tmpB:tag ZERO ; if nonzero, add to the logarithm...
#1423 tmpA:exp -> Breg
#1424 adder: tmpB:exp - Breg cin=1
#1425 sumreg:frac -> expConv
#1426 sumreg:frac -> shiftcount ; to add, must shift tmpC to line up
#1427 jmp #1431 if exponent[6:14] != 0
#1428 zero -> Breg
#1429 shift tmpC L 0 bytes, 0 bits
#1430 jmp #1435
#1431 shift tmpC R count byte bit ; shift tmpC to compute the sticky bit
#1432 shift R -> Breg
#1433 shift tmpC L ~count byte bit
#1434 NOP
#1435 rounding(h) -> Breg[grs] ; get the rounding bits
#1436 jmp #1439 if unsigned sub ; check signs
#1437 adder: tmpB:frac + Breg cin=0, roundmode ; add if signs are equal
#1438 jmp #1444
#1439 adder: tmpB:frac - Breg cin=1, roundmode ; subtract if signs are unequal
#1440 call NORMALIZE_INT ; normalize the result
#1441 adder: tmpB:exp - Breg cin=1
#1442 sumreg:frac -> tmpB:exp
#1443 shift L -> sumreg:frac,rnd ; shift left to normalize
#1444 sumreg:frac,rnd -> tmpC ; and store in tmpC
#1445 tmpB:sign,exp -> tmpA:sign,exp
#1446 empty -> SP(0) tag ; pop stack
#1447 stackPtr++
#1448 st(0) -> tmpB ; get multiplier argument
#1449 tmpABsign -> tmpA sign ; get sign of tmpA⋅tmpB
#1450 jmp #1454 if not tmpB:tag ZERO ; if multiplying by 0:
#1451 tmpA sign -> tmpB sign ; return signed zero
#1452 tmpB -> st(0) ; store result in top of stack
#1453 RNI ; done: Run Next Instruction
#1454 jmp #1459 if tmpA:tag ZERO ; if log is 0, skip the multiply
#1455 tmpC -> Breg/rnd
#1456 call MUL_INT ; multiply result by argument
#1457 call MUL_END ; calculate exponent, etc.
#1458 call NONNORMAL_RESULT if not exp normal ; handle non-normal result
#1459 tmpA -> st(0) ; store the result
#1460 RNI ; done: Run Next Instruction
