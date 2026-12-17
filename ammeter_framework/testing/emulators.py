"""
Starting/stopping the provided emulators in background threads.

EMULATOR_CLASSES is the single place that maps an ammeter name to its
emulator class: adding a new ammeter type = one emulator class + one line
here + one block in config.yaml.
"""
import logging
import socket
import threading
from typing import Dict, Optional, Type

from ammeter_framework.simulation.faults import FaultInjector
from Ammeters.base_ammeter import AmmeterEmulatorBase
from Ammeters.Circutor_Ammeter import CircutorAmmeter
from Ammeters.Entes_Ammeter import EntesAmmeter
from Ammeters.Greenlee_Ammeter import GreenleeAmmeter

logger = logging.getLogger(__name__)

EMULATOR_CLASSES: Dict[str, Type[AmmeterEmulatorBase]] = {
    "greenlee": GreenleeAmmeter,
    "entes": EntesAmmeter,
    "circutor": CircutorAmmeter,
}


class EmulatorStartupError(RuntimeError):
    pass


def port_is_listening(host: str, port: int, timeout: float = 0.3) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(timeout)
        return s.connect_ex((host, port)) == 0


class EmulatorManager:
    def __init__(self, host: str = "localhost", startup_timeout_s: float = 5.0):
        self.host = host
        self.startup_timeout_s = startup_timeout_s
        self.emulators: Dict[str, AmmeterEmulatorBase] = {}
        self.injectors: Dict[str, FaultInjector] = {}

    def start(self, name: str, port: int, injector: Optional[FaultInjector] = None) -> int:
        """Start emulator `name` on `port` (0 = any free port). Returns the real port."""
        if name in self.emulators:
            return self.emulators[name].port
        if name not in EMULATOR_CLASSES:
            raise EmulatorStartupError(f"No emulator registered for '{name}'. "
                                       f"Known: {sorted(EMULATOR_CLASSES)}")
        if port and port_is_listening(self.host, port):
            raise EmulatorStartupError(
                f"Port {port} is already in use (is main.py or another run still active?)")

        emulator = EMULATOR_CLASSES[name](port, host=self.host)
        if injector is not None:
            injector.attach(emulator)
            self.injectors[name] = injector
        threading.Thread(target=self._serve, args=(emulator,), name=f"emulator-{name}", daemon=True).start()
        if not emulator.ready.wait(self.startup_timeout_s):
            raise EmulatorStartupError(f"{name} did not start within {self.startup_timeout_s}s")
        if emulator.startup_error:
            raise EmulatorStartupError(f"{name} failed to start: {emulator.startup_error}")
        self.emulators[name] = emulator
        return emulator.port

    @staticmethod
    def _serve(emulator: AmmeterEmulatorBase) -> None:
        try:
            emulator.start_server()
        except OSError:
            pass  # recorded in emulator.startup_error

    def stop_all(self) -> None:
        for emulator in self.emulators.values():
            emulator.stop()
        self.emulators.clear()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.stop_all()
