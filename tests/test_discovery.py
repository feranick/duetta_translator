"""discovery.py and instrument.Unchosen: what `duettat probe` reports on the PC before the control surface is chosen."""
import socket
import threading

import pytest

from duetta_translator import discovery, instrument


@pytest.fixture
def fake_icl():
    """A stand-in for EzSpec's icl.exe: a TCP server that greets, then answers each line it reads. It records what it
    was sent, so the tests can check the probe sends nothing but ICL's read-only queries."""
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen()
    seen = []

    def serve():
        while True:
            try:
                c, _ = srv.accept()
            except OSError:
                return
            with c:
                c.sendall(b"Instrument Control Server! 1.0.0.0\r\n")
                buf = b""
                while True:
                    b = c.recv(4096)
                    if not b:
                        break
                    buf += b
                    while b"\n" in buf:
                        line, buf = buf.split(b"\n", 1)
                        cmd = line.strip().decode()
                        seen.append(cmd)
                        c.sendall(f"{cmd}: ok\r\n".encode())

    threading.Thread(target=serve, daemon=True).start()
    yield srv.getsockname()[1], seen
    srv.close()


def _closed_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def test_icl_keeps_the_hello_and_each_answer_and_sends_only_read_only_queries(fake_icl):
    port, seen = fake_icl
    r = discovery.icl(port, timeout_s=2)
    assert r["answered"] and r["hello"].startswith("Instrument Control Server!")
    assert r["queries"]["inst_status"].strip() == "inst_status: ok"
    assert seen == list(discovery.READ_ONLY)
    assert all(q.startswith(("inst_", "lmb_")) and not any(w in q for w in ("set", "On", "Off", "Start", "move", "Open"))
               for q in discovery.READ_ONLY)                    # nothing that sets, moves, lights or starts


def test_icl_says_why_nothing_answered():
    r = discovery.icl(_closed_port(), timeout_s=1)
    assert r["answered"] is False and r["error"]


def test_folders_find_ezspec_icl_its_settings_and_the_instrument_id(tmp_path):
    root = tmp_path / "Program Files"
    ez = root / "HORIBA Scientific" / "EzSpec"
    (ez / "instrument").mkdir(parents=True)
    (ez / "instrument" / "id.txt").write_text("Duetta\n")
    (ez / "launcher.exe").write_bytes(b"MZ")                          # EzSpec's program
    (ez / "icl.exe").write_bytes(b"MZ")
    (ez / "icl_settings.ini").write_text("[remote]\nport=25000\n")
    duettat = root / "duettat"                                          # duettat's own install: not HORIBA's
    duettat.mkdir()
    (duettat / "connect.txt").write_text("x")
    (root / "Other Vendor").mkdir()
    (root / "Other Vendor" / "x.exe").write_bytes(b"MZ")
    f = discovery.folders([root, tmp_path / "missing"])
    assert f["folders"] == [str(root / "HORIBA Scientific")]
    assert f["ezspec_exe"] and f["icl_exe"]
    assert list(f["id_txt"].values()) == ["Duetta"]
    assert "port=25000" in list(f["settings"].values())[0]
    assert not any("Other Vendor" in x["path"] for x in f["files"])


def test_inventory_asks_icl_and_keeps_each_part_apart(fake_icl, monkeypatch):
    port, _ = fake_icl
    monkeypatch.setattr(discovery, "ICL_PORT", port)
    monkeypatch.setattr(discovery, "usb_devices", lambda: (_ for _ in ()).throw(RuntimeError("no PowerShell")))
    inv = discovery.inventory()
    assert inv["usb"] == {"error": "RuntimeError: no PowerShell"}        # one part failing ...
    assert inv["icl"]["answered"]                                          # ... the others still reported
    assert isinstance(inv["processes"], list)


def test_off_the_simulator_local_is_unchosen_read_only(monkeypatch):
    monkeypatch.setenv("DUETTAT_MODE", "instrument")
    monkeypatch.setattr(discovery, "inventory", lambda: {"platform": "test"})
    inst = instrument.local()
    assert isinstance(inst, instrument.Unchosen)
    st = inst.status()
    assert st["reachable"] is False and "planning.md" in st["why"] and "ezspec_running" in st
    snap = inst.snapshot()
    assert snap["pc"] == {"platform": "test"} and snap["reachable"] is False
    for verb, args in (("wait", (1, lambda: False)), ("move", (1.0, lambda: False))):
        with pytest.raises(RuntimeError, match="does not drive the Duetta yet"):
            getattr(inst, verb)(*args)
    assert "pc.*" in inst.VOLATILE                                        # pids and ports: never "left changed"


def test_processes_leave_out_duettat_itself():
    import os
    assert all(p["pid"] != os.getpid() and not p["name"].lower().startswith("duettat") for p in discovery.processes())


def test_status_sees_ezspec_by_its_launcher_and_icl(monkeypatch):
    procs = [{"name": "launcher.exe", "exe": r"C:\Program Files\HORIBA Scientific\EzSpec\launcher.exe", "pid": 1},
             {"name": "icl.exe", "exe": r"C:\Program Files\HORIBA Scientific\EzSpec\icl.exe", "pid": 2}]
    monkeypatch.setattr(discovery, "processes", lambda ports=True: procs)
    b = discovery.brief()
    assert b["ezspec_running"] and b["icl_running"]
    monkeypatch.setattr(discovery, "processes", lambda ports=True: procs[1:])
    assert not discovery.brief()["ezspec_running"]


def test_the_duetta_s_usb_device_is_told_apart_present_or_not(monkeypatch):
    dev = {"FriendlyName": "HORIBA Scientific Duetta", "InstanceId": "USB\\VID_0C9B&PID_0416\\DU1", "Present": False}
    monkeypatch.setattr(discovery, "usb_devices", lambda: [dev])
    monkeypatch.setattr(discovery, "icl", lambda *a, **k: {"answered": False})
    assert discovery.inventory()["duetta_usb"] == {"known": True, "present": False}
    monkeypatch.setattr(discovery, "usb_devices", lambda: [{**dev, "Present": True}])
    assert discovery.inventory()["duetta_usb"] == {"known": True, "present": True}
