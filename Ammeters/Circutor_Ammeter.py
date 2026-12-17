import logging

from ammeter_framework.utils.Utils import generate_random_float
from Ammeters.base_ammeter import AmmeterEmulatorBase

logger = logging.getLogger(__name__)


class CircutorAmmeter(AmmeterEmulatorBase):
    @property
    def get_current_command(self) -> bytes:
        # Define the command to get the current from CIRCUTOR
        return b'MEASURE_CIRCUTOR -get_measurement'  # was '... -current', which contradicted the README/spec

    def measure_current(self) -> float:
        num_samples = 10
        time_step = generate_random_float(0.001, 0.01)  # Time step (0.001s - 0.01s)
        voltages = [generate_random_float(0.1, 1.0) for _ in range(num_samples)]  # Voltage values

        logger.debug(f"CIRCUTOR Ammeter - Voltages: {voltages}, Time Step: {time_step}s")
        current = sum(v * time_step for v in voltages)
        logger.debug(f"Current: {current}A")
        return current
