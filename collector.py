"""Probe a host: ping latency/loss, TCP connect time, DNS lookup time."""
import re
import socket
import subprocess
import sys
import time

PING_DEADLINE_S = 10    # give up on the whole ping after this many seconds
SLEEP_TOLERANCE_S = 2   # wall-clock vs monotonic drift that means "the machine slept"


def parse_ping(output: str) -> dict:
    """Pull average latency (ms) and packet loss (%) out of `ping` output."""
    loss = re.search(r"([\d.]+)% packet loss", output)
    rtt = re.search(r"= [\d.]+/([\d.]+)/", output)
    return {
        "loss_pct": float(loss.group(1)) if loss else 100.0,
        "latency_ms": float(rtt.group(1)) if rtt else None,
    }


def ping_command(host: str, count: int = 4, platform: str = sys.platform) -> list:
    """Bound the run time so a reply that arrives after a laptop sleep cannot
    be recorded as a multi-minute round trip. The flag differs by OS:
    macOS `-t` is a timeout in seconds, Linux `-t` is TTL, so Linux uses `-w`."""
    flag = "-t" if platform == "darwin" else "-w"
    return ["ping", "-c", str(count), flag, str(PING_DEADLINE_S), host]


def ping(host: str, count: int = 4) -> dict:
    try:
        out = subprocess.run(ping_command(host, count), capture_output=True,
                             text=True, timeout=PING_DEADLINE_S + 5).stdout
    except subprocess.TimeoutExpired:
        out = ""
    return parse_ping(out)


def tcp_connect_ms(host: str, port: int = 443, timeout: float = 3.0):
    start = time.perf_counter()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return (time.perf_counter() - start) * 1000
    except OSError:
        return None


def dns_ms(host: str):
    start = time.perf_counter()
    try:
        socket.getaddrinfo(host, None)
        return (time.perf_counter() - start) * 1000
    except socket.gaierror:
        return None


def slept(wall_elapsed: float, mono_elapsed: float) -> bool:
    """time.monotonic() stops while the machine is asleep (macOS and Linux);
    time.time() does not. A gap between them means the probe spanned a sleep
    and its timings are meaningless."""
    return wall_elapsed - mono_elapsed > SLEEP_TOLERANCE_S


def probe(host: str) -> dict:
    wall0, mono0 = time.time(), time.monotonic()
    result = {"ts": wall0, "host": host}
    result.update(ping(host))
    result["tcp_ms"] = tcp_connect_ms(host)
    result["dns_ms"] = dns_ms(host)
    result["valid"] = not slept(time.time() - wall0, time.monotonic() - mono0)
    return result
