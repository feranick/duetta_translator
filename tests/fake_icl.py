"""A stand-in for EzSpec's icl.exe, answering with the bytes the real one sent at the PC (2026-12-15, EzSpec 1.4.3.1
offline, instrument off; planning.md section 1). It records every line it was sent."""
import socket
import threading

HELLO = b"\r\nRemote Command Interface server: (ICL)\r\r\n\ncmd: "
OFFLINE = {        # command -> what ICL answered before its prompt
    "inst_isConnected": b"\r\n0\r\n0\r\n",
    "inst_getHdwInitState": b"\r\n0\r\n0\r\n",
    "inst_getInstState": b"\r\nUnknown\r\n0\r\n",
    "inst_status": b"\r\n\r\n[E]: instrument_abstraction::_getInstConfigOrStatus - instrument not initialized!\r\n-102\r\n",
    "inst_configuration": b"\r\n\r\n[E]: instrument_abstraction::_getInstConfigOrStatus - instrument not initialized!\r\n-102\r\n",
    "inst_busyFlags": b"\r\n0\r\n0\r\n",
    "lmb_lampStatus": b"\r\n0\r\n0\r\n[E]: LMB not open!\r\n-203\r\n",
    "inst_getErrorLog": b"\r\n0\r\n",
    "get help": (b"\r\nget help | <param_name>\r\n0\r\n\r\nwhere <param_name> is one of:\r\r\n\n    node_id\r\n"
                 b"    node_version\r\n    spg_sn\r\n    spg_fitParams[0]...spg_fitParams[4]\r\n    lmb_fwVersion\r\n"
                 b"    inst_osXovers[0]...inst_osXovers[1]\r\n"),         # the real list, shortened
    # `get <name>`, as they answered (EzSpec offline, 18:41): a value line, empty when unknown, then 0
    "get node_id": b"\r\n1\r\n0\r\n",
    "get node_version": b"\r\n1.0.0.0 - Built Apr 21 2023-13:54:32\r\n0\r\n",
    "get spg_sn": b"\r\n\r\n0\r\n",
    **{f"get spg_fitParams[{i}]": b"\r\n1\r\n0\r\n" for i in range(5)},
    "get lmb_fwVersion": b"\r\n\r\n0\r\n",
    "get inst_osXovers[0]": b"\r\n700\r\n0\r\n",
    "get inst_osXovers[1]": b"\r\n440\r\n0\r\n",
    # ICL's own command log, as it answered (2026.12.15.6, 19:00)
    "set log_commands 1": b"\r\nlog_commands set to: 1\r\n0\r\n",
    "set log_commands 0": b"\r\nlog_commands set to: 0\r\n0\r\n",
    # the set-up, as ICL answered duettat icl-check (2026-12-16 11:12): the parameters taken; ms, points, 0
    "inst_acqReset": b"\r\n0\r\n",
    "inst_checkAcq": b"\r\n4779\r\n251\r\n0\r\n0\r\n",
    "get log_commands": b"\r\n0\r\n0\r\n",
}
UNKNOWN = b"\r\nError: Unknown command\r\n-501\r\n"         # as ICL answered `put log_commands 1` (2026-12-15)


class FakeIcl:
    def __init__(self, answers=None, split=False):
        self.answers = dict(OFFLINE if answers is None else answers)
        self.split = split                               # send each answer in two pieces (TCP may)
        self.seen = []
        self.srv = socket.socket()
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen()
        self.port = self.srv.getsockname()[1]
        threading.Thread(target=self._serve, daemon=True).start()

    def _send(self, c, data):
        if self.split and len(data) > 4:
            c.sendall(data[:3])
            c.sendall(data[3:])
        else:
            c.sendall(data)

    def _serve(self):
        while True:
            try:
                c, _ = self.srv.accept()
            except OSError:
                return
            threading.Thread(target=self._client, args=(c,), daemon=True).start()

    def _client(self, c):
        with c:
            self._send(c, HELLO)
            buf = b""
            while True:
                try:
                    b = c.recv(4096)
                except OSError:
                    return
                if not b:
                    return
                buf += b
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    cmd = line.strip().decode()
                    if not cmd:
                        continue
                    self.seen.append(cmd)
                    a = self.answers.get(cmd, UNKNOWN)
                    if isinstance(a, list):                # answers in turn, the last one kept (a state changing)
                        a = a.pop(0) if len(a) > 1 else a[0]
                    self._send(c, a + b"cmd: ")

    def close(self):
        self.srv.close()


# Initialized (2026-12-16 10:38; serials left out: this repository is public): ICL as it answered duettat probe.
STATUS_XML = (b'<?xml version="1.0" encoding="UTF-8"?>\n<instrument uid="34" version="1.0" acqStatus="Idle" '
              b'lastHdwInitResult="Success">\n    <ex_monochromator uid="2" position="350"/>\n'
              b'    <ex_polarizer uid="5" position="Open"/>\n    <em_polarizer_1 uid="6" position="Open"/>\n'
              b'    <ex_filterwheel uid="8" position="Open"/>\n    <em_filterwheel_1 uid="9" position="Open"/>\n'
              b'    <ex_bandwidth uid="11" position="5"/>\n    <em_bandwidth_1 uid="12" position="1"/>\n'
              b'    <abs uid="29" position="0"/>\n    <ref uid="28" position="0"/>\n    <aux uid="30" position="0"/>\n'
              b'    <ex_shutter uid="14" position="Closed"/>\n    <em_shutter_1 uid="15" position="Closed"/>\n'
              b'    <ex_lamp uid="1" position="On" timeout="0" door="Closed"/>\n'
              b'    <lmb uid="31" currentStatus="0x0" currentPoint="1" currentSet="0" currentRepeat="0"/>\n'
              b'    <sample_plate uid="22" serial_number="x-SS" plate_type="1"/>\n'
              b'    <sample_lid uid="23" lidState="Closed"/>\n    <ccd uid="27" temperature="5.09"/>\n</instrument>\n')
CONFIG_XML = (b'<?xml version="1.0" encoding="UTF-8"?>\n<instrument uid="34" version="1.0" acqStatus="Idle" '
              b'lastHdwInitResult="Success">\n'
              b'    <ex_monochromator uid="2" low_limit="-500" high_limit="1600" grating="true" resolution="0.1"/>\n'
              b'    <em_monochormator_1 uid="3" low_limit="222.602" high_limit="1120.83" grating="false"/>\n'
              b'    <ex_filterwheel uid="8" position_list="Closed,410LP,525LP,Closed,Open"/>\n'
              b'    <ex_lamp uid="1" serial_number="LampDescripton               " total_on_hours="235.9" '
              b'max_hours="10000" start_count="103"/>\n'
              b'    <ccd uid="27" info="x" coefficients="1120.83,-0.328743,-5.87034e-05,2.41194e-09,0" '
              b'firmware_version="Elite Ver 3.005.4  DFLTE"/>\n</instrument>\n')
READY = {**OFFLINE,
         "inst_isConnected": b"\r\n1\r\n0\r\n", "inst_getHdwInitState": b"\r\n2\r\n0\r\n",
         "inst_getInstState": b"\r\nIdle\r\n0\r\n",
         "inst_status": b"\r\n" + STATUS_XML + b"\r\n0\r\n",
         "inst_configuration": b"\r\n" + CONFIG_XML + b"\r\n0\r\n",
         "inst_getErrorLog": b"\r\n0\r\n", "lmb_lampStatus": b"\r\n1\r\n0\r\n0\r\n",
         "get inst_osXovers[0]": b"\r\n700\r\n0\r\n", "get inst_osXovers[1]": b"\r\n440\r\n0\r\n",
         "get node_version": b"\r\n1.0.0.0 - Built Apr 21 2023-13:54:32\r\n0\r\n"}
INITIALIZING = {**OFFLINE, "inst_getInstState": b"\r\nInitializing\r\n0\r\n",
                "inst_status": b"\r\n\r\n[E]: Error Inst Event/Command Not Handled\r\n-127\r\n"}
