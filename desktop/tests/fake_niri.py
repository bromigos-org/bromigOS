"""A stand-in niri for the `apps` theme-set hook's tests: the one `niri msg` call the hook
makes, and a niri IPC socket that answers it. It refuses what real niri refuses.

Where its shape comes from: niri-ipc 25.11.0, the crate niri's own `niri msg` is built on
(https://static.crates.io/crates/niri-ipc/niri-ipc-25.11.0.crate, sha256
12bd9eb4e437f5282ce853cf66837658379cb537b4b6bae687da59246005329a, read 2026-12-11):

- src/socket.rs:12, `SOCKET_PATH_ENV = "NIRI_SOCKET"`; src/socket.rs:28-31, with it unset
  the client fails with "NIRI_SOCKET is not set, are you running this within niri?";
  src/socket.rs:40, it connects with `UnixStream::connect`, so a socket file nobody
  listens on fails too.
- src/lib.rs:26-28, one JSON `Request` per line on the socket, one JSON `Reply` line back;
  src/lib.rs:130, `Reply = Result<Response, String>`, and src/lib.rs:137 `Handled`, so serde
  writes `{"Ok":"Handled"}` or `{"Err":"..."}`.
- src/lib.rs:186-190 and 914-918, `Action` derives clap's `Parser`; its variant
  `LoadConfigFile {}` is the kebab-case subcommand `load-config-file` ("Reload the config
  file"), and goes on the socket as `Request::Action(Action::LoadConfigFile {})`, which serde
  writes `{"Action":{"LoadConfigFile":{}}}`.
- Any other subcommand is a clap usage error: clap 4 exits 2 for those
  (clap::error::Error::exit, https://docs.rs/clap/4.5.48/clap/error/struct.Error.html).

Unverified: niri's own exit status and messages for a failed connection or an `Err` reply
(niri's binary is not on crates.io and not installable here); this exits 1 for both, as a
Rust main returning an error does.

    python3 fake_niri.py ARGS...     (installed as `niri`; FAKE_NIRI_RAN records each argv)
"""
import json
import os
import socket
import sys
import threading

ARGV = ["msg", "action", "load-config-file"]
REQUEST = {"Action": {"LoadConfigFile": {}}}


def main(argv):
    ran = os.environ.get("FAKE_NIRI_RAN")
    if ran:
        with open(ran, "a") as f:
            f.write(" ".join(argv) + "\n")
    if argv != ARGV:
        print(f"error: unrecognized arguments '{' '.join(argv)}' (this stand-in serves only "
              f"'{' '.join(ARGV)}')", file=sys.stderr)
        return 2
    path = os.environ.get("NIRI_SOCKET")
    if not path:
        print("Error: NIRI_SOCKET is not set, are you running this within niri?", file=sys.stderr)
        return 1
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        s.connect(path)
        s.sendall((json.dumps(REQUEST, separators=(",", ":")) + "\n").encode())
        line = s.makefile("r").readline()
    except OSError as e:
        print(f"Error: error connecting to the niri socket: {e}", file=sys.stderr)
        return 1
    finally:
        s.close()
    reply = json.loads(line)
    if reply == {"Ok": "Handled"}:
        return 0
    print(f"Error: niri returned an error: {reply.get('Err')}", file=sys.stderr)
    return 1


class FakeNiriSocket:
    """niri's IPC socket at `path`: reads one request per connection, keeps it in
    `requests`, and replies `{"Ok":"Handled"}` to a load-config-file action, else an `Err`."""

    def __init__(self, path):
        self.requests = []
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.bind(path)
        self.sock.listen(4)
        self.thread = threading.Thread(target=self.serve, daemon=True)
        self.thread.start()

    def serve(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            with conn:
                line = conn.makefile("r").readline()
                try:
                    request = json.loads(line)
                except ValueError:
                    request = line
                self.requests.append(request)
                if request == REQUEST:
                    reply = {"Ok": "Handled"}
                else:
                    reply = {"Err": f"error parsing request: {line.strip()}"}
                conn.sendall((json.dumps(reply) + "\n").encode())

    def close(self):
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.sock.close()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
