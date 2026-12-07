# ESP3D 3.0 for the XIAO ESP32-S3

Source: https://github.com/luc-github/ESP3D (branch `3.0`). Three changes from stock:

1. `esp3d/configuration.h`: `#define DEFAULT_FW MARLIN`
2. `esp3d/configuration.h`: uncomment `#define ESP_ACCESS_CONTROL_ALLOW_ORIGIN`. This lets the Drawing Robot
   app send jobs from a file on your PC or phone, not only from a page that ESP3D itself serves.
3. `platformio.ini`: copy `partitions_8MB_bigfs.csv` into the ESP3D folder and add

```ini
[env:xiao-esp32s3]
extends = env:esp32-s3
board_upload.flash_size = 8MB
board_build.partitions = partitions_8MB_bigfs.csv
```

The partition table keeps two 2 MB app slots, so web updates still work, and gives the job storage (LittleFS)
3,968 KB. The stock 8 MB table only has about 1.4 MB, too small for a detailed A3 drawing.

Build: `pio run -e xiao-esp32s3`. `esp3d-xiao-esp32s3-merged.bin` = bootloader (0x0) + partitions (0x8000)
+ boot_app0 (0xe000) + app (0x10000), merged with `esptool.py --chip esp32s3 merge_bin`. Flash it at 0x0.
Flashing the new partition table erases anything stored on the old one.

**Use `esp3d-xiao-esp32s3-merged-dio.bin`.** The QIO/80 MHz bootloader header boot-looped on a real XIAO ESP32-S3 (`rst:0x7 TG0WDT_SYS_RST … ets_loader.c 78`). The `-dio` file is the same image with the header set to DIO/40 MHz:
`esptool --chip esp32s3 merge-bin --flash-mode dio --flash-freq 40m --flash-size 8MB -o esp3d-xiao-esp32s3-merged-dio.bin 0x0 esp3d-xiao-esp32s3-merged.bin`. Tested: boots, AP up, LittleFS 3.87 MB.
