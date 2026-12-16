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

**R1 passed** (2026.12.15.6, 2026-12-16 10:38). While initializing (10:37): `inst_isConnected` 1,
`inst_getHdwInitState` 1, `inst_getInstState` "Initializing", `inst_status` refused (-127, "Error Inst Event/Command
Not Handled"), `inst_configuration` silent beyond 3 s. Initialized: `inst_getHdwInitState` 2, state "Idle",
`inst_status` the live state as XML (below), `inst_configuration` the same XML as a run's `acq.HardwareConfig`
(lamp 235.9 h, 103 starts), `lmb_lampStatus` 1, `spg_nFound` 1, `spg_version` "Elite Ver 3.005.4", `spg_pi` 14,
`spg_gain` 1, `spg_canAvg` 1, `spg_fitParams` the CCD's coefficients, `inst_forceLmbV` 255; both USB devices present.
