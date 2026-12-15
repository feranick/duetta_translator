# Changelog

| Version | What and why |
|---|---|
| 2026.12.15.1 | Generated from labt's translator template (labt 2026.12.15.5): runs on the simulated instrument with the placeholder kinds `wait` and `move`. Off the simulator, `instrument.local()` is `Unchosen`: no study but the admin's `diagnostics`, and `duettat probe` reports what is on the PC, read only (`discovery.py`): EzSpec's install, `icl_settings.ini`, HORIBA's processes and their listen addresses, the Duetta's USB devices, and EzSpec's ICL on TCP 25000 (its hello, and its answers to read-only `inst_*` queries only), so the first setup at the PC answers planning.md section 1's questions. |
| 2026.12.15.2 | The first probes at the PC (planning.md section 1): `duettat probe` sees EzSpec by its program, `launcher.exe` (`ezspec_running`, and `icl_running`), lists HORIBA's devices Windows knows, present or not, by HORIBA's USB vendor id 0C9B too, and says whether the Duetta's own (`VID_0C9B&PID_0416`) is known and present (`duetta_usb`); each process's Windows session (it was always null); every small `.ini` in HORIBA's folders read (`settings`); duettat's own install folder left out. |
