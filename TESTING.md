# duettat: tests at the instrument

One row per test, written before it is run; results go in `planning.md` (section 1 for the probes, section 3 for the
phases), with the date and the version. The tests in `tests/` run anywhere, on the simulator and a fake ICL that
answers with ICL's own bytes (`pytest`); these need the instrument PC. **Remote?**: whether a person must be at the
Duetta (the rest runs over Remote Desktop or SSH).

`duettat icl "<command>" ...` sends only ICL's read-only queries, `get <parameter>` and `set log_commands 0|1`;
anything else is refused before anything is sent (planning.md section 1).

## Phase 0: the PC and ICL, the Duetta off (2026-12-15; planning.md section 1, probes 1-5)

| Test | Steps | Passed if | Remote? |
|---|---|---|---|
| P1-P5 | `duettat probe`: EzSpec closed; its start page; its acquisition interface offline; with 2026.12.15.3 and .4 | done: ICL answers on 25000 offline, every query and parameter read (planning.md) | no |
| L0 | EzSpec offline in its acquisition interface: `duettat icl "get log_commands" "set log_commands 1" "get log_commands" "inst_getInstState"`, then the search for ICL's log below, then `duettat icl "set log_commands 0" "get log_commands"` | the set answers code 0, `get log_commands` reads 1 then 0; the newest log (if one is written offline) shows the commands | no |

The search for ICL's logs (PowerShell):

```
Get-ChildItem -Recurse $env:APPDATA, $env:LOCALAPPDATA, "$env:USERPROFILE\Documents" -Filter icl_log*.txt -ErrorAction SilentlyContinue | Sort-Object LastWriteTime | Select-Object -Last 5 FullName, LastWriteTime
```

L0 with 2026.12.15.5 (2026-12-15): `put log_commands 1` answered "Error: Unknown command", -501 (ICL's setter is `set`); `log_commands` stayed 0; no `icl_log*.txt` under AppData or Documents. Again with .6.
**L0 passed with 2026.12.15.6** (19:00): `set log_commands 1` answered "log_commands set to: 1", code 0; `get log_commands` read 1; `set log_commands 0` put it back (read 0). Where ICL writes the commands it logs: R3.

## Phase 1: reading, the Duetta on (2026-12-16)

| Test | Steps | Passed if | Remote? |
|---|---|---|---|
| R1 | The Duetta switched on (front button blue), EzSpec in its acquisition interface, the instrument initialized: `duettat probe` | `duetta_usb` present; ICL's `inst_isConnected` 1, `inst_status` and `inst_configuration` answer (code 0), `lmb_*` and `spg_*` filled (firmware 2.78 and FPGA A.015 as the factory log, the CCD found, `spg_fitParams` not all 1: the CCD's coefficients 1120.83, -0.328743, -5.87034e-05, 2.41194e-09); `inst_configuration` compared with `acq.HardwareConfig` in a run's `.ezspec_data` (planning.md section 1: the same XML?) | someone to switch it on |
| R2 | Beside R1: a screenshot of EzSpec's View > Status (and the lamp's state) | every value EzSpec shows is in R1's output, in the same words or numbers | no |
| R3 | `duettat icl "set log_commands 1"`; in EzSpec: an **absorbance spectrum** (New Method > Absorbance and Transmission > Spectra, EzSpec's defaults, Mode Both) on a water cuvette, then an **emission spectrum** (EzSpec's Water Raman: excitation 350 nm, emission 365-500 nm, band passes 5 nm, 20 s, 2 accumulations); then `duettat icl "set log_commands 0"` | both data folders hold `icl_log.txt` with every command EzSpec sent (`inst_appendAcqSet ...`, `inst_acqStart`...) and their replies; the folders (`icl_log.txt`, `.ezspec_method`, `.ezspec_data`, `.ezspec_raw`) copied to the Mac for planning.md | someone to load the cuvette |
| R3b | EzSpec in its acquisition interface, idle: `duettat icl-check` (300-800 nm, 2 nm, 0.05 s, 5 nm: this morning's sample phase), then copy the newest `C:\ProgramData\HORIBA Scientific\EzSpec\icl_logs\*.log` | every reply code 0 (if `inst_checkAcq` asks for an argument: `--check-arg 0`); ICL's log shows Method Index 0, three sets, `UID_MOTOR_MONO` 800, 698, 438, `UID_MOTOR_EXC_FW` 3, 2, 5, `UID_MOTOR_EXC_SLIT` 4, as EzSpec's run; nothing moves | no |
| R4 | From the Mac, while EzSpec runs: `ssh <user>@<pc> duettat icl inst_getInstState "get node_version"` | ICL answers over SSH (another Windows session): duettat needs no bridge in the desktop session for ICL | no |
| R5 | EzSpec closed, the Duetta still on: `duettat probe` | record: is `icl.exe` still running (does ICL outlive EzSpec)? is the Duetta present in Windows? | no |
| R6 | EzSpec closed (no `icl.exe` running), the Duetta on: start `icl.exe` alone from its folder; `duettat icl inst_isConnected inst_getHdwInitState inst_getInstState "get node_version"`; then stop it (`Stop-Process -Name icl`) before opening EzSpec | record: does ICL run without EzSpec, answer on 25000, see the Duetta (connected? its init state?); nothing moves (no `inst_initialize`: that is the next test, with a person there) | no |
| R7 | After R6, ICL still alone (EzSpec closed), a person at the Duetta, the sample lid closed: `duettat icl inst_getInstState`, then at the PC `duettat icl-init --yes`, then `inst_getInstState` every few seconds until it is no longer Initializing; then `duettat instrument`; then stop ICL | ICL initializes the Duetta as EzSpec's EZ does (EzSpec's log, 2026-12-16 10:36:32-10:36:53: about 21 s, the motors homing); afterwards Idle and `duettat instrument` as C1 | yes: the motors home |
| R8 | After R7 (ICL alone, initialized, Idle), Nicola at the Duetta, a cuvette of water in the holder, the lid closed: `duettat icl-acquire --yes` (300-800 nm, 2 nm, 0.05 s, 5 nm: this morning's sample phase); send the folder it names (result.json, packets.json, packets.bin); then `Stop-Process -Name icl` | ICL Prepping, Prepped, running, Stopped, Idle (about a minute, as EzSpec's sample phase: 10:47:54-10:48:25); packets on the binary channel, their kinds and sizes in packets.json | yes: the Duetta moves, its shutters open |
| R9 | After R7, a run started with `duettat icl-acquire --yes`: one Ctrl+C about 10 s into LMB_Running, then wait | duettat sends `inst_acqStop`, ICL stops (LMB_Stopping, Idle), the result written; ICL still runs | yes |
| R10 | Then a whole run as R8, then the lid opened 10 s and closed, then `duettat icl inst_getInstState` | the run as R8's (its points against R8's); ICL alive after the lid's events | yes |
| R11 | The lid open, a whole run as R8 (`icl-acquire --yes`) | does ICL refuse, or scan with the lid open? the readings against R8's | yes |
| R12 | duettat's ICL running and initialized, the lid closed: open EzSpec, click EZ; then `duettat probe` | what EzSpec does with an ICL it did not start | no |

**R3 (10:47-10:59)**: EzSpec's absorbance run (Sample A, water) with `log_commands` 1: no command lines anywhere
(planning.md section 1, "The command stream"); ICL's session logs found in `C:\ProgramData\HORIBA
Scientific\EzSpec\icl_logs`. **R3b passed** (2026.12.16.1, 11:12): `duettat icl-check`, ICL Idle before and after,
every reply code 0; `inst_appendAcqSet` answered 28, 8, 8 (the parameters taken, the method index aside);
`inst_checkAcq` answered 4779, 251, 0 (ms, points, 0); ICL's log: Method Index 0, `UID_MOTOR_MONO` 800/698/438,
`UID_MOTOR_EXC_FW` 3/2/5, `UID_MOTOR_EXC_SLIT` 4, scan counts 51/130/70, 4.7798 s: EzSpec's run's own. ICL's session
log restarted at 11:01:53 (EzSpec restarted? to ask).
**R4 passed** (11:26): `ssh <user>@<pc> duettat icl inst_getInstState` from the Mac answered "Idle": ICL is reached from an SSH session (another Windows session), so duettat needs no bridge in the desktop session for ICL. ("X11 forwarding request failed": the Mac's ssh asking for X11; `ssh -x` silences it.)
**R5** (11:27): EzSpec's main window closed, its launcher still open, the Duetta on: only `launcher.exe` runs; **ICL is gone** (25000 refused); both USB devices present. ICL lives as long as EzSpec's acquisition window (`developermode.exe`). The 11:01:53 ICL session: EzSpec's acquisition window opened again (a method saved at 11:02:42), not duettat's setup.
EzSpec closed altogether (11:28): no HORIBA process; ICL refused; the Duetta and its CCD still present on USB (Status OK): the hardware is there whenever something starts `icl.exe`.

**R1 passed** (2026.12.15.6, 2026-12-16 10:38). While initializing (10:37): `inst_isConnected` 1,
`inst_getHdwInitState` 1, `inst_getInstState` "Initializing", `inst_status` refused (-127, "Error Inst Event/Command
Not Handled"), `inst_configuration` silent beyond 3 s. Initialized: `inst_getHdwInitState` 2, state "Idle",
`inst_status` the live state as XML (below), `inst_configuration` the same XML as a run's `acq.HardwareConfig`
(lamp 235.9 h, 103 starts), `lmb_lampStatus` 1, `spg_nFound` 1, `spg_version` "Elite Ver 3.005.4", `spg_pi` 14,
`spg_gain` 1, `spg_canAvg` 1, `spg_fitParams` the CCD's coefficients, `inst_forceLmbV` 255; both USB devices present.

## Phase 2: the read-only version from the chat (2026.12.16.2)

First, once, at the PC: `duettat profile show`, then `duettat profile set reviewed true` (a request on the instrument
is refused until a person has reviewed the profile).

| Test | Steps | Passed if | Remote? |
|---|---|---|---|
| C1 | EzSpec in its acquisition window, the Duetta initialized: `duettat instrument`, at the PC and over SSH from the Mac | reachable, ready, ICL "Idle", the excitation, band passes, filters, shutters, lamp, lid, holder and CCD temperature as EzSpec's View > Status shows them | no |
| C2 | `duettat run examples\studies.json` (a `reading` and a 1 s `wait`), then `duettat study-status <id> --wait 20` | finished; the reading's values as C1's | no |
| C3 | The Claude app on the Mac with `duettat connect`'s entry: "What is the Duetta's state?" | it calls `instrument` or runs a `reading`; it reports EzSpec's names (Current Status of Duetta) and units (nm, µA, °C), adds no cause and no step in EzSpec of its own | no |
| C4 | Close EzSpec's acquisition window; C1 and C3 again | not reachable, the reason says to open EzSpec and click EZ; the chat says so and does not suggest a way around | no |
| C5 | Reopen EzSpec, click EZ; `duettat instrument` during its initialization, then after | "Initializing": not ready, waiting for Idle; then ready | no |
| C6 | `duettat run` a `diagnostics` (the admin's) | the configuration (lamp hours, filter lists, the CCD's coefficients), ICL's version, the crossovers 700 and 440, the error log | no |
| C7 | The session window (Start > duettat > duettat session) with EzSpec open | its rows: ICL Idle, lamp On, lid Closed, the holder, the excitation, the CCD temperature, refreshed every few seconds; opening the lid shows Open | someone for the lid |

**C1 passed** (2026.12.16.2, 11:47-11:49): `duettat instrument` at the PC and over SSH from the Mac (`ssh -x
<user>@<pc> duettat instrument`): reachable, ready, "Idle", the same values both ways (the CCD 5.07 and 5.09 °C:
live). Against EzSpec's **Current Status of Duetta** (ACQUIRE, Data & Info > Status; greyed out in View on Method
Setup): Lamp On, Excitation wavelength 350 nm, Ex. Filter Wheel1 Open, **Ex. Filter Wheel2 Open (ICL's
`ex_polarizer`)**, Ex. Shutter and Em. Shutter Closed, Excitation band pass 5 nm, Ref. Detector 0 µA, Abs. Detector
0 µA, Sample Tray "Standard Sin..." (Method Setup: "Standard Single Cuvette Holder"), Em.Filter Wheel1 Open,
**Em.Filter Wheel2 Open (ICL's `em_polarizer_1`)**, Emission band pass 1 nm: every value as duettat's. 2026.12.16.3
names them as EzSpec does, band passes in nm, the detectors in µA.

**C2 passed** (2026.12.16.3, 11:57): `duettat run examples\studies.json` at the PC, then `duettat study-status
20261216_115743_565_ef64 --wait 20`: finished in 1.6 s, both studies complete. "now" (the reading, 0.06 s): reachable,
ready, "Idle", every value under EzSpec's names and as C1's (Lamp On, 350 nm, filter wheels Open, shutters Closed, band
passes 5 and 1 nm, Standard Single Cuvette Holder, lid and lamp door Closed; live: detectors 0 µA, CCD 5.09 °C); the
ICL parts left out of the result, as they should be. "settle" (wait): 1.0 s. Nothing restored, no go-ahead asked.

C3, the entry (12:00): the SSH check from the Mac (`ssh -T -x -o BatchMode=yes ... python.exe -m
duetta_translator.cli instrument`) printed C1's values, no password asked; the Claude app with the entry lists
duettat's tools (instrument, run_studies, study_status, study_format, validate_studies, jobs, confirm, cancel), and
`instrument` from the app answered as C1 (12:01). `duettat connect` without `--on-path` gave the full-python
command; `duettat-mcp` (as ftirt's entry) works the same, duettat being on the PC's PATH over SSH.

**C3 failed twice in its wording** (2026.12.16.3, 12:12, a new chat in the Claude app): it called `instrument` and
every value was right (idle and ready, lamp on, door closed, 350 nm, band passes 5 and 1 nm, shutters closed,
detectors 0 µA, CCD 5.07 °C, Standard Single Cuvette Holder, lid closed; the 11:57 request from `jobs`), but (1)
"both filter wheels open, polarizer open" on each side: it read ICL's `parts` (`ex_polarizer`, `em_polarizer_1`,
EzSpec's filter wheels 2) beside the reading, so counted the wheels 2 twice under ICL's name; (2) "so the reference
and absorbance detectors read 0 µA, as you'd expect": a cause of its own, linking two values. 2026.12.16.4: the
reading (`instrument`, the `reading` kind) carries EzSpec's names only, ICL's parts going to the diagnostics
(`icl_parts`); the MCP instructions say to keep the reading's names, never rename a part, and report each value by
itself, without explaining one by another or saying what is expected. C3 again with 2026.12.16.4.

C3 with 2026.12.16.4 (12:20, a new chat): the names right (both filter wheels on each side, no polarizer; band
passes, Sample tray, detectors in µA, CCD in °C), the values as C1's, the 11:57 request named. The cause again: "the
reference and absorbance detectors both read 0 µA, which is what you'd expect with the shutters closed", despite
the server's instructions. 2026.12.16.5 says it where the chat reads it when it answers: in `instrument`'s own
description. C3 again with 2026.12.16.5.

**C3 passed** (2026.12.16.5, 16:02, a new chat; Nicola's call): EzSpec's names and units throughout (two filter
wheels on each side, band passes in nm, Sample tray, detectors in µA, CCD 5.04 °C), every value as C1's, the 11:57
request named. One clause remains, the chat's own: the detectors' 0.0 µA "which you'd expect with the shutters
closed", despite the server's instructions and `instrument`'s description. Accepted: general physics, said as an
expectation, true, and it misreports nothing duettat returned; what C3 guards against (a cause of an error, an EzSpec
step, presented as duettat's) did not happen. The stronger lever (a reporting note inside each result) is labt's:
`planning.md`.

**C4 passed** (2026.12.16.6, 16:06; EzSpec's acquisition window closed, its start page open): `duettat instrument`
at the PC: not reachable, not ready, the why "ICL does not answer on 127.0.0.1:25000: EzSpec's acquisition window
is not open. At the PC: open EzSpec and click EZ ...", busy_with null. The chat: can't be reached, ICL refuses
connections, so EzSpec's acquisition window isn't open; "go to the PC, open EzSpec and click EZ" (duettat's own
words), nothing held or queued, the 11:57 request named; no way around suggested. The why said its point twice
(NOT_OPEN, then ICL's error with its own "EzSpec starts it..."): 2026.12.16.6 gives the system's error once after it
("... (ConnectionRefusedError: [WinError 10061] ...)").

**C5 passed** (2026.12.16.6, 16:07-16:08): EzSpec reopened, EZ clicked; `duettat instrument` six times during its
initialization: reachable, not ready, "Initializing", the why "ICL's state is 'Initializing': EzSpec is initializing
the Duetta; wait for 'Idle'"; the seventh: Idle and ready, every value as C1's (the CCD 5.08 °C). No error from ICL
while initializing (inst_status is not asked then: it refuses with -127).

**C3 with labt's reporting note** (2026.12.16.8, labt 2026.12.16.1; 16:18, a new chat): every value under EzSpec's
names and units (a table: Acq status, Lamp, Lamp door, Lid, Sample tray, Excitation wavelength 350.0 nm, band passes
5.0 and 1.0 nm, Ex and Em filter wheels 1 / 2 Open, shutters Closed, Ref and Abs detector 0.0 µA, CCD 5.09 °C), the
11:57 request named; **no link between values, no "as expected", no cause, no EzSpec step**. The first of four
C3 runs without the clause: the note in the answer did what the instructions (.4) and the tool's description (.5)
did not.

**C6 passed** (2026.12.16.8, 16:19; run from the chat, `run_studies {"diag": {"kind": "diagnostics"}}`, request
20261216_161905_771_30b8): finished in 0.7 s. The reading, ICL's parts (`icl_parts`), the configuration (excitation
monochromator -500 to 1600, resolution 0.1; emission 222.602 to 1120.83; position lists Ex wheel 1
Closed,410LP,525LP,Closed,Open, Ex wheel 2 Open,Open,ND 0.5,ND 1,Open, Em wheel 1 Open,15mm Aperture,Open,Open,Open,
Em wheel 2 Open,Open,Open,Closed,Open, band passes 1,2,3,5,10,20; shutters 2000 ms; lamp 237.9 h of 10000, 104
starts (235.9 and 103 on 2026-12-15); LMB firmware 2.78 (Jan 11 2022), FPGA A.015, board D, s/n g2127485; CCD s/n
808, Elite Ver 3.005.4, coefficients 1120.83,-0.328743,-5.87034e-05,2.41194e-09,0), ICL "1.0.0.0 - Built Apr 21
2023-13:54:32", crossovers [700, 440] nm, the error log empty, no dialogs. The answer carried the reporting note.

`duettat connect` (2026.12.16.8, labt 2026.12.16.1; 16:20, at the PC, no flags): the entry ends in `"duettat-mcp"`,
as the installer's connect.txt, and its check from the other computer is `ssh ... 'duettat instrument'` (labt's
`winsetup.installed_on_path`).

**C7 passed** (2026.12.16.8, labt 2026.12.16.1; 16:21, Start > duettat > duettat session, EzSpec open): "the
Duetta: reachable", ICL Idle, Lamp On, Sample lid Closed, Sample Tray Standard Single Cuvette Holder (type 1),
Excitation wavelength 350 nm, CCD 5.09 °C; the lid opened: "Sample lid: Open" within 15 s (16:21:18 to 16:21:33);
no request running, STOP and the go-ahead greyed. Its first row, labt's "Bridge: idle; 0 answered since 16:21", is
the session's host: duettat's own requests reach ICL directly (R4), so it stays at 0.

**Phase 2 passed** (C1-C7, 2026-12-16).

`duettat admin init` (2026.12.16.8, 16:23, at the PC): the facility made at C:\ProgramData\duettat, its policy made,
3 files copied, permissions set, the session certificate's fingerprint 58:53:27:58:...:E6:99. Next for the facility
(phase 5): `duettat admin` (elevated) for the accounts and their limits.

The session from SSH (2026.12.16.8, 16:26, from the Mac): `ssh -x <user>@<pc> duettat bridge start` "started duettat
session in this account's desktop session (Running for WIN\ferralis)"; `duettat bridge ping`: ok, round trip
0.112 s, the bridge 2026.12.16.8 in mode "instrument". NEW_TRANSLATOR.md step 7 done.

**R6 passed** (2026.12.16.11, 16:56; EzSpec closed, `icl.exe` started alone from C:\Program Files\HORIBA
Scientific\EzSpec with that folder as its working directory): ICL answered on 127.0.0.1:25000 with its usual hello;
`inst_isConnected` 1 (it sees the Duetta), `inst_getHdwInitState` 0 (not initialized), `inst_getInstState` "Unknown",
`get node_version` "1.0.0.0 - Built Apr 21 2023-13:54:32". **ICL runs without EzSpec**: option 2 is possible.

**R7: the Duetta initialized without EzSpec** (2026.12.16.13, 17:05; ICL started alone, EzSpec closed, Nicola at
the Duetta): `duettat icl-init --yes`: state before "Unknown", init state 0; `inst_initialize` answered 0; ICL
"Initializing" at 0.0 s, "Idle" at 21.3 s (EzSpec's EZ, 10:36:32-10:36:53: 21 s); the init state after: **2**
(not 1: ICL's value after a successful initialization; inst_status says lastHdwInitResult "Success").
ICL's own window (its console, when started alone) during R7, 17:04:04-17:04:25: `_instUninitialize` first, then the
board opened (firmware 2.78, FPGA A.015, board D), the CCD found ("Compact CCD FL", SN 808: gains High Light, Best
Dynamic, High Sens., Ultimate Sens.; speeds 100 kHz D 1, 100 kHz D Ultra 1, 500 kHz Wrap 1; readout 42491), the
QNW temperature controller looked for on COM1 and COM3 and not found ("[E];-406;Error QNW No Controller Found",
then "no matching tray": the Standard Single Cuvette Holder needs none), the tray found (STANDARD, 1), the
shutters set to Auto, one `lmb::acqStart` ending with "Reference Channel Value: 0.867181", then Idle, then
"Disconnecting from host ::ffff:127.0.0.1" (duettat's connection closing).
Then `duettat instrument` (17:05), through the ICL duettat started and initialized: reachable, ready, Idle, every
value as C1's (Lamp On, 350 nm, the wheels Open, band passes 5 and 1 nm, shutters Closed, Standard Single Cuvette
Holder, lid and lamp door Closed, detectors 0 µA, CCD 5.07 °C). **R7 passed.**

**R8 passed: duettat's first acquisition** (2026.12.16.15, 17:30-17:31; ICL alone, initialized by `icl-init` in
21.4 s; a cuvette of water, the lid closed): `duettat icl-acquire --yes`, 300-800 nm, 2 nm, 0.05 s, 5 nm. The sets
loaded (28, 8, 8 parameters; `inst_checkAcq` 4779 ms, 251 points); ICL Prepping 0.1 s, Prepped 2.1 s (continue),
LMB_Running 2.7 s, Stopped 33.7 s (continue), Idle 34.2 s: the scan 31 s, as EzSpec's sample phase (10:47:54-
10:48:25). The binary channel: 61,413 bytes, 897 packets, all read (none left over), every one of element type 1.
What they are (`acquire.points`): kind 3, 389 of ICL's log lines; kind 2, its 5 state changes; kind 1, the data:
1 template, 251 points' settings as text (`0,<point>,2,<nm>,...`) and 251 readings of 18 bytes (point, reference
detector, absorbance detector, aux -0.05, ms from the start: 0 to 27,534). Against EzSpec's own run of the same
sample (`Signals.ezspec_data`, Ph.=Sample, 10:47): the reference detector 0.9995 of EzSpec's (median; 0.993 to
1.007), the absorbance detector 0.993 (0.980 to 1.040). **duettat reads the Duetta's data as EzSpec does.**

**R9 (2026.12.16.17, 17:50-17:51)**: the first Ctrl+C worked: duettat sent `inst_acqStop` at 17:50:58.4 and ICL went
LMB_Running, LMB_Stopping, Idle at 17:51:00.6 (its log, `icl_log_2026-12-16T17-50-11.log`). A second Ctrl+C, during
duettat's 1-s wait for the last packets, killed duettat before it wrote its result, its connection to ICL's binary
channel left to die with it; ICL's log ends at that Idle without an error, and ICL closed soon after (`Get-Process icl`:
none). ICL started again cleanly (17:53, connected, "Unknown"). duettat 2026.12.16.18: once stopping, Ctrl+C is
ignored until ICL is no longer preparing or running and the binary channel is closed. Then ICL stopped answering
(17:56: "did not finish its answer within 10.0 s"): text had been selected in ICL's console window (QuickEdit pauses
a console program at its next line of output); cleared, ICL answered again.

**R10 passed (2026.12.16.17, 17:57-17:59)**: `icl-init` (21.4 s), then a whole run as R8's (Prepped 2.1 s, LMB_Running
2.7 s, Stopped 33.7 s, Idle 34.3 s; 850 packets, 251 points), duettat closing the binary channel after Idle; then the
lid opened for 10 s and closed; then ICL answered (`icl-init`: "Idle", init state 2, nothing sent). **ICL outlives a
binary client that closes after Idle**; what ended it in R9 is a client vanishing while ICL was stopping.
R10's readings against R8's (the same cuvette of water, 26 min later): the reference detector 1.0002 of R8's (median;
0.9968 to 1.0038), the absorbance detector 1.0001 (0.9965 to 1.0058): **repeatable to well under 1 %.**

**R11 (2026.12.16.17, 18:01): ICL scans with the lid open.** The run as R8's (Stopped 33.7 s, Idle 34.3 s, 251
points), no refusal, no warning. Against R8's: the reference detector 1.015 (median; 1.006 to 1.049), the absorbance
detector 1.006 (1.000 to 1.032), i.e. +0.003 µA on the absorbance detector, more on the reference: room light. So
duettat guards the lid itself: no measurement with the lid open (`inst_status`'s `sample_lid`), and `inst_acqStop`
if it opens during a scan.

**R12 (2026.12.16.17, 18:03-18:04): EzSpec ends a running ICL and starts its own.** With duettat's ICL running and
initialized, EzSpec's EZ closed that ICL's window and went on to initialize the Duetta through its own ICL;
`duettat probe` then read it as usual (Idle, ready, every value as C1's; the lamp 239.6 h). So EzSpec opened during a
duettat measurement would end it: the session window watches for EzSpec, never starts ICL while EzSpec runs, and a
request whose ICL vanishes ends with that said (ICL's connection lost; EzSpec open), not a retry.

## Phase 3: measuring from the chat (2026.12.16.20; option 2: EzSpec closed, ICL kept by the session window)

First, at the PC: EzSpec closed; the session window open (Start > duettat > duettat session). Within a few seconds
its rows should say "ICL for measuring: started by duettat; data channel held". A cuvette of water and a sample.

| # | Do | Expect | Person at the Duetta |
|---|---|---|---|
| M1 | The session window open, EzSpec closed: watch its rows for 15 s; then `duettat instrument` | ICL started by duettat (no window of its own), data channel held; `instrument`: reachable, not ready, "Unknown": not initialized | no |
| M2 | The chat: a `blank` study (300-800 nm, label water), its own request; the go-ahead answered Yes in the session window, the water in, the lid closed | ICL initialized first (about 21 s), the blank's scan (about 31 s) and its dark; the result: the blank's id, 251 points, the readings' file; `left_changed` lists what the initialization and the scan left (ICL's state, the monochromator, the wheels): read it, it may say more than needed | yes |
| M3 | The chat: an `absorbance` study, label the sample; Yes, the sample in | the spectrum against M2's blank; against EzSpec's own run of the same two cuvettes (EzSpec's absorbance within a few mA) | yes |
| M4 | An `absorbance` request; STOP in the session window during its scan | `inst_acqStop`, ICL stopped, the request "stopped"; ICL still running and its channel held (the window's rows) | yes |
| M5 | An `absorbance` request with the lid open when Yes is pressed; then another, opening the lid during the scan | refused before anything moves ("lid is open"); stopped when the lid opens | yes |
| M6 | EzSpec opened while the session window keeps ICL | EzSpec ends duettat's ICL (R12); the rows say "EzSpec's"; a measuring request is refused ("EzSpec is open"), a reading still works; EzSpec closed again: duettat's ICL back within seconds | no |

**M1 passed** (2026.12.16.21, 2026-12-17 11:24-11:29): EzSpec closed, the session window opened: its rows "ICL for
measuring: started by duettat; data channel held"; no ICL window; `duettat instrument`: reachable, not ready,
"Unknown", the reason "not initialized ... duettat's first measurement, under its go-ahead".

**M2 failed** (11:30-11:33, request 20261217_113047_967_a041): the chat (a new one) set up the blank (300-800 nm, 2 nm,
0.05 s, 5 nm, "water"), showed the go-ahead's question word for word, said it cannot answer it, and waited; Yes in the
session window at 11:31. ICL initialized and ran the whole scan (its lmb: point 251; the monochromator at 300 nm),
but duettat read "0 points ... 251 expected". The session window's records (`DUETTAT_HOME/icl`): ICL **dropped its
binary connection during the initialization** (the record of 11:28:31 ends at 11:31:51, after the initialization's
`lmb::acqStart` and its reference reading); the session window took it again at its next look, 11:31:59, into a new
record, after the scan had begun: 238 of the 251 points there; duettat had read the old record. And `left_changed`
listed 80 values: everything unreadable while ICL was not initialized, now readable. 2026.12.17.1: after an
initialization the phase waits for the session window's next look and a data channel taken since the initialization
began; a channel taken again during a scan is said (the data not whole); a value that was unreadable before is not
"left changed"; the go-ahead's question without the study's name ("Put the blank (water) in ...").

**M2 passed** (2026.12.17.1, 11:51-11:53, request 20261217_115133_687_f56d; ICL already initialized): the blank (an
empty cuvette, by mistake: the mechanism's test), 251 points, the scan 34 s, the study 42 s; its dark 0.00808 µA
(reference), 0.00676 µA (absorbance; EzSpec's on 2026-12-16: 0.00814, 0.00691); `left_changed`: the monochromator
at 180 nm (the dark's) and ICL's raw duplicates. Then the water blank (11:57, 20261217_115736): 251 points, 42 s.
The go-ahead answered in the session window ("Put the blank (water) in ..."); the chat said it cannot answer it.

**M3 passed** (12:00, 20261217_120036_938_95bb): pink_solution (a suspension) against the water blank: 251 points,
A 0.49 (300 nm) to 0.60 (542 nm, a broad peak) and 0.59 (800 nm). Against EzSpec's run of the same two cuvettes
(12:09, `Sample A_AbsTSpec_2026-12-17T12-09-03`): the same shape, duettat's A 0.080 higher at every point (0.076 to
0.086). The raw readings: the water's detectors 1.0006 and 0.9986 of EzSpec's, the sample's reference 1.0002, its
absorbance detector 0.832 (= 0.080 in A): the sample transmitted less at 12:01 than at 12:09. Two more runs: the
water left in the holder against its own blank (12:14, 20261217_121416_973_8993: a fresh ICL, initialized in
21.3 s within the request, then 251 points: M2's fix at work): A -0.003 to +0.0003 from 318 to 800 nm, -0.008 at 300;
and pink_solution again (12:16, 20261217_121619_588_7189): 0.384, 0.504, 0.464 at 300, 542, 800 nm. Over time
0.601 (duettat 12:01), 0.515 (EzSpec 12:09), 0.504 (duettat 12:17) at 542 nm: the suspension settling (Nicola:
"very likely ... a suspension"). The computation is EzSpec's (to 1e-16) on readings that agree with EzSpec's
(water 0.1 %); a stable solution would make a cleaner side-by-side check another day.

**M4 passed** (12:02, 20261217_120231_008_ff33): STOP in the session window 14 s into the scan: ICL stopped (Idle) at
point 57, 686 nm; the request "stopped", from the session window; `left_changed`: the monochromator at 686 nm and
Ex. Filter Wheel 1 at 410LP (where the stop left them); ICL and its channel kept.

**M5 passed** (12:04-12:06): Yes with the lid open (20261217_120403_274_4b0d): refused in 0.09 s, nothing sent to ICL
("the sample lid is open"; the chat had seen the lid open and said to close it first). The lid opened 12.5 s into a
scan (20261217_120607_208_3089): stopped at 684 nm, "the sample lid was opened"; the chat asked whether someone had
opened it.

**M6 passed** (12:08-12:14): EzSpec opened and EZ clicked: the session window "ICL for measuring: EzSpec's; data
channel not held (EzSpec is open (developermode.exe): its own ICL)", readings through EzSpec's ICL (Idle, 350 nm);
EzSpec closed: duettat's ICL started again and its channel held; the next request initialized it (21.3 s) and
measured. **Phase 3 passed** (2026-12-17).

**The view and the range** (2026.12.17.5, 14:11-14:16): `duettat view` drew a 250-1000 nm, 5 nm blank (water) and
pink_sample live as they were scanned, each finished spectrum after (it cleared at each phase's start: the dark's
one point; 2026.12.17.6 keeps the scan drawn). The blank: the xenon lamp's continuum (most near 470 nm) and its lines
from 820 to 1000 nm; its absorbance detector at its dark (0.0069-0.0085 µA, the dark 0.0069) from 250 to 285 nm,
0.4 % of its most at 290 nm, 1.6 % at 295, 7 % at 300 (the reference detector had light down to 250 nm: the cuvette
cuts the UV). The sample's A there: -0.08 at 250 nm, 0.34 to 0.64 from 255 to 290 nm: no absorbance, the ratio of two
dark readings. Rule since 2026.12.17.6: no A where the blank less its dark is under 1 % of its most. The range
allowed stays 250-1000 nm (`studies.NM`): the cuvette decides the useful part.

**The plot page in the chat** (2026.12.17.5, 14:18-14:27): the first try drew its own static PNG (Claude Science):
the Claude app still had duettat's tools from before 2026.12.17.4, without `get_file` (the app loads a server's tools
when it starts; the PC's update does not restart it). After quitting and reopening the app, a new chat fetched the
pink sample's page with `get_file` and showed it as an interactive page; the file it showed is duettat's as written
(its checksum 0a0e1734 matches; 151 points; made by duettat 2026.12.17.5, labt 2026.12.17.4's plotpage). **After each
update at the PC, quit and reopen the Claude app** (connect.txt says so too).

**2026.12.17.9 at the Duetta** (14:55-15:04): a blank 250-1000 nm, 5 nm (20261217_145522_272_c027): its result
`too_little_light_nm` [[250, 290]], the chat said so plainly and offered the plot page. The view: first an old window
(labt 2026.12.17.4's, opened before the update: one per account, reopening brought it forward; closed and reopened,
labt 2026.12.17.5's); then a blank drawn live ("110 of 151 points (measuring)"), the box zoom (415-531 nm), marks
with their differences, peaks above a threshold and the readout: all as asked. pink_sample against the blank
20261217_150108 (20261217_150302_731_01aa): 151 points, `no_absorbance_nm` [[250, 290]] with the reason ("the blank
lets too little light through (under 1% of its most)"), A from 295 nm (0.539) to 1000 nm (0.600), maxima near 310 nm
(0.577) and 540-545 nm (0.588); the view's curve from 295 nm; no `left_changed`. labt asked: the update ends the view
window, and an old view window says so.

## Phase 4: fluorescence (2026-12-17 on)

| # | Do | Expect | Person at the Duetta |
|---|---|---|---|
| F1 | EzSpec closed, the session window closed (End session); ICL started alone (R6) and `duettat icl-init --yes`; the pink sample in, the lid closed. Then `duettat icl-acquire --yes --from-log "<the EEM run's EzSpec.log>" --method 0`, then the same with `--method 1` (the dark); copy both folders | ICL as in EzSpec's EEM (Prepped, LMB_Running, Stopped, Idle); the binary channel's `records`: a kind of data packet not seen in absorbance (the CCD's spectra), 36 of them for the scan, one for the dark | yes (or remote, lid closed) |
| F2 | The session window open again (EzSpec closed), the pink sample in. From the chat: an `emission` study at 520 nm, emission 540-750 nm (EzSpec's EM run of 15:14); answer the go-ahead | `duettat view` draws the CCD's raw counts live, then the corrected spectrum; the result: `spectrum` (counts/µA) whole, its `peak`, no `saturated_nm`, `corrections` the file in `C:\ProgramData\HORIBA Scientific\EzSpec\instrument`; the plot page shown in the chat; the CSV in `duettat_runs\spectra`. Within a few % of EzSpec's run (the suspension drifts) | yes |
| F3 | From the chat: an `eem`, excitation 250-600 nm by 10, emission 400-750 nm (EzSpec's EEM of 15:20) | 36 excitations in about 15 s and the dark; the view: a map of raw counts filling up an excitation a row, then the corrected map; the result: `peak` (ex, em) away from the scatter, `saturated_nm` per excitation where the scatter saturates the CCD, the matrix CSV (743 rows) and the counts CSV; the plot page: a heat map (Log, Contours, range), saturated pixels grey. Compare with EzSpec's `Sample A_EEM.ezspec_data` | yes |
| F4 | STOP in the session window during F3's scan | the request ends "stopped", ICL back to Idle (as M5) | yes |
| F5 | An `emission` with `em_band_pass_nm` 10 (or any band pass EzSpec's corrections lack) | either measured with its corrections, or refused before anything moves naming the missing curve | remote |

F1 (2026-12-17 16:24, done): the CCD's data decoded (planning.md "The CCD's data"): element type 4 (float32), sub-kind 1 the CCD's wavelengths once a phase (EzSpec's emission axis exactly), sub-kind 2 one spectrum a point (2048 counts, 65535 saturated); the replay's spectra equal EzSpec's run's to 1-4 % (the suspension), each excitation in its order.

F2 (2026-12-18 10:59, 2026.12.17.15, from a chat): passed. 460 pixels 539.66-750 nm in 7.2 s, `corrections` EzSpec's file at the PC, no saturation, peak 597.7 nm, 4089 counts/µA (EzSpec's EM of 2026-12-17 15:14: 596.7 nm, 4370); against EzSpec's run pixel by pixel ours/EzSpec 0.93 (0.89-1.03), the same shape.
F3 (11:00): passed. 36 excitations in 15.6 s, 743 emission points, the heat map in the chat; saturated: the scatter at each excitation from 400 nm up (119 pixels in all); peak ex 540 nm, em 597.2 nm, 5048 counts/µA (EzSpec's EEM of 15:20: 540, 598.6, 5256); ours/EzSpec per excitation 0.91-0.98 (median), uniform across the map: the suspension a day older (the formula is EzSpec's to 2e-16 on its own data).
F4 (11:05, request 20261218_110538_416_b968): passed. The go-ahead answered yes at the PC after 5.8 s, STOP in the session window 12 s into the scan: the request "stopped" after 18.6 s, ICL Idle. Its `left_changed` named the excitation filter wheel "Moving": ICL kept saying so, Idle, until the next request (F5) moved the wheel to Open; duettat's stop now waits at most 5 s more for a part "Moving" (2026.12.18.3), and `left_changed` says what ICL says. The chat that sent it said the request was still awaiting its go-ahead "after about 2½ minutes" of checking, while duettat's record has the yes at 5.8 s: the chat learnt of the stop only at its next call; the instructions now ask it to keep calling study_status once the question is shown (labt).
F5 (11:08, request 20261218_110744_457_a642): passed. An emission at 520 nm with the emission band pass 10 nm: measured with `MCorrect_10nm_O`, 460 points, peak 596.3 nm, 10276 counts/µA (the two 5 nm runs: 597.2 nm, 4117; 597.7 nm, 4089). `left_changed` said the emission band pass 10 nm (was 5): each request sets its own.

