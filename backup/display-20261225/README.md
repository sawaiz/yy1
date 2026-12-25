# NeoDen's touchscreen files, SN 1645

All 64 files of the YY1's DWIN DMG10600C070_03WTC display, read over its serial line on 25 December 2026. Each matched the
checksum the display works out itself (`checksums.json`); check your copy with `shasum -a 256 -c SHA256SUMS`.

- `00.bin` to `63.bin`: the display's 16 MB flash, 256 KB a file. What each holds: [DISPLAY.md](../../docs/DISPLAY.md#backup-of-the-stock-screens)
- `pictures/32`: 57 full pages. `pictures/60` and `62`: icons. Unpacked from the files, picture data unchanged

Restore with `tools/bench/screen_install.py`. This is tested on SN 1645; another machine may have different screen files. The display's own system is not included.

**These files are NeoDen's work** and aren't covered by any licence in this repository. They are here to repair and study a YY1.
