"""
Fake TESmart switch that speaks the Hex protocol over TCP.

It answers just enough of the protocol for the integration to set up and
switch inputs. Run it on its own to point a development instance at it:

    python3 tools/fake_switch.py --port 5000 --inputs 16

In the devcontainer, use `scripts/fake_switch` from the host instead, and add
the integration with IP address 127.0.0.1 and port 5000.
"""

import argparse
import logging
import socketserver
import threading
from typing import Self, override

LOGGER = logging.getLogger(__name__)

FRAME_SIZE = 6
FRAME_HEADER = (0xAA, 0xBB, 0x03)
FRAME_FOOTER = 0xEE

CMD_SWITCH_VIDEO = 0x01
CMD_QUERY_ACTIVE_INPUT = 0x10
CMD_CURRENT_ACTIVE_INPUT = 0x11

# Settings the device accepts without replying
SETTING_NAMES = {
    0x02: "buzzer enabled",
    0x03: "LED timeout (seconds)",
    0x81: "input auto-detection",
}


class FakeSwitch(socketserver.ThreadingTCPServer):
    """In-memory switch with a fixed number of inputs."""

    allow_reuse_address = True
    daemon_threads = True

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
                LOGGER.debug("Ignoring switch to missing input %d", value)
                return None
            self.selected = value
            LOGGER.info("Switched to input %d", value)
        elif command == CMD_QUERY_ACTIVE_INPUT:
            LOGGER.debug("Reporting input %d", self.selected)
        else:
            name = SETTING_NAMES.get(command, f"unknown command 0x{command:02x}")
            LOGGER.info("Set %s: %d", name, value)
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


class _Handler(socketserver.BaseRequestHandler):
    """Handles one client connection, which may send several frames."""

    # Narrows the base class's BaseServer; this handler only serves FakeSwitch
    server: FakeSwitch  # pyrefly: ignore[bad-override-mutable-attribute]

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


def main() -> None:
    """Run the fake switch in the foreground."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=5000)
    parser.add_argument(
        "--inputs", type=int, default=16, choices=range(1, 17), metavar="1-16"
    )
    parser.add_argument(
        "--verbose", action="store_true", help="Also log input status queries"
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(message)s",
    )
    with FakeSwitch(args.host, args.port, args.inputs) as switch:
        LOGGER.info(
            "Fake %dx1 switch listening on %s:%d", args.inputs, args.host, switch.port
        )
        switch.serve_forever()


if __name__ == "__main__":
    main()
