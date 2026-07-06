from __future__ import annotations

import hashlib
import ipaddress
import json
import platform
import re
import socket
import subprocess
import time
import urllib.error
import urllib.request

from .constants import DISCOVERY_MAGIC, DISCOVERY_PORT, FRAME_FORMAT, HEIGHT, HTTP_PORT, WIDTH
from .config import default_device


def _directed_broadcasts_from_interfaces(interfaces: list[tuple[str, int]]) -> list[str]:
    broadcasts: list[str] = []
    seen: set[str] = set()
    for ip, prefix_length in interfaces:
        try:
            interface = ipaddress.ip_interface(f"{ip}/{prefix_length}")
        except ValueError:
            continue
        network = interface.network
        address = interface.ip
        if address.is_loopback or address.is_link_local or address.is_multicast or network.num_addresses <= 2:
            continue
        broadcast = str(network.broadcast_address)
        if broadcast not in seen:
            seen.add(broadcast)
            broadcasts.append(broadcast)
    return broadcasts


def _interfaces_from_powershell() -> list[tuple[str, int]]:
    command = (
        "Get-NetIPAddress -AddressFamily IPv4 | "
        "Where-Object { $_.IPAddress -ne '127.0.0.1' -and $_.IPAddress -notlike '169.254.*' } | "
        "Select-Object IPAddress,PrefixLength | ConvertTo-Json -Compress"
    )
    try:
        result = _run_hidden(
            ["powershell", "-NoProfile", "-Command", command],
            capture_output=True,
            text=True,
            timeout=2.0,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    if result.returncode != 0 or not result.stdout.strip():
        return []
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError:
        return []
    rows = payload if isinstance(payload, list) else [payload]
    interfaces: list[tuple[str, int]] = []
    for row in rows:
        try:
            interfaces.append((str(row["IPAddress"]), int(row["PrefixLength"])))
        except (KeyError, TypeError, ValueError):
            continue
    return interfaces


def _interfaces_from_ipconfig() -> list[tuple[str, int]]:
    try:
        result = _run_hidden(["ipconfig"], capture_output=True, text=True, timeout=2.0, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return []
    interfaces: list[tuple[str, int]] = []
    pending_ip: str | None = None
    for raw_line in result.stdout.splitlines():
        line = raw_line.strip()
        if ":" not in line:
            continue
        label, value = line.rsplit(":", 1)
        value = value.strip().split("(", 1)[0].strip()
        if "IPv4" in label:
            pending_ip = value
        elif pending_ip and ("Subnet Mask" in label or "子网掩码" in label):
            try:
                prefix_length = ipaddress.IPv4Network(f"0.0.0.0/{value}").prefixlen
            except ValueError:
                pending_ip = None
                continue
            interfaces.append((pending_ip, prefix_length))
            pending_ip = None
    return interfaces


def _fallback_interfaces() -> list[tuple[str, int]]:
    interfaces: list[tuple[str, int]] = []
    try:
        infos = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET, socket.SOCK_DGRAM)
    except socket.gaierror:
        return interfaces
    for info in infos:
        ip = info[4][0]
        try:
            address = ipaddress.ip_address(ip)
        except ValueError:
            continue
        if address.is_private and not address.is_loopback and not address.is_link_local:
            interfaces.append((ip, 24))
    return interfaces


def directed_broadcast_addresses() -> list[str]:
    interfaces: list[tuple[str, int]] = []
    if platform.system().lower() == "windows":
        interfaces = _interfaces_from_powershell() or _interfaces_from_ipconfig()
    if not interfaces:
        interfaces = _fallback_interfaces()
    return _directed_broadcasts_from_interfaces(interfaces)


def discovery_targets() -> list[tuple[str, int]]:
    targets: list[tuple[str, int]] = [("255.255.255.255", DISCOVERY_PORT)]
    seen = {targets[0][0]}
    for broadcast in directed_broadcast_addresses():
        if broadcast not in seen:
            seen.add(broadcast)
            targets.append((broadcast, DISCOVERY_PORT))
    return targets


def _append_discovered_device(devices: list[dict], seen: set[tuple[str, int, str]], payload: dict, host: str) -> None:
    if payload.get("type") != "epaper-server":
        return
    payload["host"] = host
    key = (host, int(payload.get("http", HTTP_PORT)), str(payload.get("device_id", "")))
    if key not in seen:
        seen.add(key)
        devices.append(payload)


def _arp_candidate_hosts() -> list[str]:
    try:
        result = _run_hidden(["arp", "-a"], capture_output=True, text=True, timeout=2.0, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return []
    hosts: list[str] = []
    seen: set[str] = set()
    for match in re.finditer(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", result.stdout):
        host = match.group(0)
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            continue
        if (
            not address.is_private
            or address.is_loopback
            or address.is_link_local
            or address.is_multicast
            or host.endswith(".255")
            or host in seen
        ):
            continue
        seen.add(host)
        hosts.append(host)
    return hosts


def _run_hidden(args: list[str], **kwargs) -> subprocess.CompletedProcess:
    """Run helper commands without flashing a console window on Windows."""
    if platform.system().lower() == "windows":
        kwargs.setdefault("creationflags", getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000))
        try:
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startupinfo.wShowWindow = 0
            kwargs.setdefault("startupinfo", startupinfo)
        except AttributeError:
            pass
    return subprocess.run(args, **kwargs)


def _http_info_discovery(timeout: float, devices: list[dict], seen: set[tuple[str, int, str]]) -> None:
    deadline = time.time() + timeout
    for host in _arp_candidate_hosts():
        if time.time() >= deadline:
            break
        try:
            _, payload = request_json("GET", host, "/api/v1/info", timeout=0.35)
        except (OSError, TimeoutError, urllib.error.URLError, json.JSONDecodeError):
            continue
        _append_discovered_device(devices, seen, payload, host)


def discover(timeout: float = 2.0) -> list[dict]:
    devices: list[dict] = []
    seen: set[tuple[str, int, str]] = set()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.settimeout(0.25)
        for target in discovery_targets():
            try:
                sock.sendto(DISCOVERY_MAGIC, target)
            except OSError:
                continue
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                data, addr = sock.recvfrom(2048)
            except socket.timeout:
                continue
            try:
                payload = json.loads(data.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                continue
            _append_discovered_device(devices, seen, payload, addr[0])
    if not devices:
        _http_info_discovery(timeout, devices, seen)
    return devices


def select_device(host: str | None, device: str | None, timeout: float = 2.0) -> dict:
    if host:
        return {"host": host, "http": HTTP_PORT}
    devices = discover(timeout)
    selector = device or default_device()
    if selector:
        matches = [d for d in devices if selector in (d.get("device_id"), d.get("device_name"))]
        if len(matches) == 1:
            return matches[0]
        if not matches:
            raise RuntimeError(f"default/requested device {selector!r} is not online; online devices: {format_devices(devices)}")
        raise RuntimeError(f"device selector {selector!r} matched multiple devices: {format_devices(matches)}")
    if len(devices) == 1:
        return devices[0]
    if not devices:
        raise RuntimeError("no e-paper device discovered; use --host to specify the ESP32-S3-Zero IP")
    raise RuntimeError(f"multiple devices discovered; use --host or --device: {format_devices(devices)}")


def format_devices(devices: list[dict]) -> str:
    if not devices:
        return "(none)"
    return "; ".join(
        f"{d.get('device_name', '?')} {d.get('device_id', '?')} at {d.get('host')}:{d.get('http', HTTP_PORT)} busy={d.get('busy')}"
        for d in devices
    )


def request_json(method: str, host: str, path: str, token: str | None = None, body: bytes | None = None, headers: dict | None = None, port: int = HTTP_PORT, timeout: float = 20.0) -> tuple[int, dict]:
    url = f"http://{host}:{port}{path}"
    req_headers = headers.copy() if headers else {}
    if token:
        req_headers["X-Epaper-Token"] = token
    request = urllib.request.Request(url, data=body, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = response.read()
            return response.status, json.loads(data.decode("utf-8") or "{}")
    except urllib.error.HTTPError as exc:
        data = exc.read()
        try:
            payload = json.loads(data.decode("utf-8") or "{}")
        except json.JSONDecodeError:
            payload = {"error_message": data.decode("utf-8", errors="replace")}
        return exc.code, payload


def status(host: str, port: int = HTTP_PORT) -> dict:
    return request_json("GET", host, "/api/v1/status", port=port)[1]


def post_display(host: str, frame: bytes, token: str, port: int = HTTP_PORT) -> tuple[int, dict]:
    headers = {
        "Content-Type": "application/octet-stream",
        "X-Epaper-Width": str(WIDTH),
        "X-Epaper-Height": str(HEIGHT),
        "X-Epaper-Format": FRAME_FORMAT,
        "X-Epaper-Sha256": hashlib.sha256(frame).hexdigest(),
    }
    return request_json("POST", host, "/api/v1/display", token=token, body=frame, headers=headers, port=port, timeout=60.0)


def post_simple(host: str, path: str, token: str, body: bytes | None = None, port: int = HTTP_PORT) -> tuple[int, dict]:
    return request_json("POST", host, path, token=token, body=body or b"", headers={"Content-Type": "text/plain"}, port=port)


def wait_until_done(host: str, port: int = HTTP_PORT, interval: float = 2.0, timeout: float = 240.0) -> dict:
    deadline = time.time() + timeout
    last: dict = {}
    while time.time() < deadline:
        last = status(host, port)
        state = last.get("state")
        print(f"state={state} job_id={last.get('job_id')} progress={last.get('progress')}")
        if state in {"done", "error", "idle"}:
            return last
        time.sleep(interval)
    raise TimeoutError(f"timed out waiting for refresh; last status: {last}")
