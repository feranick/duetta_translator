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
                    self._send(c, self.answers.get(cmd, UNKNOWN) + b"cmd: ")

    def close(self):
        self.srv.close()
