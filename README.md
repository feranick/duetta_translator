# duettat: the Duetta for LLM-based tools

duettat (duetta_translator) lets a chat run studies on the Duetta (Duetta): it writes `{name: study}`,
duettat checks it against the limits a person set, runs it one request at a time with a person's go-ahead before
anything moves, and reports what it read back. On a shared facility PC it runs on labt (lab_translator): each
account's limits, usage, sessions paired from the user's own computer, the admin page.

The Duetta is HORIBA's fluorescence and absorbance spectrometer (UV-Vis-NIR absorbance 250-1000 nm, fluorescence
emission 250-1100 nm on a cooled CCD, EEMs), run by HORIBA's EzSpec. duettat talks to the instrument control server
EzSpec starts (ICL, TCP 25000). **Today** duettat reads the Duetta beside EzSpec (`reading`: its state; the
admin's `diagnostics`: everything readable) and, with EzSpec closed, measures through an ICL of its own that the
session window keeps: absorbance (`blank`, then `absorbance`, EzSpec's formula) and fluorescence (`emission`, `eem`:
EzSpec's formula with the Duetta's own correction curves), each behind a person's go-ahead, with a plot page for the
chat and `duettat view` live at the PC (`planning.md`).

## Install (development)

```
python installer/labt.py install
pip install -e ".[mcp,test]"
pytest -q tests                     # on the simulated instrument
```

## Use

| | |
|---|---|
| the instrument PC | `duettat-setup-<version>.exe` from the releases (https://github.com/feranick/duetta_translator/releases): `INSTALL.md` |
| a chat on the instrument PC or over SSH | `duettat-mcp` (stdio); `duettat connect` gives the Claude app's entry for another computer |
| the session window at the PC (the bridge to EzSpec, the request, the go-ahead, STOP) | `duettat session`; `duettat bridge start` (from SSH), `bridge status`, `bridge ping` |
| a probe at the PC (everything readable, as JSON, to paste) | `duettat probe` |
| a facility user's chat | `duettat session` at the PC, then labt-client pairs (labt's USER_GUIDE) |
| the command line | `duettat --help` |
| the simulator | `DUETTAT_MODE=sim` |

## Documents

`INSTALL.md` (installing on the instrument PC), `GUIDE.md` (how to build duettat for the instrument),
`CHANGELOG.md`, `planning.md`.

Generated from labt's translator template (labt 2026.12.16.1); `copier update` brings its later changes.
