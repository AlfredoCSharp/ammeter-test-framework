import logging
import os
import random
import socket
import threading
import time
from abc import ABC, abstractmethod
from typing import Optional

NotImplementedErrorMsg = "Subclasses must implement this property."

# Sent back when the server receives a command it does not understand.
# (The original server sent nothing and kept the socket open, so a client
#  with a typo in its command would block forever on recv().)
UNKNOWN_COMMAND_RESPONSE = b"ERROR: unknown command"

logger = logging.getLogger(__name__)


class AmmeterEmulatorBase(ABC):
    def __init__(self, port: int, host: str = "localhost"):
        self.host = host
        self.port = port
        random.seed(time.time())  # Seed the random number generator for each instance

        self.ready = threading.Event()        # set once the socket is listening (or failed to)
        self.startup_error: Optional[BaseException] = None
        self._stop_event = threading.Event()

    # ------------------------------------------------------------------ server
    def start_server(self):
        """
        Starts the server to listen for client requests.
        The server runs until stop() is called, handling one client request at a time.
        A failure while handling one client never brings the whole server down.
        """
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            if os.name != "nt":
                # Allows quick restarts between runs (TIME_WAIT). On Windows
                # SO_REUSEADDR means "steal the port", so it is not used there.
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind((self.host, self.port))
            s.listen()
            s.settimeout(0.2)  # lets the accept loop notice stop()
            self.port = s.getsockname()[1]  # resolves port 0 -> real ephemeral port
        except OSError as exc:
            self.startup_error = exc
            self.ready.set()
            logger.error("%s failed to start on port %s: %s", self.__class__.__name__, self.port, exc)
            raise

        with s:
            logger.info("%s is running on port %s", self.__class__.__name__, self.port)
            self.ready.set()
            while not self._stop_event.is_set():
                try:
                    conn, addr = s.accept()
                except socket.timeout:
                    continue
                except OSError:
                    break
                try:
                    with conn:
                        conn.settimeout(5.0)
                        logger.debug("Connected by %s", addr)
                        data = conn.recv(1024)
                        response = self.handle_request(data)
                        if response is not None:
                            conn.sendall(response)
                except Exception:  # one bad client must not kill the emulator
                    logger.exception("%s: error while handling a request", self.__class__.__name__)

    def stop(self):
        self._stop_event.set()

    def handle_request(self, data: bytes) -> Optional[bytes]:
        """
        Maps a raw request to a raw response. Returning None closes the
        connection without a reply. Overridable hook (used by fault injection).
        """
        if data.strip() == self.get_current_command:
            # Call the specific measure_current() method defined in subclasses
            current = self.measure_current()
            return str(current).encode("utf-8")
        logger.warning("%s: unknown command %r", self.__class__.__name__, data)
        return UNKNOWN_COMMAND_RESPONSE

    # --------------------------------------------------------- device-specific
    @property
    @abstractmethod
    def get_current_command(self) -> bytes:
        """
        This property must be implemented by each subclass to provide the specific
        command to get the current measurement.
        """
        raise NotImplementedError(NotImplementedErrorMsg)

    @abstractmethod
    def measure_current(self) -> float:
        """
        This method must be implemented by each subclass to provide the specific
        logic for current measurement.
        """
        raise NotImplementedError(NotImplementedErrorMsg)
