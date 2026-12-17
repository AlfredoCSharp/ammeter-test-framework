import threading

from Ammeters.Circutor_Ammeter import CircutorAmmeter
from Ammeters.client import request_current_from_ammeter
from Ammeters.Entes_Ammeter import EntesAmmeter
from Ammeters.Greenlee_Ammeter import GreenleeAmmeter

# Ports and commands as documented in README.md / config/config.yaml.
# Original bugs fixed here (see docs/DESIGN.md -> "Fixes to the provided code"):
#   1. Emulators were started on 5001/5002/5003 instead of 5000/5001/5002.
#   2. Requests sent b'MEASURE_GREENLEE' etc. - the emulators only answer the
#      full command (b'MEASURE_GREENLEE -get_measurement'), and on any other
#      input they sent nothing, so the client hung forever.
#   3. A fixed sleep(5) was used to wait for start-up; now each emulator
#      signals readiness via an Event.
AMMETERS = [
    (GreenleeAmmeter, 5000, b"MEASURE_GREENLEE -get_measurement"),
    (EntesAmmeter, 5001, b"MEASURE_ENTES -get_data"),
    (CircutorAmmeter, 5002, b"MEASURE_CIRCUTOR -get_measurement"),
]


if __name__ == "__main__":
    emulators = []
    for cls, port, _ in AMMETERS:
        emulator = cls(port)
        # Start each ammeter in a separate thread
        threading.Thread(target=emulator.start_server, daemon=True).start()
        emulators.append(emulator)

    for emulator in emulators:
        emulator.ready.wait(timeout=5)
        if emulator.startup_error:
            raise SystemExit(f"{type(emulator).__name__} could not start: {emulator.startup_error}")

    for _cls, port, command in AMMETERS:
        request_current_from_ammeter(port, command)

    for emulator in emulators:
        emulator.stop()
