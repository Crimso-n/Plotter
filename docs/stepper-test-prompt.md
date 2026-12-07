# Stepper test on the SKR: prompt for a Claude Code session on the plotter computer

Before pasting: **power off**, plug one NEMA17 motor into the **XM** port (if the cable's board end is a Dupont plug, make sure it sits fully down on all 4 pins and tape it), then power on and connect USB. Close Pronterface or any serial monitor.

Paste everything below the line into Claude Code on the Windows computer the SKR is plugged into.

---

Test one stepper motor on my pen plotter. The board is a BTT SKR Mini E3 V3.0 with Marlin 2.1.2.5 (TMC2209 drivers over UART, 80 steps/mm),
plugged into this computer over USB. One NEMA17 is on the **XM** port; nothing else moves and nothing is homed, there are no endstops wired yet.
**Only send the commands listed here. Never send G28, never move Y or Z, and never move more than 40 mm at a time.**

1. Find the board's COM port in PowerShell (`[System.IO.Ports.SerialPort]::GetPortNames()` and
   `Get-CimInstance Win32_PnPEntity | Where-Object { $_.Name -match 'COM\d' } | Select-Object Name`). Ask me if there are several.
2. Talk to it with .NET SerialPort from PowerShell, 115200 baud, 8N1, newline `\n`. Wait 3 s after opening (it may reset) and print what it sent.
   Send one command at a time and read lines until one starts with `ok` (time out after 10 s; moves take time). Close the port at the end, even after an error.
   ```powershell
   $p = New-Object System.IO.Ports.SerialPort 'COM3',115200,'None',8,'One'
   $p.NewLine = "`n"; $p.ReadTimeout = 1000; $p.DtrEnable = $true; $p.Open(); Start-Sleep 3; $p.ReadExisting()
   function Send($c, $s = 10) { $p.WriteLine($c); $o = @(); $t = Get-Date
     while (((Get-Date) - $t).TotalSeconds -lt $s) { try { $l = $p.ReadLine(); $o += $l; if ($l -match '^ok') { break } } catch {} }
     "$c  ->  $($o -join ' | ')" }
   ```
3. Send in this order and show me every reply:
   - `M115`: must report Marlin 2.1.2.5. If not, stop and tell me.
   - `M122`: TMC driver report. Look at the X column: it should not say "not connected", "error" or show all-zero/all-F values. If it does, stop and tell me.
   - `M211 S0` (software endstops off for this test), `G91` (relative).
   - `G1 X10 F600`, then `M400` (wait until the move is done). Then ask me: did the motor turn about a quarter turn, smoothly?
   - `G1 X-10 F600`, `M400`. Ask me: did it turn back the other way?
   - `G1 X40 F1500`, `M400`. Ask me: one full turn?
   - Always finish with `M18` (motors off), `M211 S1`, `G90`, even if something went wrong earlier.
4. If the motor buzzes or shakes but doesn't turn: the coil pairs are mixed up (with the motor unplugged, black–green and blue–red should each measure a few ohms).
   If nothing happens and M122 looks fine: the plug isn't seated, or the 24 V supply is off.
5. Report: the COM port, the M115 and M122 (X) replies, each command's reply, and what I said the motor did.
