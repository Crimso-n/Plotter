# ESP3D 3.0 for the XIAO ESP32-S3

Source: https://github.com/luc-github/ESP3D (branch `3.0`). Two changes from stock:

1. `esp3d/configuration.h`: `#define DEFAULT_FW MARLIN`
2. `platformio.ini`: add

```ini
[env:xiao-esp32s3]
extends = env:esp32-s3
board_upload.flash_size = 8MB
board_build.partitions = default_8MB.csv
```

Build: `pio run -e xiao-esp32s3`. `esp3d-xiao-esp32s3-merged.bin` = bootloader (0x0) + partitions (0x8000)
+ boot_app0 (0xe000) + app (0x10000), merged with `esptool.py --chip esp32s3 merge_bin`.
