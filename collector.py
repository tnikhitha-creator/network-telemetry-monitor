"""Probe a host: ping latency/loss, TCP connect time, DNS lookup time."""
import re
import socket
import subprocess
import time


def parse_ping(output: str) -> dict:
    """Pull average latency (ms) and packet loss (%) out of `ping` output."""
    loss = re.search(r"([\d.]+)% packet loss", output)
    rtt = re.search(r"= [\d.]+/([\d.]+)/", output)
    return {
        "loss_pct": float(loss.group(1)) if loss else 100.0,
        "latency_ms": float(rtt.group(1)) if rtt else None,
    }


def ping(host: str, count: int = 4) -> dict:
    out = subprocess.run(
        ["ping", "-c", str(count), host], capture_output=True, text=True
    ).stdout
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


def probe(host: str) -> dict:
    result = {"ts": time.time(), "host": host}
    result.update(ping(host))
    result["tcp_ms"] = tcp_connect_ms(host)
    result["dns_ms"] = dns_ms(host)
    return result
