# Trying the app on a simulated phone

With Google's Android emulator and a system image that allows `adb root` (`system-images;android-35;default;x86_64`; tried with `android-29` too),
720 × 1480 points at 320 dpi. In `desktop/`:

```bash
python3.14 build_apk.py x86_64
adb install -r "dist/Drawing Robot x86_64.apk"
```

- Without KVM (`-accel off`) all of it is very slow: 3 min until Android runs, 100 s for the first start of the app after an install.
- On a slow PC Android starts again and again, because it gives each of its parts only 60 s. 20 times as long, as soon as `adb` answers:
  `adb root; adb shell setprop ro.hw_timeout_multiplier 20; adb shell "stop; start"`
- NumPy crashes there on Android 15, because the pretend processor reads 16 bytes where it should read 8. This helps:
  `adb root; adb shell setprop wrap.org.drawingrobot LIBC_DEBUG_MALLOC_OPTIONS=rear_guard=64`
- `adb shell input tap X Y` is much shorter than a real finger. Use `adb shell input swipe X Y X Y 150`: faults showed only then.
- `fingers.c` moves two fingers at once. Python's errors are in `adb logcat` under `python.stderr`.

**With a plotter on the phone's USB cable** (Android's own USB system is used, only the board and the socket are pretend). Compile for the phone:

```bash
NDK=../.build/apk/android-ndk-r30-linux.zip.files/android-ndk-r30/toolchains/llvm/prebuilt/linux-x86_64/bin
$NDK/clang --target=x86_64-linux-android29 -O1 -Wall -o /tmp/board tests/phone/board.c
```

Once after each start of the phone (`host.sh` starts Android again, wait until it is calm):

```bash
adb root
adb push /tmp/board tests/phone/host.sh tests/phone/plug.sh /data/local/tmp/
adb shell chmod 755 /data/local/tmp/board
adb shell sh /data/local/tmp/host.sh
```

Then the pretend Marlin on the PC (here 60 times as fast as the real one), and the cable:

```bash
python tests/phone/pc.py 7001 60 &
adb shell ip rule add to 10.0.2.2 lookup main pref 9000     # Android 15 only
adb shell sh /data/local/tmp/plug.sh setup 7001
adb shell sh /data/local/tmp/plug.sh in                     # or out
```
