# duettat: planning

What is decided, what is next, and what was found at the instrument (with the date and the request id), newest last.

## 0. Setting up (NEW_TRANSLATOR.md steps 1-6)

**2026-12-15, steps 1-4 done by Claude** (the repository held only `.gitignore`), in the Linux VM of Nicola's Mac,
Python 3.14.10, Copier run non-interactively with the answers below (`--defaults --overwrite`): the template's
`.gitignore` replaced the earlier one, whose entries it already covers.

| Name | Value | Why |
|---|---|---|
| labt tag | 2026.12.15.5 | the newest on 2026-12-15 |
| `tool` | `duettat` | Nicola's name for it |
| `title`, `instrument_name`, `software` | "the Duetta", `Duetta`, `EzSpec` | `instrument_name`: the label's name if the facility uses another (a `copier update -d instrument_name=...`) |
| `package` | `duetta_translator` | the repository's name (as dsxt's `dsx_translator`) |
| `prefix` | `DUETTAT` | |
| `port` | **8953** | taken: 8643 ls6t, 8773 phnt, 8873 dsxt, 8913 ftirt, 8923 instront, 8933 innot, 8943 psat (psat's `.copier-answers.yml`: not yet in labt's `NEW_TRANSLATOR.md` table) |
| `version` | 2026.12.15.1 | |

Step 4, on the simulator: `pytest` 50 passed, 1 skipped (NSIS) as generated; the examples from the command line
(request `20261215_214340_049_e711`: the go-ahead asked and answered, finished, `position_mm` put back to 0.0);
`duettat-mcp` over stdio from an MCP client (8 tools, the examples valid). The Claude app's own entry with the
simulator: at step 6.3, with the setup.

**For labt** (its next version): the port table in `NEW_TRANSLATOR.md` step 2 lacks 8943 (psat) and 8953 (duettat).
`<tool> connect` (labt's `winsetup.connect`) prints the full-python entry unless `--on-path` is given, even when it runs from the installed setup whose `bin` is on the machine's PATH; the installer's `connect.txt` and the other translators' entries use `<tool>-mcp` (2026-12-16, C3: Nicola's ftirt entry vs duettat's). It could default to `<tool>-mcp` when it runs from an installed setup on PATH.
A chat adds its own links between values (C3, three times: the detectors' 0 µA "expected" with the shutters closed) though the server's instructions and the tool's description both say not to; the only place left is the result itself: a short reporting note in each `instrument` and `study_status` answer, the same for every translator. Not needed for duettat (the clause was true and hedged); asked of labt (2026-12-16).

**Step 6, next** (Nicola): the first tag (2026.12.15.1) builds the setup; at the PC as Administrator: the setup, Start >
duettat > duettat session, `duettat connect` for the Claude app's entry, the examples from the chat with
`DUETTAT_MODE=sim`, `operator.chat_answers` on for development, `duettat admin init`, the profile reviewed, a session
paired. Then, without `DUETTAT_MODE=sim`: `duettat probe`, its output pasted here (section 1, "The first probe").

## 1. The control surface

### What is known (2026-12-15: online, then the Duetta's software from Nicola)

**The instrument** (HORIBA's page; the manual, "Duetta with EZ Spec Operation Manual", 5700004252 Rev 1.4.3, MIT
Breakerspace's copy: https://breakerspace.mit.edu/assets/img/tutorials/uv-vis/Duetta-with-EZ-Spec-Operation-Manual-5700004252-Rev-1.4.3.pdf).
A fluorescence and absorbance spectrometer (not only UV-Vis): 75 W xenon lamp and a single-grating excitation
monochromator (250-1000 nm); emission on a cooled CCD spectrograph (250-1100 nm, integration 0.05-600 s); absorbance
on a silicon photodiode (250-1000 nm, 0-2 A, integration 1 ms-600 s); band passes 1, 2, 3, 5, 10, 20 nm (AutoSlit);
filter wheels moved by the software; SampleSnap holders that identify themselves (1- and 4-position Peltier, -15 to
+105/+110 °C, and others); a lamp-panel interlock, a 5-minute lamp lockout, an hour's warm-up, each ignition counted
as an hour of lamp life. The PC: Windows 10/11 64-bit, EzSpec 1.4 (patch 1.4.3.3 on HORIBA's site), one USB cable.

**EzSpec** (the manual): no API, scripting, command line or macros are described. What it automates by itself: Batch
Repetitions (the whole method repeated, 1-10,000 s apart), an external TTL trigger (BNC at the back), the Apps
(concentration curve, A260/A280, Pass/Fail, Protein A280, DiscoverEEM). Its files: `.ezspec_method`, `.ezspec_data`,
`.ezspec_raw`, and **`icl_log.txt` at every run, "a log of every hardware step"**; exports `.txt` (tab-separated),
`.spc`, `.jpg`, `.dat` (EEMs). The instrument's corrections live on its own USB drive (`corrections.ezspec_data`),
backed up in `C:\ProgramData\HORIBA Scientific\EzSpec\instrument\` with `id.txt`. Device Manager names two devices:
"HORIBA Scientific Duetta" and "HORIBA Scientific Compact CCD FL". With no instrument EzSpec runs in emulation
("SampleSnap-4Pelt", lamp "Emulating"): a way to try a control surface away from the instrument.

**HORIBA's EzSpec-SDK** (released 2026-02-19; https://github.com/HORIBAEzSpecSDK; Python package `horiba-sdk` 1.0.4,
MIT, installs on Python 3.14): it drives **ICL** ("instrument control layer", `C:\Program Files\HORIBA
Scientific\SDK\icl.exe`, licensed and sold separately) over a WebSocket at `ws://127.0.0.1:25010`, JSON
`{id, command, parameters}` answered `{id, command, results, errors}`. Its commands: `icl_info`, `icl_shutdown`,
`icl_binMode`, `mono_*` (gratings, slits, filter wheels, shutters, mirrors), `ccd_*` (exposure, gain, ROI,
acquisition, chip temperature), `saq3_*` (SpectrAcq3). Its supported devices: MicroHR and iHR monochromators;
Syncerity, Synapse, SynapsePlus, SynapseEM, Symphony II CCDs; SpectrAcq3. **The Duetta is not among them.**

**The link between them:** EzSpec's `icl_log.txt` says EzSpec runs on an ICL too. It does, its own (next):
the same name and the same `ccd_*`/`mono_*` families, a different transport.

### EzSpec's own ICL (2026-12-15, from EzSpec 1.4.3's installer)

Nicola's copy of the Duetta's software (`~/Desktop/instruments/duetta` on his Mac: EzSpec's InstallShield setup, the manuals,
the factory test report, examples) was unpacked (`unshield`) and its programs read statically (strings, imports, and
the disassembly around the network calls). Nothing of HORIBA's is in this repository (it is public): only what was
learned, here.

- **EzSpec has its own ICL.** `EzSpec_Support\icl.exe` ("Instrument Control Server!", "Instrument Control Library",
  built 2023-04-21, version 1.0.0.0) is a Qt 5 program that drives the Duetta's USB board (`OEMUSBDirect.dll`): the
  "LMB" (motors, lamp, shutter, acquisition; firmware 2.78, FPGA A.015 in the factory log), the CCD spectrograph, the
  SampleSnap accessory ("QNW": Peltier, stirrer, turret). EzSpec's GUI talks to it through `ibl.dll` (`CRClient`).
- **The transport: TCP, text lines, port 25000** (`QTcpServer::listen(QHostAddress::Any, 25000)` in icl.exe;
  `ibl.dll` connects to 25000). A second channel at **25001** carries binary data packets (a header, then a
  payload: `binaryChannel`, `binMsgSender`). Not the EzSpec-SDK's WebSocket on 25010: an older, separate protocol.
  ICL greets each client (a "hello message"), takes several clients up to a limit ("Maximum number of remote control
  parsers has been reached!"), answers errors in words ("Error: Unknown command", "Error: Parameter count", "Error:
  Bad Parameter value") and has a parameter interface (`get help | <param_name>`, `put <param_name> <nnn>`). Its
  settings: `icl_settings.ini`; its log: `icl_log.txt` (in each data folder: what ICL did, step by step).
- **It listens on every network interface** (`QHostAddress::Any`), with no sign of authentication: anyone who reaches
  the PC's port 25000 could command the lamp, the Peltier or an acquisition. The probe reports the listen addresses
  (`listen_addresses`). **Decided (Nicola, 2026-12-15): the firewall is left as it
  is for now**; duettat's setup adds no rule for 25000-25001 (to revisit before users arrive).
- **EzSpec starts icl.exe itself** (`CRClient::startIclProcess`), and shuts down an ICL already running first.
- **Its commands** (icl.exe's tables; `ibl.dll`'s formats in brackets, which is how EzSpec sends them):
  - `inst_*`, the instrument as a whole: `inst_isConnected`, `inst_initialize`, `inst_uninitialize`,
    `inst_configuration`, `inst_status`, `inst_getInstState`, `inst_getHdwInitState`, `inst_busyFlags`,
    `inst_getErrorLog`, `inst_clrErrorLog`, `inst_clrAcqSets`, `inst_appendAcqSet` (`inst_appendAcqSet %1,%2,...`),
    `inst_checkAcq %1`, `inst_acqReset`, `inst_acqStart`, `inst_acqStop`, `inst_acqPause`, `inst_acqContinue`,
    `inst_acqSoftTrigger %1`, `inst_shutterSetMode 0 %1`, `inst_shutterGetMode 0`, `inst_shutterOpen %1 %2`,
    `inst_shutterClose %1 %2`, `inst_shutterStatus %1`, `inst_lampOn`, `inst_lampOff`, `inst_lampTestPassed`,
    `inst_tempOn %1`, `inst_tempOff`, `inst_stirrerOn %1`, `inst_stirrerOff`, `inst_dev_set %1 %2`,
    `inst_dev_get %1`, `inst_dev_status %1`, `inst_firmwareUpdate` (never).
  - `lmb_*`, the board: the monochromator, slits, filter wheels (`lmb_monoMoveTo`, `lmb_slitMoveTo`, `lmb_fwMoveTo`,
    their `Status`/`Position`/`Busy`), the lamp (`lmb_lampStatus`, `lmb_lampDoorStatus`, `lmb_lampGetTotalOn`,
    `lmb_lampGetStarts`, `lmb_lampGetMaxHours`), the lid, the acquisition sets and their data (`lmb_acqFirstData`,
    `lmb_acqNextData`...), `lmb_instGetTemperature`, versions and serial numbers.
  - `qnw_*`, the SampleSnap accessory: temperature (`qnw_setSetPoint`, `qnw_getCurrentTemp`, `qnw_setRamp`,
    `qnw_tempCntrlState`, limits), stirrer, turret.
  - `ccd_*`, `mono_*`, `scd_*`: the same families as the EzSpec-SDK's (CCD, monochromator, spectrograph).
- **An acquisition** (the factory and example logs): `inst_acqReset`, then one `inst_appendAcqSet` per set (motor
  positions by UID: `UID_MOTOR_MONO` the excitation wavelength in nm, `UID_MOTOR_EXC_SLIT`, `UID_MOTOR_EM_SLIT`,
  `UID_MOTOR_EXC_FW`, `UID_MOTOR_EM_FW`, `UID_MOTOR_EXC_POL`, `UID_MOTOR_EM_POL`; `ACQ_PARAM_SCAN_COUNT`,
  `ACQ_PARAM_WL_STEP`, `ACQ_PARAM_INTEGRATION_TIME` in µs), `inst_checkAcq`, `inst_acqStart`; ICL's state machine goes
  Idle, Prepping, Prepped, LMB_Running, Stopped; the data come back on 25001.
- **EzSpec's files are XML** (`.ezspec_data`, `.ezspec_method`: `FelixSessionData`, UTF-8; sessions, groups, traces),
  readable with the standard library; `.ezspec_raw` is a binary with a version tag (`EZSPECRAWVER0008`) and an XML
  header.
- Also in the install: `developermode.exe`, `appOpticalTest.exe` (HORIBA's service and factory tools: never used by
  duettat), the Apps (`appA260.exe`, ...).

Known since the third probe (below): CR LF works, ICL's hello and answers, a second client is accepted. Not yet known:
what ICL answers with the instrument initialized, ICL's parameter list (`get help`), whether ICL stops when EzSpec
closes, the binary channel's packet format (25001), whether EzSpec notices another client's commands.

### With the Duetta on (2026-12-16; TESTING.md R1)

ICL's **`inst_status`** is the instrument's live state, as XML, one element per part (10:38, after initializing):

    <instrument uid="34" version="1.0" acqStatus="Idle" lastHdwInitResult="Success">
      <ex_monochromator uid="2" position="350"/>        <ex_bandwidth uid="11" position="5"/>
      <ex_polarizer uid="5" position="Open"/>          <em_bandwidth_1 uid="12" position="1"/>
      <em_polarizer_1 uid="6" position="Open"/>        <abs uid="29" position="0"/>  <ref uid="28" position="0"/>
      <ex_filterwheel uid="8" position="Open"/>        <aux uid="30" position="0"/>
      <em_filterwheel_1 uid="9" position="Open"/>      <ex_shutter uid="14" position="Closed"/>
      <em_shutter_1 uid="15" position="Closed"/>       <ex_lamp uid="1" position="On" timeout="0" door="Closed"/>
      <lmb uid="31" currentStatus="0x0" currentPoint="1" currentSet="0" currentRepeat="0"/>
      <sample_plate uid="22" ... plate_type="1"/>      <sample_lid uid="23" lidState="Closed"/>
      <ccd uid="27" temperature="5.09"/>
    </instrument>

(EzSpec's Current Status of Duetta, 11:49, names them: `ex_polarizer` is its "Ex. Filter Wheel2" and `em_polarizer_1` its "Em.Filter Wheel2" (their positions: ND 0.5, ND 1, Closed); `ex_bandwidth`, `em_bandwidth_1` the excitation and emission band passes in nm (emission 1 nm here); `ref`, `abs` the reference and absorbance detectors in µA; the CCD in °C. duettat reports them under EzSpec's names.)
**`inst_configuration`** is the XML of a run's `acq.HardwareConfig` (above). While initializing, `inst_getInstState`
says "Initializing", `inst_getHdwInitState` 1 (2 once done), `inst_status` is refused (-127) and
`inst_configuration` does not answer within 3 s: **duettat waits for "Idle" before anything else**, and allows
`inst_configuration` more time.

### The command stream (2026-12-16, R3)

- **`log_commands` does not log EzSpec's commands.** Set to 1 (10:42) before an absorbance run in EzSpec
  (`Sample A_AbsTSpec_2026-12-16T10-47-13`, 300-800 nm, 2 nm, 0.05 s, 5 nm, the standard holder, water): no command
  line in the run's `icl_log.txt`, in `EzSpec.log`, or in ICL's own session log. ICL's session logs are in
  `C:\ProgramData\HORIBA Scientific\EzSpec\icl_logs\icl_log_<start>.log`, one per ICL start (Windows lists the
  open one as 0 bytes). Likely per connection (to confirm: `get log_commands` from a new connection).
- **ICL's session log** names the addresses it listens on: the PC's network address and 127.0.0.1; the CCD's gains
  (High Light, Best Dynamic, High Sens., Ultimate Sens.); "Lid state changed to:" when the lid opens and closes.
- **EzSpec's run, as ICL saw it**: `acqReset`, `appendAcqSet` x3 then `acqCheckAcq` (the sample phase, method index
  0), the dark (1: one set), the blank (2: x3) all loaded at the start, then reset and reloaded before each phase.
  EzSpec prompts "Please insert sample." before the first phase and "Please insert blank." before the blank
  (`Measure_Blank_Action` After): a person's act between phases, which for duettat is a go-ahead.
- **The command's text, from ibl.dll** (its code around "inst_appendAcqSet "): for each (id, value) of a QMap, so
  ascending ids, `"%1,%2,".arg(id, 0, 10).arg(value)`, appended. So `inst_appendAcqSet 0,0,1,800,2,5,5,Open,...,`.
  `acq.py` builds an absorbance phase so; its sets equal EzSpec.log's (tests/test_acq.py).
- **ICL's own help** (`help`, read from icl.exe) describes every command; the ones duettat will need beyond the
  queries: `inst_appendAcqSet <id value>...`, `inst_checkAcq` (has the board check the setup), `inst_acqPrep`
  (prepares: moves to the initial positions), `inst_acqStart`, `inst_acqStop`, `inst_acqPause`/`Continue`,
  `inst_shutterSetMode id mode` (0 manual, 1 auto), `inst_dev_get uid`/`inst_dev_status uid` (any part by its uid,
  the uids of `inst_status`), `lmb_lidStatus` (0 closed, 1 open), `lmb_lampStatus` (0 off, 1 on, 2 lockout and the
  time left), `lmb_lampGetTotalOn` (1/10 h), `lmb_acqFirstData`/`lmb_acqNextData` (the data). Never: `kzc` ("Kill
  Zombie Clients"), `exit`, `inst_firmwareUpdate`, `lmb_lampClr*`, `lmb_lampSet*`, `*_saveDb`.

**R3b passed (11:12)**: `duettat icl-check`'s sets became, in ICL, EzSpec's own motor positions and timing (TESTING.md). ICL answers `inst_appendAcqSet` with the number of parameters it took (the method index aside: 28 for a whole set, 8 for a later one) and `inst_checkAcq` with the phase's time in ms, its points and 0 (4779, 251, 0): duettat checks both, and has ICL's own estimate before anything runs.

**R4 passed (11:26): ICL answers over SSH**, from another Windows session (it is a TCP server). So `instrument.connect()` can be the ICL client itself, as phnt's SDK: no bridge verbs in the desktop session (GUIDE.md section 3: "when the probes work over SSH too, remove bridge.py"; the session window stays, for the go-ahead and STOP at the PC). What still needs a desktop session: EzSpec, which starts ICL. **R5: ICL does not outlive EzSpec's acquisition window** (with only the launcher open, 25000 refuses). For Nicola (2026-12-16): (1) duettat beside EzSpec (EzSpec open in its acquisition window; duettat refuses, naming it, otherwise; acts only while ICL is Idle, under its own lock), or (2) duettat starting `icl.exe` itself when EzSpec is closed, and initializing the instrument (`inst_initialize` homes every motor: a go-ahead), knowing EzSpec shuts down a running ICL when it starts. Proposed: (1) first.
**Decided (Nicola, 2026-12-16 11:31): (1) now, (2) the goal.** For (2), first: what `inst_initialize` does (ICL's log while EzSpec initializes), and whether `icl.exe` started by duettat (from its session, without EzSpec) reaches the Duetta.

**The lamp (Nicola, 2026-12-16): it is on whenever the Duetta is powered; the only way to switch it off is to switch the instrument off.** So its hours are the cost of the Duetta being on, not of EzSpec or duettat. duettat never switches the lamp (`inst_lampOn`, `inst_lampOff`, `lmb_lamp*` stay refused); it reports the lamp's state and hours (`inst_status`, `inst_configuration`) in its status.

**Was: (Nicola agreed, 11:00): `duettat icl-check`** loads this morning's sample phase (300-800 nm, 2 nm, 0.05 s, 5 nm)
into ICL and has it check it, nothing moved; ICL's session log should then show the same "Method Index 0" sets and
`UID_MOTOR_*` positions as EzSpec's run (800, 698, 438; filter wheel 3, 2, 5; slit 4).

### The data path (2026-12-16, evening; EzSpec 1.4.3's `ibl.dll` and `icl.exe`, read offline)

How a measurement's data reaches EzSpec, from the strings and the disassembly of `ibl.dll` (EzSpec's client, CRClient)
and `icl.exe` (ICL's `binaryChannel` and `binMsgSender`):

- **The data come on ICL's binary channel (TCP 25001), not on the command channel.** ICL pushes them while an
  acquisition runs (`slt_lmb_dataRaw`, `slt_ccd_data`, `sig_binaryPacketReady`); EzSpec's client connects both
  channels ("Unable to Connect to both ICL channels").
- **A packet** (`ibl.dll`, CRClient's readyRead at 0x3eb80): a 20-byte header, then the payload.
  - bytes 0-1: 0xAA55 (little-endian; "Bad header" otherwise)
  - bytes 2-3: the packet's kind, 1, 2 or 3 (each to its own queue; anything else "Unknown binary packet")
  - bytes 4-5: the element's type: 1 = 1 byte, 2 = 2 bytes, 3 and 4 = 4 bytes, 5 = 8 bytes (so probably integer
    and float types; which is which: to see)
  - bytes 8-11: the number of elements; the payload is that many elements, at most 16384 bytes
  - bytes 6-7, 12-19: not read by this part of the client (an id, a set, a sequence number: to see)
  - ICL also sends metadata before the data (`%1,meta_data_template`; EzSpec's data recorder: "Got data without
    prior header-meta-data"): probably kind 3, 1-byte elements (text).
- **The binary channel serves one client only.** `binaryChannel::incomingConnection` (icl.exe 0x85bd0): when a new
  connection comes, it stops the sender serving the current one and starts one for the new socket;
  `setMaxPendingConnections(1)`. **So connecting to 25001 while EzSpec is open takes EzSpec's data channel away**:
  duettat must never connect to it beside EzSpec (no passive listening either), and `icl.refusal` never sends to it.
- A command-channel path exists too: `lmb_acqFirstData <count>`, `lmb_acqNextData <count>`, `lmb_acqDataSet
  <count>` (the board's data sets), and `ccd_setDataRetrievalMethod <id> <method> <header>` (0 = Telnet, 1 = Binary
  Channel). Whether these can be read while ICL itself drives an acquisition (`inst_acqStart`, which reads the board
  for its binary channel) is not known: they could take ICL's own data.
- EzSpec's `.ezspec_raw` does not hold the packets (no 0xAA55 in it): its own format ("EZSPECRAWVER0008", DARRAY,
  HDWX, XML).

**What it means for measuring.** Beside EzSpec (option 1), duettat cannot get the data of an acquisition without
taking EzSpec's binary channel, which leaves EzSpec without its data until it reconnects (whether it does: not
known). Measuring therefore points to option 2: duettat as ICL's only client, EzSpec closed, ICL started by duettat
(`icl.exe`, R5: ICL ends with EzSpec's acquisition window). To learn at the instrument, in this order:
1. icl.exe started alone (EzSpec closed): does it run, answer on 25000, and see the Duetta (`inst_isConnected`,
   `inst_getHdwInitState`)? Nothing moves. **Yes** (R6, 2026-12-16 16:56): it answers, sees the Duetta (connected 1), not
   initialized (0, state "Unknown"). EzSpec's EZ is ICL's `inst_initialize` (EzSpec's ICL log: hle_initialize, about 21 s).
2. `inst_initialize`: the Duetta's initialization, as EzSpec's EZ does (motors home: a person there). **Done** (R7, 2026-12-16
   17:05: `duettat icl-init --yes`, Idle in 21.3 s, init state 2; the reading then as C1's).
3. duettat's first absorbance acquisition, as EzSpec's (R3's sets): the packets on 25001 recorded raw, then read
   (their kinds, the element types, the fields at 6 and 12-19, the metadata), against EzSpec's own data for the
   same sample.
   **Done** (R8, 2026-12-16 17:31): `duettat icl-acquire --yes`. ICL ran it as EzSpec's (`inst_acqStart`, continue at
   Prepped, continue at Stopped; 31 s of scan). Every packet's element type is 1 (bytes); kind 3 = ICL's log lines,
   kind 2 = its state changes ("old,new"), kind 1 = the data, its sub-kind in bytes 12-13 (bytes 14-19 hold leftovers,
   not set): 5 a template, 4 a point's settings as text (`0,<point>,2,<nm>,5,..,8,<Ex. FW1>,..,11,<Ex. band pass>,..`;
   the ids are ICL's: 2 the monochromator), 3 a point's readings, 18 bytes: u16 point, float32 reference detector,
   float32 absorbance detector, float32 aux (-0.05: none), u32 ms from the start. Against EzSpec's own Ref and Abs
   traces for the same sample: within 1 % (reference) and 2-4 % (absorbance). EzSpec's traces are those detector
   values (its "Signals"); its absorbance comes from them, the dark and the blank (to work out from its files).

### EzSpec's own runs, read (2026-12-15, evening; copies on Nicola's Mac, `~/Desktop/instruments/duetta`)

Two run folders from this PC (an absorbance spectrum, 2026-03-02; a Capture Value, 2026-10-29) and EzSpec's 15
error archives (Oct-Nov 2026). Nothing of them is in this repository: only what they taught.

**A run's folder**: EzSpec makes one per run, `<sample>_<type>_<YYYY-MM-DDThh-mm-ss>` (types: `AbsTSpec`, `CVSP`...),
by default in the user's Documents. It holds `EzSpec.log` (EzSpec's log of the run, with ICL's lines copied in),
`icl_log.txt`, `<name>.ezspec_method`, `<name>.ezspec_data` (the result), `<name>-<time>.ezspec_raw`,
`Signals.ezspec_data` (every detector's signal and the correction factors), `corrections.ezspec_data` (the
instrument's, copied from `C:\ProgramData\HORIBA Scientific\EzSpec\instrument\`), and for a run with a blank
`blank.ezspec_data`, `blankCorrected.ezspec_data`. Errors: `Documents\EzSpecErrorInfo\EzSpec_ErrorLog_<time>.zip`,
each EzSpec's whole session log. **No log holds EzSpec's commands to ICL** (no `PC ->` lines): tomorrow's
`log_commands` is still needed for the command lines themselves.

**An acquisition, as EzSpec sets it up** (`EzSpec.log`): one or more *method indexes* (phases), each a list of *sets*,
each set a list of `ACQ_PID_<name>(<hex id>),<value>` pairs (what `inst_appendAcqSet` carries: ibl.dll builds it
from `%1,%2,` pairs). The ids seen: `METHOD_INDEX` 0x0, `EXC_MONO` 0x1 (nm), `EXC_SLIT` 0x2 (nm), `EMI_SLIT_1` 0x3,
`EXC_POL` 0x5, `EMI_POL_1` 0x6, `EMI_FW_1` 0x9, `EXC_SHUTTER` 0xb, `EMI_SHUTTER_1` 0xc (Open/Closed), `SCAN_COUNT`
0xf, `TIME_STEP` 0x10, `WL_STEP` 0x11 (nm), `INTG_TIME` 0x12 (µs), `ORDERSORT_ZONE` 0x13, `COL_CCD` 0x80,
`COL_REF` 0x81, `COL_TRANS` 0x82, `COL_AUX` 0x83, `COL_TEMP` 0x84, `COL_PROBE` 0x85, `COL_SETPOINT` 0x86,
`ENABLE_TRIGIN` 0x87, `TEMP_TYPE` 0x89, `CCD_BINSIZE` 0x96, `CCD_BIN2WAVE` 0x97, `CCD_INTG_TIME` 0x98 (µs),
`CCD_TRIG_MODE` 0x99, `ACQ_STARTMODE` 0x9a, `ACQ_AVG_MODE` 0x9b, `ACQ_AVG_COUNT` 0x9c, `REPEAT_TIME` 0x9d,
`REPEAT_COUNT` 0x9e, `INTERVAL_TIME` 0x9f, `STIRRER_ON` 0xa1, `SHUTTER_MODE` 0xa3 (Auto/Manual), `AUX_MODE` 0xa4,
`ENABLE_EVENTS` 0xa7. A set's later sets give only what changes. ICL turns them into motor positions
(`UID_MOTOR_*`, 1-based positions in the configuration's lists below): a 5 nm excitation band pass is slit
position 4 (of 1, 2, 3, 5, 10, 20); **the emission band pass of 5 nm went to `UID_MOTOR_EM_SLIT` 3: not yet
understood**.

- **Absorbance spectrum** (`ui.Absorbance_Spectra`, 300-800 nm, 2 nm, 50 ms, 5 nm): three phases, the blank, a dark
  (excitation monochromator at 180 nm, emission shutter Closed, shutter mode Manual, one point) and the sample;
  each scans **downward from 800 nm** in three sets split at the order-sorting crossovers (`inst_osXovers` 700,
  440): 800-700 nm in zone 0 with the excitation filter wheel at 3 (525LP), 698-440 in zone 1 at 2 (410LP), 438-300
  in zone 2 at 5 (Open); detectors Ref and Trans (no CCD), no averaging. 251 points a phase, 72 s in all.
  Three more (2026-03-06, a glass and two quartz slides, 250-1000 nm, 2 nm, 50 ms, 1 nm band pass, slit position
  1): the same three zones (1000-700 nm at 525LP, 151 points; 698-440 at 410LP; 438-250 Open), 376 points a phase,
  130 s in all; **Mode Both gives two traces, "<sample> 250-1000 Absorbance" and "... %Transmittance"**; the
  holder the universal tray (`sample_plate` type 3, "-UNI"; the standard cuvette holder is type 1): ICL knows which
  holder is in. The blank is measured with each run (`Measure_Blank` true, action After). The lamp: 179.3 h and 53
  starts in March, 219.7 h and 89 in October.
- **Capture Value** (`ui.Capture_Value_Single_Point`, excitation 470 nm, emission 607 nm, 5/5 nm, 1 s, 4
  accumulations): two phases, the sample (CCD, Ref, Trans; 410LP; shutter Auto) and the dark as above; the CCD
  (2048 pixels) snapped 4 times, 1 s each, 42.5 ms readout; the board's acquisition state in hex flags
  (0x50080, 0x60080, 0x40080, 0x20080, 0) and ICL's states Idle, Prepping, Prepped, LMB_Running, Stopped; 17 s in
  all. The result: one point, `Intensity [Counts/µA]` (the CCD's counts over the reference detector's current),
  37095.6, at the CCD pixel nearest 607 nm (607.048 nm read back), corrected (`dbl.Corrected` true).

**The result file is a read-back record**: each trace carries the settings as measured (`acq.AcqExcFilter` "410LP",
`acq.AcqEmiWavelength` 607.048, shutters, polarizers, the phase), the method (`ui.*`, `ibl.*`) and
**`acq.HardwareConfig`, the instrument's configuration** (likely what `inst_configuration` answers, to check):

| Part | What it says (2026-10-29) |
|---|---|
| `instrument` | uid 34, `acqStatus` Idle, `lastHdwInitResult` Success |
| `ex_monochromator` | limits -500 to 1600, resolution 0.1, a grating |
| `em_monochormator_1` (sic) | 222.602-1120.83 nm (the CCD's range), no grating to move |
| `ex_polarizer` | Open, Open, ND 0.5, ND 1, Open (the ND filters are here) |
| `em_polarizer_1` | Open, Open, Open, Closed, Open |
| `ex_filterwheel` | Closed, 410LP, 525LP, Closed, Open |
| `em_filterwheel_1` | Open, 15mm Aperture, Open, Open, Open |
| `ex_bandwidth`, `em_bandwidth_1` | 1, 2, 3, 5, 10, 20 (nm) |
| `ex_shutter`, `em_shutter_1` | open and close 2000 ms each |
| `ex_lamp` | 219.7 h on, max 10000 h, 89 starts |
| `lmb` | firmware 2.78 (Jan 11 2022), FPGA A.015, board revision D |
| `sample_plate` | the standard holder ("-SS"), type 1 |
| `ccd` | "Elite Ver 3.005.4" firmware; wavelength coefficients 1120.83, -0.328743, -5.87034e-05, 2.41194e-09, 0 (pixel 0 to 2047: 1120.8 to 222.6 nm, the range above) |

**What goes wrong on this PC** (the error archives): the board's USB lost (`LMB USB Open error: -201`, `Error LMB Lost
Connection`: the Duetta switched off or unplugged while EzSpec ran), ICL then in state `Idle_w_Error`; the
accessory's controller not found (`QNW No Controller Found`, read timeouts on a COM port: it is a serial device; the
standard holder has none); EzSpec unable to reach ICL at its start (refused, timeout); `lmb_lampGetOnTime` (a query
EzSpec sends) answering `LMB not open!`. duettat must say each in ICL's words, and treat `Idle_w_Error` as
"not ready".

### The candidates, in GUIDE.md section 3's order

1. **EzSpec's ICL over TCP (an API).** The best fit: typed commands, errors in words, every state readable. Two ways:
   (a) beside EzSpec, as a second client of the ICL EzSpec started (EzSpec stays the person's program; both send
   commands to one instrument: duettat would hold the lock while it acts); (b) duettat starting icl.exe itself, with
   EzSpec closed (EzSpec would shut it down on starting). Either way EzSpec's processing (dark offset, corrections
   from `corrections.ezspec_data`, blank subtraction, inner-filter correction) is EzSpec's: duettat reports ICL's
   signals as such, or reproduces the corrections (their file is XML), or (c) reads EzSpec's own files.
2. **HORIBA's EzSpec-SDK** (WebSocket, 25010, licensed): not needed if 1 works; the Duetta is not on its list.
3. **EzSpec's scripting:** none. **UI Automation of EzSpec:** the last resort, not needed.

Decided 2026-12-15: the first probe asks ICL on 25000 with read-only queries only (`discovery.READ_ONLY`). The
choice between (a), (b) and (c) after it, with Nicola.

### The first probe (setup 2026.12.15.1; `discovery.py`)

Until 2026.12.16.2 (the read-only version: `instrument.Duetta`), `instrument.local()` off the simulator was `Unchosen`: no study but the admin's
`diagnostics`, and `duettat probe` reports, read only: HORIBA's folders under Program Files, ProgramData and AppData
(their programs and settings files, `id.txt`, `icl_settings.ini` whole), HORIBA's processes with their sessions and
listen addresses, Device Manager's HORIBA devices, and ICL on 25000: its hello and its answers to
`inst_isConnected`, `inst_getHdwInitState`, `inst_getInstState`, `inst_status`, `inst_configuration`,
`inst_busyFlags`, `lmb_lampStatus`. Run it twice: with EzSpec closed (ICL should not answer), then with EzSpec open
and the Duetta initialized. Beside it: a screenshot of EzSpec's About and of its status (View > Status).

### The first probes at the PC (2026-12-15, setup 2026.12.15.1; Nicola)

1. **EzSpec closed:** EzSpec installed in `C:\Program Files\HORIBA Scientific\EzSpec` (with `icl.exe`, the
   examples, `launcher.exe`), drivers in `...\HORIBA Scientific\Drivers`, `C:\ProgramData\HORIBA
   Scientific\EzSpec\instrument\` holding `id.txt` ("Duetta") and `serviceReport_Settings.ini` (no corrections
   backup there yet). No HORIBA process; ICL refused on 25000 (as expected); no HORIBA USB device listed.
2. **EzSpec open on its start page** (the Apps: EzSpec, Protein A280, Pass/Fail, DiscoverEEM, DNA/RNA Purity,
   Concentration Curve; "User: ferralis"): only `launcher.exe` runs (account `WIN\ferralis`); **no `icl.exe` yet**:
   EzSpec starts ICL later, presumably on entering its acquisition interface (the EZ button). ICL still refused on
   25000; no HORIBA USB device listed.
   The probe's own gaps, fixed in 2026.12.15.2: EzSpec's program is `launcher.exe` (the probe looked for
   `EzSpec*.exe`); the USB query listed only present devices by name, so an empty list could not tell a Duetta
   switched off from one Windows does not know (now: HORIBA's devices present or not, by vendor id 0C9B too, and
   `duetta_usb`); the session was always null.

3. **EzSpec offline, in its acquisition interface** (setup 2026.12.15.2; the Duetta switched off; EzSpec's window:
   "HORIBA Scientific - EzSpec (Release) 1.4.3.1 (c66a48b1)", menus File, View, Lamp, Instrument, Help). **ICL runs
   and answers.**
   - Processes, all in the RDP desktop session 7, account `WIN\ferralis`: `launcher.exe` (the start page),
     `developermode.exe` (**EzSpec's main window**: the PID in its title), `icl.exe`.
   - **ICL listens on `0.0.0.0:25000`, `0.0.0.0:25001`, `[::]:25000`, `[::]:25001`: every interface.**
   - Its hello: `"\r\nRemote Command Interface server: (ICL)\r\r\n\ncmd: "`, a prompt `cmd: ` after every answer.
     CR LF ends a command. It took duettat's connection beside EzSpec's.
   - Its answers: the values, then the return code, then the prompt. `inst_isConnected` 0 (code 0),
     `inst_getHdwInitState` 0, `inst_getInstState` "Unknown", `inst_busyFlags` 0; `inst_status` and
     `inst_configuration`: `[E]: instrument_abstraction::_getInstConfigOrStatus - instrument not initialized!`, -102;
     `lmb_lampStatus`: 0, 0, `[E]: LMB not open!`, -203. So EzSpec's offline mode runs ICL with no instrument
     initialized (its emulation is EzSpec's, not ICL's).
   - USB: Windows knows "HORIBA Scientific Duetta" (`VID_0C9B&PID_0416`) and "HORIBA Scientific Compact CCD FL"
     (`VID_0C9B&PID_000E`), both absent (the Duetta off), Manufacturer "Cypress", Status "Unknown".
   - Settings: `serviceReport_Settings.ini` (EzSpec's Auto Cal: 460-480 nm, peak 473.4 nm; Water Raman: excitation
     350 nm, emission 365-500 nm, 5 nm band passes, 20 s, 2 accumulations; the band passes 1, 2, 3, 5, 10, 20 nm as
     slit positions 1-6).

   From it, 2026.12.15.3: `icl.py`, duettat's ICL client (the hello, a command a line, the answer read to the
   prompt and parsed: values, `[E]` errors, the code, the raw text kept), tested against `tests/fake_icl.py`, which
   answers with these bytes; the probe asks two more read-only queries, `get help` (ICL's parameter list) and
   `inst_getErrorLog`, and counts `developermode.exe` as EzSpec.

4. **The same, with setup 2026.12.15.3** (18:33): every query parsed; `inst_getErrorLog` empty (code 0); **`get help`
   lists ICL's parameters** (its reply puts the code in the middle: the usage line, `0`, then the list):
   `node_id`, `node_alias`, `node_descript`, `node_version`, `node_api_ver`, `log_commands`; the spectrograph
   (`spg_logMask`, `spg_nFound`, `spg_devIndex`, `spg_version`, `spg_pi`, `spg_sn`, `spg_fitParams[0..4]`,
   `spg_gain`, `spg_speed`, `spg_triggerType`, `spg_risingEdge`, `spg_intTime`, `spg_interval`, `spg_canAvg`,
   `spg_avgs`, `spg_xbinSize`, `spg_conv2Wave`, `spg_shutterOpen`, `spg_snapCount`); the accessory (`qnw_logMask`,
   `qnw_info`, `qnw_minSetPoint`, `qnw_maxSetPoint`, `qnw_probePres`, `qnw_minStrSpd`, `qnw_maxStrSpd`); the board
   (`lmb_logMask`, `lmb_instrType`, `lmb_fwVersion`, `lmb_fpgaVersion`, `lmb_boardRev`, `lmb_sysId`,
   `lmb_serialNum`, `lmb_storage`); `inst_logMask`, `inst_osXovers[0..1]`, `inst_forceLmbV`. 2026.12.15.4 reads
   each with `get <name>` (read only).

5. **The parameters, read** (setup 2026.12.15.4, 18:41): every `get <name>` answered, code 0, a value line (empty
   when unknown): `node_id` 1, `node_alias` "ICL", `node_descript` "Instrument Control Library", `node_version`
   "1.0.0.0 - Built Apr 21 2023-13:54:32", `node_api_ver` 220, **`log_commands` 0**; the spectrograph absent
   (`spg_nFound` 0, `spg_devIndex` -1, `spg_version` and `spg_sn` empty), its defaults `spg_intTime` 500,
   `spg_interval` 1000, `spg_gain` 0, `spg_speed` 0, `spg_avgs` 0, `spg_xbinSize` 1, `spg_conv2Wave` 1,
   `spg_shutterOpen` 1, `spg_fitParams[0..4]` all 1 (a placeholder, not a calibration); no accessory (`qnw_info`
   empty, set points 0, stirrer 100-1000); the board not open (`lmb_*` empty, `lmb_instrType` 0);
   **`inst_osXovers` 700 and 440** (likely the order-sorting filters' crossovers, nm). Units are not said by ICL:
   to be learned with the instrument (`spg_intTime` 500 is probably ms).

   **Decided (Nicola, 2026-12-15): ICL's command log on for tomorrow's spectra.** `log_commands` (0 now) suggests ICL
   can log every command it receives; set to 1 (`set log_commands 1`: ICL's own logging, nothing of the
   instrument), EzSpec's own command stream for one absorbance spectrum and one emission spectrum should land in
   `icl_log.txt`: the exact sequence duettat must send. Put back to 0 after. 2026.12.15.5 adds `duettat icl` to
   send it (read-only queries, `get`, and this switch only: `icl.refusal`), and TESTING.md (L0 tonight, R1-R5
   tomorrow).
6. **L0, the log switch** (2026.12.15.5, 18:53): `put log_commands 1` answered `Error: Unknown command`, **-501**:
   ICL's setter is **`set`** (EzSpec's client sends `set inst_forceLmbV %1`; icl.exe's "%s set to: "), the `put`
   in its usage text is not a command. `log_commands` stayed 0. No `icl_log*.txt` under AppData, LocalAppData or
   Documents (ICL writes `icl_log.txt` into each data folder). 2026.12.15.6: `duettat icl` sends `set log_commands
   0|1`; ICL's "Error: ..." lines are errors.
7. **L0 passed** (2026.12.15.6, 19:00): `set log_commands 1` -> "log_commands set to: 1", code 0; `get
   log_commands` 1; `set log_commands 0` -> "log_commands set to: 0", read back 0. A parameter is set with
   `set <name> <value>`, its answer "<name> set to: <value>" then 0. Where ICL writes the logged commands: R3,
   with the Duetta on (each data folder's `icl_log.txt`, presumably).

Next, with the Duetta on (2026-12-16): EzSpec's acquisition interface with the instrument initialized, then
`duettat probe` (every query should then answer; `inst_configuration` is the instrument's own description); then
EzSpec closed, the Duetta on: is it present in Windows, and does ICL stop with EzSpec?

## 2. The study kinds

**2026.12.16.2, read only** (NEW_TRANSLATOR.md step 10): `reading` (ICL's state and `inst_status`: the excitation
monochromator in nm, band passes, filters, polarizers, shutters, the lamp and its door, the lid, the holder, the
CCD's °C), `wait` (time, nothing sent), the admin's `diagnostics` (`snapshot()`: the configuration too). No kind
needs the go-ahead yet; the template's placeholder `move` and its `move_max_mm` are gone.

Next, measuring: an absorbance spectrum first (`acq.absorbance_sets`, checked by R3b), once the data's way back is
known (ICL's binary channel, 25001, or `lmb_acqFirstData`: from ibl.dll), with its go-ahead (`inst_acqPrep` moves the
monochromator, filter wheels and slits to their start; the shutter opens) and the person's act between phases
(EzSpec's "Please insert sample." / "Please insert blank."). Then an emission spectrum, an EEM, kinetics.

**EzSpec's absorbance, found (2026-12-16 evening; `absorbance.py`)**: from its run's `Signals.ezspec_data` (the
detectors' traces: Dark, one point at 180 nm; Sample and Blank, 251 points each) and its result: each reading less
the dark's, the absorbance detector over the reference detector, the sample's ratio over the blank's,
A = -log10(((abs_s - abs_d)/(ref_s - ref_d)) / ((abs_b - abs_d)/(ref_b - ref_d))), equal to EzSpec's to 2e-16 at every
point. Its `XCorrect_*` factors (one per order-sorting zone: 1.053, 1.409, 2.145) scale only its "blankCorrected"
trace; they cancel in A. With R8 (the readings as EzSpec's), an absorbance kind needs only the three phases run
and the go-ahead between them.

**Decided (Nicola, 2026-12-16 17:40):**
- **The blank is its own study.** A `blank` study (the blank's phase and the dark) then any number of `absorbance`
  studies using it (each its sample's phase; A from that blank and dark), each behind its go-ahead (the person puts
  the blank or the sample in the holder and closes the lid: EzSpec's "Please insert blank." / "Please insert
  sample."). The same range, step, integration and band pass for a blank and the samples that use it.
- **duettat starts and initializes ICL (option 2), from the session window** (the desktop session, so ICL is not
  tied to an SSH connection): when EzSpec is closed and no ICL runs, the session window starts `icl.exe` from
  EzSpec's folder; the first measurement initializes the Duetta (`inst_initialize`, the motors home) under its
  go-ahead. Never beside EzSpec (one binary-channel client; EzSpec drives its own ICL).
- **Learnt for it (R9, R10, 2026-12-16 evening):** ICL closed after its binary client vanished while it was
  stopping (R9), and lived on after a client that closed after Idle (R10). So the session window holds the binary
  channel for ICL's whole life (one long-lived client, closed only after Idle or with ICL), not each measurement.
  And ICL runs without a visible console: text selected in its console window (QuickEdit) froze it (17:56).
- **ICL does not guard the lid** (R11: a whole scan with the lid open, room light +0.6 % on the absorbance
  detector, +1.5 % on the reference): duettat refuses with the lid open and stops (`inst_acqStop`) if it opens.
- **EzSpec ends any running ICL** and starts its own (R12): the session window never starts ICL while EzSpec runs,
  and a request whose ICL vanishes says so (EzSpec opened) instead of retrying.

**Built (2026.12.16.20):** `iclhost.py` (the session window's keeper: ICL started with no console when EzSpec is closed, its binary channel held and recorded to `DUETTAT_HOME/icl/binary_<time>.bin`), `measure.py` (a phase through ICL: refusals first, initialization if needed, the lid checked before and during, STOP, the data read from the record), `spectra.py` (the kinds; blanks kept in `DUETTAT_HOME/blanks`, readings and spectra as CSV in `DUETTAT_OUT/spectra`). **One cuvette per request**: labt's go-ahead is asked once per request, so a blank and each sample are requests of their own (the decided "each behind its go-ahead"). Each run's ratio is taken less its own dark (the blank's kept with it). The absorbance range allowed: 250-1000 nm (`studies.NM`): Nicola's to confirm. A measurement leaves the monochromator and wheels where it ended (as EzSpec does): `left_changed` says so. To try at the Duetta: TESTING.md phase 3.

To build, in order: the session window's ICL (start, watch, stop with it); the kinds `blank` and `absorbance`
(`acquire`'s run, for each phase: the sets, `inst_acqStart`, continue at Prepped and Stopped; STOP = `inst_acqStop`;
the blank's points kept in the request for the samples after it); their results (the spectrum A per nm, the
readings in a file); the simulator's version of both; the tests. Then, at the Duetta: a blank and two samples from
the chat, against EzSpec's run of the same cuvettes.

## 3. Phases at the instrument

TEMPLATE: each phase written down before it is run (GUIDE.md, section 7).

### The spectrum, live (Nicola, 2026-12-17 12:29: as ls6t's status window, not in the session window)

- In the chat: an absorbance result's `spectrum` comes whole (`studies.WHOLE_IN_CHAT`), and the instructions say to
  offer to plot it.
- A view window, live during a phase: duettat's part is `viewer.collect()` (the running phase's points read from the
  session window's record where `measure.write_live` says the phase began, a sample's scan as A against its blank;
  else the newest spectrum CSV). **The window itself is every translator's** (Nicola: "other tools face the same
  opportunity"): asked of labt (2026-12-17): `lab_translator.viewer` (the tk window, the plot, the refresh), the
  template's `<tool> view` and its Start menu shortcut, each translator's `viewer.collect()`. duettat wired it in 2026.12.17.4 (labt 2026.12.17.3), with the plot pages:
  each blank and absorbance result names its page (`plot_file`), the chat fetches it with `get_file`.

### Fluorescence (Nicola, 2026-12-17: emission, EEM and A-TEEM, all; the pink sample for now)

From EzSpec's own runs (copies on Nicola's Mac: `Sample A_EM_2026-12-17T15-14-18`, `Sample A_EEM_2026-12-17T15-20-34`;
`Sample A_CVSP_2026-10-29T15-14-35`, a single point):

- **The sets**: as absorbance's, with `COL_CCD 1`, `CCD_INTG_TIME` (µs), `CCD_BINSIZE 1`, `CCD_BIN2WAVE 1`,
  `CCD_TRIG_MODE 1`, `EMI_SLIT_1` (the emission band pass), `ACQ_AVG_MODE`/`ACQ_AVG_COUNT` (EzSpec's "Detector
  Accumulations"). An emission spectrum: one set at the excitation (520 nm). An EEM: the excitation scanned downward
  in the order-sorting zones (600-440 nm, 430-250 nm), `WL_STEP` the excitation step. Then the dark, method 1: one
  point at 180 nm, the emission shutter closed, `SHUTTER_MODE Manual`. No blank (except A-TEEM).
- **EzSpec's result, exactly** (to 1e-16 at every point of both runs): I(ex, em) = (CCD_sample - CCD_dark)(em) x
  MCorrect(em) / ((Ref_sample(ex) - Ref_dark) x XCorrect(ex)). MCorrect (emission, per CCD pixel) and XCorrect
  (excitation) per band pass: EzSpec's `corrections.ezspec_data` (`MCorrect_05nm_O`, `XCorrect_05nm_O`, ...).
- **The CCD's wavelengths**: its calibration polynomial (inst_configuration's ccd coefficients: 1120.83 - 0.328743 p
  - 5.87034e-05 p^2 + 2.41194e-09 p^3) at whole pixels p; EzSpec kept p 967-1630 (750-439 nm) for 440-750 nm, 743
  pixels for 400-750 nm ("Emission Increment: 0.5 nm (1 pixel)").
- **A-TEEM** (EzSpec's manual, 2.5.2 and 6.4.2.2): an EEM with the absorbance of the sample and a blank measured with
  it; F_ideal = F_obs x 10^((Abs_ex + Abs_em)/2), 1 cm cuvettes; the checkbox only when the band passes are equal.
  At the Duetta (15:50) the checkbox was greyed with both at 5 nm: perhaps a licensed option (EzSpec has a license
  controller); Nicola to check. duettat can build it from its EEM and its absorbance (exact to EzSpec's).
- **Learnt (F1, 2026-12-17 16:24)**: how the CCD's data come (below, "The CCD's data"); then the kinds `emission`
  and `eem` (2026.12.17.14); `ateem` next.

### The CCD's data (F1: EzSpec's EEM sets replayed through duettat's ICL, 2026-12-17 16:24)

- With a fluorescence set (COL_CCD 1), kind 1 also carries **element type 4 (float32)**, the header's count the
  number of elements (not bytes): **sub-kind 1**, once a phase, 2048 floats, the CCD's wavelength per pixel (falling,
  1120.5 to 222.1 nm): ICL's calibration, the polynomial of `inst_configuration` at pixels 1-2048 (1-based, as the
  note above counts them; at 0-based pixels it is half a nanometre off), and **exactly EzSpec's emission axis** (its 743 X values of the EEM). **Sub-kind 2**, one a
  point, in the points' order, 2048 floats: the CCD's counts per pixel (a dark about 600; **65535 saturated**: the
  scatter at the excitation, 4-12 pixels at most excitations of the pink sample).
- A point's settings (4), reading (3) and spectrum (2) may interleave with the next point's: each sub-kind keeps
  its order, so the n-th spectrum is the n-th point's (every replayed excitation correlates best with EzSpec's same
  excitation, r 0.99-1.0 above 290 nm; intensities within 1-5 %, the suspension drifting).
- The replay ran 36 excitations in 12 s (0.05 s each), the dark in 2.5 s; 326 kB on the channel.
- **EzSpec's pixels for a range**: those within 0.6 nm of it (both runs' ends: 400-750 nm gives 743 pixels,
  399.593-750.223 nm; 440-750 gives 664, 439.455-750.223 nm; any tolerance from 0.55 to 0.65 nm fits both).
- **The corrections**: at the PC in `C:\ProgramData\HORIBA Scientific\EzSpec\instrument\corrections.ezspec_data`
  (EzSpec copies it into each run's folder); per band pass `MCorrect_<bp>nm_O` (245-1100 nm by 1 nm) and
  `XCorrect_<bp>nm_O` (240-1010 nm by 5 nm), identical for every band pass on this Duetta; EzSpec interpolates them
  linearly (exact). duettat reads that file at the PC (never in this public repository).
- **duettat's result, checked**: fluorescence.py on EzSpec's own Signals of both runs gives EzSpec's results to
  2e-16 (EM 664 points; EEM 36 x 743).

### Fluorescence in duettat (2026.12.17.14)

- Kinds `emission` (excitation_nm, em_start_nm, em_end_nm) and `eem` (ex_start_nm, ex_end_nm, ex_step_nm default 10,
  em range); integration_s (0.05), ex_ and em_band_pass_nm (5) as EzSpec's defaults in its runs. Each its own
  request behind the go-ahead (one cuvette), its sets EzSpec's exactly (tests), its own dark, no blank.
- The result: I in **counts/µA** (EzSpec's numbers; EzSpec labels no unit); saturated pixels get no I in the chat
  (`saturated_nm`, why and the fix: a shorter integration or a narrower band pass), the CSV keeps the computed one
  flagged; `peak` away from the excitation's scatter (within the two band passes of ex and 2 ex) and saturated
  pixels, its rule said with it. An EEM: the matrix CSV (rows emission, columns ex_<nm>) and the raw counts' CSV.
- Plot pages: an EEM's is a map (labt 2026.12.17.8, asked for it: a heat map with contours, colour range, log; the
  same for ls6t's maps): excitation against emission, saturated pixels no value (grey). An emission's: lines.
- `duettat view`: live, an emission's newest raw CCD spectrum; an EEM's matrix of raw counts filling up an
  excitation a row (the corrected one needs the dark, read last); then the result (an EEM's as a map, its saturated
  pixels from the counts' file).
- The simulator: ICL's wavelengths, a dark of 600, a scatter line at the excitation (saturating), a band near 590 nm
  excited best near 520; corrections 1 (said in the result) when the file is not there.
- Not done: the CCD's accumulations (EzSpec's "Detector Accumulations": ACQ_AVG_MODE/COUNT, not yet seen other than
  1), inner-filter correction, blank subtraction, A-TEEM.
