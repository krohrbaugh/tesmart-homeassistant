"""
Fake TESmart switch that speaks the Hex protocol over TCP.

It answers just enough of the protocol for the integration to set up and
switch inputs. Run it on its own to point a development instance at it:

    python3 tools/fake_switch.py --port 5000 --inputs 16
"""

import argparse
import logging
import socketserver
import threading
from typing import ClassVar, Self, override

LOGGER = logging.getLogger(__name__)

FRAME_SIZE = 6
FRAME_HEADER = (0xAA, 0xBB, 0x03)
FRAME_FOOTER = 0xEE

CMD_SWITCH_VIDEO = 0x01
CMD_QUERY_ACTIVE_INPUT = 0x10
CMD_CURRENT_ACTIVE_INPUT = 0x11


class _Handler(socketserver.BaseRequestHandler):
    """Handles one client connection, which may send several frames."""

    server: FakeSwitch

    @override
    def handle(self) -> None:
        buffer = b""
        while chunk := self.request.recv(FRAME_SIZE):
            buffer += chunk
            while len(buffer) >= FRAME_SIZE:
                frame, buffer = buffer[:FRAME_SIZE], buffer[FRAME_SIZE:]
                reply = self.server.respond(frame)
                if reply is not None:
                    self.request.sendall(reply)


class FakeSwitch(socketserver.ThreadingTCPServer):
    """In-memory switch with a fixed number of inputs."""

    allow_reuse_address: ClassVar[bool] = True
    daemon_threads: ClassVar[bool] = True

    def __init__(
        self, host: str = "127.0.0.1", port: int = 0, inputs: int = 16
    ) -> None:
        """Bind to `host` and `port`; port 0 picks a free one."""
        super().__init__((host, port), _Handler)
        self.inputs = inputs
        self.selected = 1
        self._thread: threading.Thread | None = None

    @property
    def port(self) -> int:
        """Port the switch listens on."""
        return self.server_address[1]

    def respond(self, frame: bytes) -> bytes | None:
        """Apply a request frame and return the reply frame, if the device sends one."""
        if tuple(frame[:3]) != FRAME_HEADER or frame[5] != FRAME_FOOTER:
            LOGGER.warning("Ignoring malformed frame: %s", frame.hex())
            return None

        command, value = frame[3], frame[4]
        if command == CMD_SWITCH_VIDEO:
            # Real devices stay silent when asked for an input they don't have.
            if not 1 <= value <= self.inputs:
                return None
            self.selected = value
        elif command != CMD_QUERY_ACTIVE_INPUT:
            # Buzzer, LED timeout and input detection settings: no reply.
            return None

        return bytes(
            (*FRAME_HEADER, CMD_CURRENT_ACTIVE_INPUT, self.selected - 1, FRAME_FOOTER)
        )

    def start(self) -> Self:
        """Serve in a background thread."""
        self._thread = threading.Thread(target=self.serve_forever, daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        """Stop serving and close the socket."""
        self.shutdown()
        self.server_close()


def main() -> None:
    """Run the fake switch in the foreground."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=5000)
    parser.add_argument("--inputs", type=int, default=16)
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO)
    with FakeSwitch(args.host, args.port, args.inputs) as switch:
        LOGGER.info(
            "Fake %dx1 switch listening on %s:%d", args.inputs, args.host, switch.port
        )
        switch.serve_forever()


if __name__ == "__main__":
    main()
