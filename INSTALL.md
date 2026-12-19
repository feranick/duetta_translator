# Installing duettat on the instrument PC

duettat lets LLM apps run the Duetta (Duetta): each request checked against the limits a person set,
anything that changes the instrument done only after a person's go-ahead, and what the instrument did read back. This
guide installs it on the PC that runs EzSpec. People who will use the instrument from their own computers read
labt's [USER_GUIDE.md](https://github.com/feranick/lab_translator/blob/main/USER_GUIDE.md) instead.

TEMPLATE: what is particular to the Duetta (the software's version, a setting to make in it, what the setup builds
at the PC) goes in the sections below as it is found; `planning.md` keeps the dates and findings.

## 1. What is needed

- 64-bit Windows 10 or 11, with EzSpec installed.
- An account with Administrator rights for the installation (the setup asks Windows for them).
- For the Claude app on another computer: Windows' OpenSSH Server (Settings > System > Optional features), and the
  other computer's SSH key in the account's `authorized_keys` (an administrator account:
  `C:\ProgramData\ssh\administrators_authorized_keys`). Step by step: the
  [administrator's guide](https://github.com/feranick/lab_translator/blob/main/lab_translator/guides/ADMIN_GUIDE.md), section 5 (installed beside this guide as ADMIN_GUIDE.html).

Nothing else: the setup carries its own Python and every package.

## 2. Install, or update

1. Download `duettat-setup-<version>.exe` from the newest release on https://github.com/feranick/duetta_translator/releases (its `.sha256` beside it).
2. Run it. Windows SmartScreen may say "Windows protected your PC" (the setup is not code-signed): More info > Run
   anyway.
3. The choices:

| Choice | What it does | Default |
|---|---|---|
| duettat (required) | `C:\Program Files\duettat`: the commands, the MCP server, a private Python with every package, the guides and examples | on |
| Add duettat to every account's PATH | `duettat` and `duettat-mcp` in any terminal, also over SSH | on |
| Start menu for every account | duettat session, duettat PowerShell, the guides, Connect from another computer; for administrators, the admin page, their guide and Uninstall | on |
| Session on every account's desktop | duettat session on the common desktop (Public Desktop): every account that logs on sees it | on |
| Start the session at log-in | the session window (with its bridge) at every log-in of every account, minimized | off |
| Open port 8953 for users' chats | the firewall rule for the facility session (a facility PC): every network (domain, private, public), this setup's Python only | on |
| Make this a facility PC | `duettat admin init`, once (section 5) | off |

An update is the same: run the newer setup. It ends duettat's running processes first (a running request is asked to
stop, and puts the set-up back, before anything is ended) and keeps every account's profile and results
(`~\duettat`, `~\duettat_runs`) and the facility folder. `install.log` in the install folder says what the setup
checked.

## 3. First steps at the PC

1. **The session window**, in the account where EzSpec runs: Start > duettat > duettat session, or tick
   "the session at log-in". It runs the bridge (the way to EzSpec) and shows the Duetta now, the request with
   its go-ahead question (Yes / No) and STOP; End session stops the bridge, after a running request has put the set-up
   back. Over SSH, while that account is logged on at the PC: `duettat bridge start` opens it, minimized. Check it:
   `duettat bridge status`, then `duettat bridge ping`. Leaving the PC: lock the screen or disconnect; logging
   off ends the session and its bridge, as it ends EzSpec.
2. **The profile**: a person who knows the Duetta reviews the limits: `duettat profile show`, then
   `duettat profile set reviewed true`.
3. **A first look**: Start > duettat > duettat PowerShell, then `duettat instrument`.

The simulator works anywhere, with no instrument: `set DUETTAT_MODE=sim` in that PowerShell, then
`duettat session` (the window, on the simulator), and `duettat run examples\studies.json` in that PowerShell.

## 4. The Claude app

- **On this PC:** in the Claude app's MCP settings, `{"mcpServers": {"duettat": {"command": "duettat-mcp"}}}`.
- **On another computer**, over SSH: `connect.txt` in the install folder (Start > duettat > Connect from another
  computer) has the entry and a command that checks it. `duettat connect` writes the same for another account.

Quit the Claude app completely and open it again after changing its settings, and after each update of this PC's
setup (it ends the running server; the app does not always reconnect). Replace any older "duettat" entry: one that
names a `python.exe` (a pip install from before the setup) stops working once that Python is gone.

## 5. A facility PC (several people, from their own computers)

As an administrator, once: `duettat admin init` (or the setup's choice) makes `C:\ProgramData\duettat`: the
policy (who may use the instrument, each one's limits), usage, the session's certificate. `duettat admin` opens the
admin page. A user's chat reaches the instrument through a session started at the PC (Start > duettat >
duettat session: the line and QR code to pair with, and the same bridge, request and STOP), on port 8953.
The line gives this PC's own name; if users' computers cannot reach the PC by that name (only by its IP, say), set
the address they can reach on the admin page, under "For users": the session's line and its certificate then carry it.
The [administrator's guide](https://github.com/feranick/lab_translator/blob/main/lab_translator/guides/ADMIN_GUIDE.md) (Start > duettat > duettat guide for administrators) has the rest: the admin
page, users' accounts and limits, the certificate, SSH.

## 6. Uninstall

Settings > Apps > duetta-translator (duettat), or Start > duettat > Uninstall duettat
(administrators). Profiles, results and the facility folder are kept; an account that ran
`duettat bridge at-logon` runs `duettat bridge stop` first to remove its scheduled task.

## When something goes wrong

| What you see | What to do |
|---|---|
| "duettat is being updated on this PC" | the setup is replacing the files: try again in a minute |
| the setup cannot end a duettat process | most likely the Claude app's connection over SSH (run with administrator rights): let the setup end it as an administrator, or quit the Claude app on the other computer, then Retry |
| `duettat bridge status`: never run, or stopped | open the session window in the account where EzSpec runs (section 3) |
| the Claude app does not show duettat's tools | run the check command in `connect.txt` from the other computer's terminal; it must print the instrument's JSON without asking for a password |
