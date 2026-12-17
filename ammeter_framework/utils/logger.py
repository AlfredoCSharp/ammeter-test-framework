import logging
import os
from datetime import datetime
from typing import Optional

_FORMAT = "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"


class TestLogger:
    """
    Per-test logger writing to results/logs/<timestamp>_<test_name>.log and
    to the console.

    Fix vs. the original: the log file path was computed but no handler was
    ever attached, so nothing was written anywhere (and the level defaulted to
    WARNING, hiding info messages).
    """
    __test__ = False  # not a pytest test class, despite the name

    def __init__(self, test_name: str, log_dir: str = "results/logs",
                 console_level: int = logging.INFO):
        self._test_name = test_name
        self._log_dir = log_dir
        self._console_level = console_level
        self.log_file: Optional[str] = None
        self.logger = self._setup_logger()

    def _setup_logger(self) -> logging.Logger:
        os.makedirs(self._log_dir, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.log_file = os.path.join(self._log_dir, f"{timestamp}_{self._test_name}.log")

        logger = logging.getLogger(f"test_{self._test_name}")
        logger.setLevel(logging.DEBUG)
        logger.propagate = False
        for handler in list(logger.handlers):  # avoid duplicate handlers on re-creation
            handler.close()
            logger.removeHandler(handler)

        file_handler = logging.FileHandler(self.log_file, encoding="utf-8")
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(logging.Formatter(_FORMAT))
        logger.addHandler(file_handler)

        console = logging.StreamHandler()
        console.setLevel(self._console_level)
        console.setFormatter(logging.Formatter("%(levelname)s: %(message)s"))
        logger.addHandler(console)
        return logger

    def close(self) -> None:
        for handler in list(self.logger.handlers):
            handler.close()
            self.logger.removeHandler(handler)

    def info(self, message: str):
        self.logger.info(message)

    def error(self, message: str):
        self.logger.error(message)

    def debug(self, message: str):
        self.logger.debug(message)

    def warning(self, message: str):
        self.logger.warning(message)
