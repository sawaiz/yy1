# Every button on NeoDen's screens

Decoded from the display's touch file (`13`) on SN 1645 by [`areas.py`](../tools/screens/areas.py). 270 of 370 areas; the rest are keys of the on-screen
keyboards. Page pictures: [SCREENS.md](SCREENS.md).

- **Box** is left, top, right, bottom in pixels, on the 1024 x 600 screen.
- **Address** is what the main board receives: `5A A5 06 83 <address> 01 <value>`. Addresses that only pages use never leave the display.
- **Opens** is a page the display changes to by itself, without asking the main board.


## Page 2

| Box | Kind | Address | Value | Opens |
|---|---|---|---|---|
| 742, 247, 986, 342 | button | `1153` | `0000` | 5 |
| 742, 344, 986, 439 | button | `1154` | `0000` | 7 |
| 742, 441, 986, 536 | button | `1155` | `0000` | 10 |
| 701, 15, 766, 77 | button | `1151` | `0000` |  |
| 701, 110, 765, 169 | button | `1152` | `0000` |  |
| 895, 8, 1020, 45 | button | `1156` | `0000` | 101 |
| 577, 485, 650, 571 | text entry | `1160` |  |  |
| 35, 20, 135, 125 | press, hold, release | `1140` |  |  |
| 38, 171, 138, 276 | press, hold, release | `1141` |  |  |
| 35, 320, 135, 425 | press, hold, release | `1142` |  |  |
| 35, 470, 135, 575 | press, hold, release | `1143` |  |  |
| 210, 22, 310, 127 | press, hold, release | `1144` |  |  |
| 213, 173, 313, 278 | press, hold, release | `1145` |  |  |
| 210, 322, 310, 427 | press, hold, release | `1146` |  |  |
| 210, 472, 310, 577 | press, hold, release | `1147` |  |  |
| 385, 21, 485, 126 | press, hold, release | `1148` |  |  |
| 388, 172, 488, 277 | press, hold, release | `1149` |  |  |
| 385, 321, 485, 426 | press, hold, release | `114a` |  |  |
| 385, 471, 485, 576 | press, hold, release | `114b` |  |  |
| 561, 20, 661, 125 | press, hold, release | `114c` |  |  |
| 564, 171, 664, 276 | press, hold, release | `114d` |  |  |
| 561, 320, 661, 425 | press, hold, release | `114e` |  |  |

## Page 4

| Box | Kind | Address | Value | Opens |
|---|---|---|---|---|
| 195, 552, 259, 600 | button | `1214` | `0000` | 102 |
| 639, 191, 855, 407 | press, hold, release | `1213` |  |  |
| 165, 191, 381, 407 | press, hold, release | `1210` |  |  |
| 400, 192, 616, 297 | press, hold, release | `1211` |  |  |
| 400, 303, 616, 408 | press, hold, release | `1212` |  |  |
| 915, 498, 1005, 583 | press, hold, release | `1255` |  |  |

## Page 5

| Box | Kind | Address | Value | Opens |
|---|---|---|---|---|
| 913, 498, 1008, 588 | button | `1255` | `0000` | 2 |
| 714, 106, 879, 213 | step up or down | `1251` |  |  |
| 714, 370, 879, 475 | step up or down | `1252` |  |  |
| 603, 213, 713, 367 | step up or down | `1253` |  |  |
| 879, 216, 988, 367 | step up or down | `1254` |  |  |
| 261, 510, 386, 574 | button | `1247` | `0000` |  |
| 396, 510, 521, 574 | button | `1248` | `0000` |  |
| 25, 23, 227, 92 | step up or down | `1240` |  |  |
| 25, 104, 227, 173 | step up or down | `1241` |  |  |
| 25, 186, 227, 255 | step up or down | `1242` |  |  |
| 26, 267, 228, 336 | step up or down | `1243` |  |  |
| 25, 348, 227, 417 | step up or down | `1244` |  |  |
| 25, 508, 227, 577 | step up or down | `1246` |  |  |
| 761, 256, 830, 325 | step up or down | `126d` |  |  |
| 259, 138, 361, 209 | step up or down | `124b` |  |  |
| 363, 138, 465, 209 | step up or down | `124c` |  |  |
| 258, 55, 360, 126 | step up or down | `1249` |  |  |
| 362, 55, 464, 126 | step up or down | `124a` |  |  |
| 259, 354, 361, 425 | step up or down | `124f` |  |  |
| 363, 354, 465, 425 | step up or down | `1250` |  |  |
| 258, 271, 360, 342 | step up or down | `124d` |  |  |
| 362, 270, 464, 341 | step up or down | `124e` |  |  |
| 949, 114, 1019, 177 | step up or down | `12be` |  |  |
| 26, 429, 226, 498 | step up or down | `1245` |  |  |

## Page 7

| Box | Kind | Address | Value | Opens |
|---|---|---|---|---|
| 243, 505, 501, 573 | button | `1412` | `0000` | 8 |
| 42, 199, 490, 319 | step up or down | `1425` |  |  |
| 41, 58, 491, 177 | step up or down | `1426` |  |  |
| 354, 339, 503, 411 | step up or down | `1416` |  |  |
| 761, 256, 830, 325 | step up or down | `1420` |  |  |
| 29, 467, 139, 562 | button | `1413` | `0000` |  |
| 714, 105, 879, 212 | step up or down | `1421` |  |  |
| 714, 370, 879, 475 | step up or down | `1422` |  |  |
| 603, 213, 713, 367 | step up or down | `1423` |  |  |
| 879, 216, 988, 367 | step up or down | `1424` |  |  |
| 82, 355, 218, 393 | number entry | `1418` |  |  |
| 900, 11, 988, 81 | button | `1427` | `0000` |  |
| 604, 12, 692, 82 | button | `1428` | `0000` |  |
| 706, 21, 886, 77 | number entry | `141b` |  |  |
| 915, 498, 1005, 583 | press, hold, release | `1410` |  |  |
| 790, 520, 844, 573 | step up or down | `1429` |  |  |
| 701, 522, 739, 571 | button | `142a` | `0000` |  |
| 611, 522, 649, 571 | button | `142b` | `0000` |  |

## Page 8

| Box | Kind | Address | Value | Opens |
|---|---|---|---|---|
| 244, 20, 500, 85 | button | `1480` | `0000` | 7 |
| 354, 263, 503, 335 | step up or down | `1466` |  |  |
| 761, 256, 830, 325 | step up or down | `1470` |  |  |
| 243, 505, 501, 573 | button | `1462` | `0000` | 9 |
| 36, 125, 495, 245 | step up or down | `1475` |  |  |
| 706, 21, 886, 77 | number entry | `146b` |  |  |
| 714, 105, 879, 212 | step up or down | `1471` |  |  |
| 714, 370, 879, 475 | step up or down | `1472` |  |  |
| 603, 213, 713, 367 | step up or down | `1473` |  |  |
| 879, 216, 988, 367 | step up or down | `1474` |  |  |
| 29, 467, 139, 562 | button | `1463` | `0000` |  |
| 915, 498, 1005, 583 | press, hold, release | `1410` |  |  |
| 900, 11, 988, 81 | button | `1477` | `0000` |  |
| 604, 12, 692, 82 | button | `1478` | `0000` |  |
| 135, 278, 236, 316 | number entry | `1465` |  |  |
| 91, 371, 162, 409 | number entry | `1467` |  |  |
| 196, 372, 267, 410 | number entry | `1468` |  |  |
| 388, 372, 489, 410 | number entry | `146e` |  |  |
| 791, 520, 845, 573 | step up or down | `1429` |  |  |
| 701, 522, 739, 571 | button | `142a` | `0000` |  |
| 611, 522, 649, 571 | button | `142b` | `0000` |  |

## Page 9

| Box | Kind | Address | Value | Opens |
|---|---|---|---|---|
| 915, 498, 1005, 583 | press, hold, release | `1410` |  |  |
| 244, 20, 502, 88 | button | `14b2` | `0000` | 8 |
| 761, 256, 830, 325 | step up or down | `14c0` |  |  |
| 706, 21, 886, 77 | number entry | `14bb` |  |  |
| 714, 105, 879, 212 | step up or down | `14c1` |  |  |
| 714, 370, 879, 475 | step up or down | `14c2` |  |  |
| 603, 213, 713, 367 | step up or down | `14c3` |  |  |
| 879, 216, 988, 367 | step up or down | `14c4` |  |  |
| 900, 11, 988, 81 | button | `14c7` | `0000` |  |
| 604, 12, 692, 82 | button | `14c8` | `0000` |  |
| 29, 467, 139, 562 | button | `14b3` | `0000` |  |
| 36, 125, 495, 245 | step up or down | `14c5` |  |  |
| 204, 280, 308, 318 | number entry | `14b6` |  |  |
| 791, 520, 845, 573 | step up or down | `1429` |  |  |
| 701, 522, 739, 571 | button | `142a` | `0000` |  |
| 611, 522, 649, 571 | button | `142b` | `0000` |  |

## Page 10

| Box | Kind | Address | Value | Opens |
|---|---|---|---|---|
| 617, 257, 717, 339 | button | `13a1` | `0000` |  |
| 466, 270, 610, 326 | number entry | `13a0` |  |  |
| 913, 498, 1008, 588 | button | `1255` | `0000` | 2 |

## Page 11

| Box | Kind | Address | Value | Opens |
|---|---|---|---|---|
| 65, 32, 324, 112 | button | `13c0` | `0000` | 17 |
| 913, 498, 1008, 588 | button | `1255` | `0000` | 2 |
| 65, 121, 324, 201 | button | `13c1` | `0000` | 33 |
| 877, 235, 993, 312 | button | `13c2` | `0000` | 2 |
| 522, 36, 631, 74 | number entry | `13d0` |  |  |
| 521, 102, 630, 140 | number entry | `13d1` |  |  |
| 833, 36, 942, 74 | number entry | `13d2` |  |  |
| 834, 100, 943, 138 | number entry | `13d3` |  |  |
| 238, 242, 374, 280 | number entry | `13e0` |  |  |
| 239, 298, 375, 336 | number entry | `13e1` |  |  |
| 238, 360, 374, 398 | number entry | `13e2` |  |  |
| 239, 426, 375, 464 | number entry | `13e3` |  |  |
| 238, 491, 374, 529 | number entry | `13e4` |  |  |
| 634, 242, 770, 280 | number entry | `13e5` |  |  |
| 635, 298, 771, 336 | number entry | `13e6` |  |  |

## Page 14

| Box | Kind | Address | Value | Opens |
|---|---|---|---|---|
| 279, 500, 366, 581 | button | `12b2` | `0000` |  |
| 532, 504, 610, 579 | button | `12b3` | `0000` |  |
| 714, 105, 879, 212 | step up or down | `12b9` |  |  |
| 714, 370, 879, 475 | step up or down | `12ba` |  |  |
| 603, 213, 713, 367 | step up or down | `12bb` |  |  |
| 879, 216, 988, 367 | step up or down | `12bc` |  |  |
| 26, 396, 230, 586 | step up or down | `12b1` |  |  |
| 900, 13, 988, 83 | button | `12b8` | `0000` |  |
| 604, 12, 692, 82 | button | `12b7` | `0000` |  |
| 1030, 0, 1040, 10 | popup list | `12b4` |  |  |
| 432, 141, 500, 193 | button | `12b6` | `0000` |  |
| 759, 255, 832, 327 | button | `12bd` | `0000` |  |
| 126, 139, 218, 181 | number entry | `1332` |  |  |
| 706, 21, 886, 77 | number entry | `12c4` |  |  |
| 949, 114, 1019, 177 | step up or down | `12be` |  |  |
| 915, 498, 1005, 583 | press, hold, release | `12c3` |  |  |
| 529, 39, 574, 77 | button | `12bf` | `0000` | 109 |
| 619, 107, 674, 158 | number entry | `12c9` |  |  |

## Page 16

| Box | Kind | Address | Value | Opens |
|---|---|---|---|---|
| 247, 137, 417, 188 | button | `1502` | `0000` |  |
| 381, 332, 551, 383 | button | `150b` | `0000` |  |
| 574, 451, 693, 507 | button | `150c` | `0000` |  |
| 107, 71, 193, 123 | button | `1500` | `0000` |  |
| 428, 69, 514, 121 | button | `1501` | `0000` |  |
| 510, 270, 562, 305 | button | `150e` | `0000` | 103 |
| 949, 114, 1019, 177 | step up or down | `12be` |  |  |
| 761, 256, 830, 325 | step up or down | `150a` |  |  |
| 706, 21, 886, 77 | number entry | `1511` |  |  |
| 900, 13, 988, 83 | button | `1504` | `0000` |  |
| 604, 13, 692, 83 | button | `1503` | `0000` |  |
| 714, 106, 879, 213 | step up or down | `1506` |  |  |
| 714, 370, 879, 475 | step up or down | `1507` |  |  |
| 603, 213, 713, 367 | step up or down | `1508` |  |  |
| 879, 216, 988, 367 | step up or down | `1509` |  |  |
| 574, 520, 693, 576 | button | `150d` | `0000` | 27 |
| 460, 207, 567, 249 | number entry | `1555` |  |  |
| 103, 141, 210, 183 | number entry | `1550` |  |  |
| 84, 208, 191, 250 | number entry | `1551` |  |  |
| 255, 208, 362, 250 | number entry | `1553` |  |  |
| 915, 498, 1005, 583 | press, hold, release | `1510` |  |  |
| 160, 281, 302, 321 | number entry | `1557` |  |  |
| 160, 335, 302, 375 | number entry | `1558` |  |  |
| 160, 487, 302, 527 | number entry | `155d` |  |  |
| 159, 539, 301, 579 | number entry | `155e` |  |  |
| 160, 386, 300, 425 | number entry | `1559` |  |  |
| 160, 437, 300, 476 | number entry | `155b` |  |  |
| 215, 72, 360, 118 | text entry | `1570` |  |  |
| 135, 3, 288, 50 | text entry | `1580` |  |  |

## Page 17

| Box | Kind | Address | Value | Opens |
|---|---|---|---|---|
| 807, 310, 911, 374 | button | `13f0` | `0000` | 18 |
| 921, 503, 999, 578 | button |  | `0000` | 11 |

## Page 18

| Box | Kind | Address | Value | Opens |
|---|---|---|---|---|
| 447, 332, 551, 403 | button | `13f1` | `0000` | 19 |
| 921, 503, 999, 578 | button |  | `0000` | 11 |
| 714, 105, 879, 212 | step up or down | `13f4` |  |  |
| 714, 370, 879, 475 | step up or down | `13f5` |  |  |
| 603, 213, 713, 367 | step up or down | `13f6` |  |  |
| 879, 216, 988, 367 | step up or down | `13f7` |  |  |

## Page 19

| Box | Kind | Address | Value | Opens |
|---|---|---|---|---|
| 447, 332, 551, 403 | button | `13f2` | `0000` | 32 |
| 921, 503, 999, 578 | button |  | `0000` | 11 |
| 714, 105, 879, 212 | step up or down | `13f4` |  |  |
| 714, 370, 879, 475 | step up or down | `13f5` |  |  |
| 603, 213, 713, 367 | step up or down | `13f6` |  |  |
| 879, 216, 988, 367 | step up or down | `13f7` |  |  |

## Page 27

| Box | Kind | Address | Value | Opens |
|---|---|---|---|---|
| 915, 498, 1005, 583 | press, hold, release | `15b0` |  | 16 |
| 38, 130, 108, 188 | step up or down | `15b1` |  |  |
| 38, 210, 108, 268 | step up or down | `15b2` |  |  |
| 38, 290, 108, 348 | step up or down | `15b3` |  |  |
| 38, 370, 108, 428 | step up or down | `15b4` |  |  |
| 144, 131, 317, 185 | number entry | `15c1` |  |  |
| 144, 212, 317, 266 | number entry | `15c2` |  |  |
| 144, 292, 317, 346 | number entry | `15c3` |  |  |
| 144, 372, 317, 426 | number entry | `15c4` |  |  |
| 388, 130, 495, 185 | number entry | `15b6` |  |  |
| 624, 131, 731, 186 | number entry | `15b7` |  |  |
| 864, 131, 971, 186 | number entry | `15b8` |  |  |
| 388, 211, 495, 266 | number entry | `15ba` |  |  |
| 624, 212, 731, 267 | number entry | `15bb` |  |  |
| 864, 212, 971, 267 | number entry | `15bc` |  |  |
| 388, 291, 495, 346 | number entry | `15c6` |  |  |
| 624, 292, 731, 347 | number entry | `15c7` |  |  |
| 864, 292, 971, 347 | number entry | `15c8` |  |  |
| 388, 372, 495, 427 | number entry | `15ca` |  |  |
| 624, 373, 731, 428 | number entry | `15cb` |  |  |
| 864, 373, 971, 428 | number entry | `15cc` |  |  |

## Page 28

| Box | Kind | Address | Value | Opens |
|---|---|---|---|---|
| 279, 288, 387, 326 | number entry | `12c6` |  |  |
| 424, 289, 533, 327 | number entry | `12c7` |  |  |
| 595, 275, 746, 339 | press, hold, release | `12c8` |  |  |

## Page 29

| Box | Kind | Address | Value | Opens |
|---|---|---|---|---|
| 916, 497, 1006, 582 | press, hold, release | `1630` |  |  |
| 320, 258, 418, 320 | button | `1634` | `0000` |  |
| 121, 138, 306, 200 | button | `1631` | `0000` |  |
| 122, 258, 307, 320 | button | `1633` | `0000` |  |
| 319, 138, 417, 200 | button | `1632` | `0000` |  |
| 749, 514, 847, 576 | button | `1635` | `0000` |  |
| 761, 256, 830, 325 | step up or down | `163a` |  |  |
| 714, 105, 879, 212 | step up or down | `1636` |  |  |
| 714, 370, 879, 475 | step up or down | `1637` |  |  |
| 603, 213, 713, 367 | step up or down | `1638` |  |  |
| 879, 216, 988, 367 | step up or down | `1639` |  |  |
| 179, 495, 293, 537 | number entry | `1648` |  |  |
| 328, 495, 443, 537 | number entry | `164a` |  |  |
| 589, 92, 632, 136 | button | `163b` | `0000` | 107 |

## Page 30

| Box | Kind | Address | Value | Opens |
|---|---|---|---|---|
| 915, 498, 1005, 583 | press, hold, release | `16d0` |  | 4 |
| 483, 414, 550, 454 | number entry | `16d1` |  |  |
| 736, 290, 805, 330 | number entry | `16d2` |  |  |
| 316, 158, 415, 200 | number entry | `16d3` |  |  |
| 203, 255, 302, 297 | number entry | `16d4` |  |  |

## Page 32

| Box | Kind | Address | Value | Opens |
|---|---|---|---|---|
| 921, 503, 999, 578 | button |  | `0000` | 11 |
| 452, 336, 549, 397 | button | `13f3` | `0000` | 11 |
| 714, 105, 879, 212 | step up or down | `13f4` |  |  |
| 714, 370, 879, 475 | step up or down | `13f5` |  |  |
| 603, 213, 713, 367 | step up or down | `13f6` |  |  |
| 879, 216, 988, 367 | step up or down | `13f7` |  |  |

## Page 33

| Box | Kind | Address | Value | Opens |
|---|---|---|---|---|
| 921, 503, 999, 578 | button |  | `0000` | 11 |
| 451, 336, 548, 397 | button | `13f8` | `0000` | 34 |
| 714, 105, 879, 212 | step up or down | `13f4` |  |  |
| 714, 370, 879, 475 | step up or down | `13f5` |  |  |
| 603, 213, 713, 367 | step up or down | `13f6` |  |  |
| 879, 216, 988, 367 | step up or down | `13f7` |  |  |

## Page 34

| Box | Kind | Address | Value | Opens |
|---|---|---|---|---|
| 921, 503, 999, 578 | button |  | `0000` | 11 |
| 451, 336, 548, 397 | button | `13f9` | `0000` | 35 |
| 714, 105, 879, 212 | step up or down | `13f4` |  |  |
| 714, 370, 879, 475 | step up or down | `13f5` |  |  |
| 603, 213, 713, 367 | step up or down | `13f6` |  |  |
| 879, 216, 988, 367 | step up or down | `13f7` |  |  |

## Page 35

| Box | Kind | Address | Value | Opens |
|---|---|---|---|---|
| 921, 503, 999, 578 | button |  | `0000` | 11 |
| 451, 336, 548, 397 | button | `13fa` | `0000` | 36 |
| 714, 105, 879, 212 | step up or down | `13f4` |  |  |
| 714, 370, 879, 475 | step up or down | `13f5` |  |  |
| 603, 213, 713, 367 | step up or down | `13f6` |  |  |
| 879, 216, 988, 367 | step up or down | `13f7` |  |  |

## Page 36

| Box | Kind | Address | Value | Opens |
|---|---|---|---|---|
| 921, 503, 999, 578 | button |  | `0000` | 11 |
| 451, 336, 548, 397 | button | `13fb` | `0000` | 11 |
| 714, 105, 879, 212 | step up or down | `13f4` |  |  |
| 714, 370, 879, 475 | step up or down | `13f5` |  |  |
| 603, 213, 713, 367 | step up or down | `13f6` |  |  |
| 879, 216, 988, 367 | step up or down | `13f7` |  |  |

## Page 108

| Box | Kind | Address | Value | Opens |
|---|---|---|---|---|
| 14, 84, 1017, 552 | page slide |  |  |  |

## Page 112

| Box | Kind | Address | Value | Opens |
|---|---|---|---|---|
| 14, 84, 1017, 552 | page slide |  |  |  |

## Page 113

| Box | Kind | Address | Value | Opens |
|---|---|---|---|---|
| 14, 84, 1017, 552 | page slide |  |  |  |

## Page 114

| Box | Kind | Address | Value | Opens |
|---|---|---|---|---|
| 14, 84, 1017, 552 | page slide |  |  |  |

## Page 115

| Box | Kind | Address | Value | Opens |
|---|---|---|---|---|
| 14, 84, 1017, 552 | page slide |  |  |  |

## Page 116

| Box | Kind | Address | Value | Opens |
|---|---|---|---|---|
| 12, 84, 1015, 552 | page slide |  |  |  |

## Page 117

| Box | Kind | Address | Value | Opens |
|---|---|---|---|---|
| 11, 84, 1014, 552 | page slide |  |  |  |

## Page 118

| Box | Kind | Address | Value | Opens |
|---|---|---|---|---|
| 11, 84, 1014, 552 | page slide |  |  |  |

## Page 119

| Box | Kind | Address | Value | Opens |
|---|---|---|---|---|
| 10, 84, 1013, 552 | page slide |  |  |  |

## Page 120

| Box | Kind | Address | Value | Opens |
|---|---|---|---|---|
| 11, 84, 1014, 552 | page slide |  |  |  |

## Page 121

| Box | Kind | Address | Value | Opens |
|---|---|---|---|---|
| 10, 84, 1013, 552 | page slide |  |  |  |
