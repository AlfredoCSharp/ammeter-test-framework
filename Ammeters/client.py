from socket import socket, AF_INET, SOCK_STREAM
from typing import Optional


def request_current_from_ammeter(port: int, command: bytes, host: str = "localhost",
                                 timeout: float = 5.0) -> Optional[float]:
    """
    Sends `command` to the ammeter on `port` and returns the current in amperes,
    or None if no valid measurement came back.

    Fixes vs. the original: a timeout (the original could block forever),
    and the value is returned instead of only being printed.
    """
    with socket(AF_INET, SOCK_STREAM) as s:
        s.settimeout(timeout)
        s.connect((host, port))
        s.sendall(command)
        data = s.recv(1024)
        if not data:
            print("No data received.")
            return None
        text = data.decode("utf-8", errors="replace")
        try:
            value = float(text)
        except ValueError:
            print(f"Invalid response from port {port}: {text!r}")
            return None
        print(f"Received current measurement from port {port}: {value} A")
        return value
