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
}
UNKNOWN = b"\r\nError: Unknown command\r\n-1\r\n"           # icl.exe's words; the code is a guess (not seen yet)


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
