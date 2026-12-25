Stock firmware read from the main board of a NeoDen YY1, SN 1645 (TY309 v1.4, STM32F407).

yy1-stock-a.bin, yy1-stock-b.bin   two identical reads of the 512 KB flash, from 0x08000000
yy1-otp.bin, yy1-uid.bin, yy1-options.bin   values specific to this one chip; don't write them to another
SHA256SUMS   checksums

The firmware is NeoDen's work and isn't covered by any licence in this repository.
Restoring it to a board has not been tested.
