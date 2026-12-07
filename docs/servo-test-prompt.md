# Servo test on the SKR: prompt for a Claude Code session on the plotter computer

Paste everything below the line into Claude Code running on the Windows computer the SKR is plugged into
(Claude desktop app, or `claude` in a terminal in the Plotter folder).

---

Test the pen-lift servo on my pen plotter. The board is a BTT SKR Mini E3 V3.0 running Marlin 2.1.2.5, plugged into this computer over USB.
The MG90S servo is on the SERVOS header (PA1) and is moved with `M280 P0 S<angle>`. The 24 V supply is on. No motors or
pen mechanism are attached yet, so **do not send any motion or homing commands (no G0, G1, G28, M17)**. Only the commands listed below.

1. Close nothing yourself, but make sure no other program has the port open (ask me if opening it fails with "access denied";
   Pronterface or an Arduino serial monitor may be holding it).
2. Find the board's COM port in PowerShell:
   `[System.IO.Ports.SerialPort]::GetPortNames()` and
   `Get-CimInstance Win32_PnPEntity | Where-Object { $_.Name -match 'COM\d' } | Select-Object Name`
   The SKR usually shows as "USB Serial Device (COMx)" or an STM32 virtual COM port. If several ports appear, ask me which one.
3. Talk to it with .NET's SerialPort from PowerShell (nothing to install), 115200 baud, 8N1, newline `\n`.
   Opening the port can reset the board, so wait 3 s after opening and print whatever it sent on startup.
   Send one command at a time and read lines until one starts with `ok` (time out after 5 s). For example:
   ```powershell
   $p = New-Object System.IO.Ports.SerialPort 'COM3',115200,'None',8,'One'
   $p.NewLine = "`n"; $p.ReadTimeout = 1000; $p.DtrEnable = $true; $p.Open(); Start-Sleep 3; $p.ReadExisting()
   function Send($c) { $p.WriteLine($c); $o = @(); $t = Get-Date
     while (((Get-Date) - $t).TotalSeconds -lt 5) { try { $l = $p.ReadLine(); $o += $l; if ($l -match '^ok') { break } } catch {} }
     "$c  ->  $($o -join ' | ')" }
   ```
   Always `$p.Close()` at the end, even after an error.
4. Send, in this order, and show me each reply:
   - `M115`: the firmware should report Marlin 2.1.2.5. If it's a different firmware or no reply, stop and tell me
     (it may need flashing: `firmware/marlin/firmware.bin` copied to a FAT32 microSD as `firmware.bin`, then power on).
   - `M502` then `M500`: load and save the new defaults (only needed once after flashing).
   - `M280 P0 S90`, wait 1 s, then `M280 P0 S30`, wait 1 s, `M280 P0 S120`, wait 1 s, `M280 P0 S90`.
     Stay between 10 and 170.
5. After the servo commands, ask me whether the servo actually moved (you can't see it). If it didn't:
   "ok" but no movement usually means the plug is reversed (brown must be on GND, marked −) or the 24 V supply is off;
   "Unknown command" for M280 means the old firmware is still on the board; jitter means weak power or an angle against the stop.
6. Report: the COM port, the M115 reply, every command's reply, and whether the servo moved.
