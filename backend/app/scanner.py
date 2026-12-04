"""
Live Network Scanner Module.

Responsible use notice:
This module is designed strictly for scanning networks to which the user is
authorized and currently connected. It uses non-destructive host discovery
(ICMP ping, OS ARP cache, and rate-limited TCP connect probes).
"""

from __future__ import annotations

import asyncio
import ipaddress
import platform
import re
import socket
import subprocess
import time
import uuid
from typing import Awaitable, Callable, Dict, List, Optional, Tuple

import psutil

from .models import HostNode, InterfaceInfo, PortInfo, ScanRequest, ScanResult
from .oui import lookup_vendor, normalize_mac

COMMON_SERVICES: Dict[int, str] = {
    21: "FTP",
    22: "SSH",
    23: "Telnet",
    53: "DNS",
    80: "HTTP",
    443: "HTTPS",
    445: "SMB",
    3306: "MySQL",
    3389: "RDP",
    5432: "PostgreSQL",
    8080: "HTTP-Alt",
    8443: "HTTPS-Alt",
}

LogCallback = Callable[[str, str], Awaitable[None]]


def _get_windows_gateway_and_dns() -> Tuple[Dict[str, str], List[str]]:
    """Parse ipconfig /all on Windows to extract default gateways and DNS servers."""
    gateways: Dict[str, str] = {}
    dns_servers: List[str] = []
    try:
        output = subprocess.check_output(
            ["ipconfig", "/all"], text=True, errors="ignore", timeout=5
        )
        current_ip: Optional[str] = None
        in_dns = False
        for line in output.splitlines():
            stripped = line.strip()
            if "IPv4 Address" in line or "IPv4-Adresse" in line:
                m = re.search(r"(\d+\.\d+\.\d+\.\d+)", line)
                if m:
                    current_ip = m.group(1)
                in_dns = False
            elif "Default Gateway" in line:
                m = re.search(r"(\d+\.\d+\.\d+\.\d+)", line)
                if m and current_ip:
                    gateways[current_ip] = m.group(1)
                in_dns = False
            elif "DNS Servers" in line:
                m = re.search(r"(\d+\.\d+\.\d+\.\d+)", line)
                if m and m.group(1) not in dns_servers:
                    dns_servers.append(m.group(1))
                in_dns = True
            elif in_dns and re.match(r"^\d+\.\d+\.\d+\.\d+$", stripped):
                if stripped not in dns_servers:
                    dns_servers.append(stripped)
            elif ":" in line:
                in_dns = False
    except Exception:
        pass
    return gateways, dns_servers


def _get_unix_gateway_and_dns() -> Tuple[Optional[str], List[str]]:
    """Extract default gateway and DNS servers on Linux/macOS."""
    gateway: Optional[str] = None
    dns_servers: List[str] = []
    try:
        out = subprocess.check_output(["ip", "route", "show", "default"], text=True, timeout=3)
        m = re.search(r"default via (\d+\.\d+\.\d+\.\d+)", out)
        if m:
            gateway = m.group(1)
    except Exception:
        pass
    try:
        with open("/etc/resolv.conf", "r", encoding="utf-8") as f:
            for line in f:
                if line.strip().startswith("nameserver"):
                    parts = line.split()
                    if len(parts) >= 2:
                        dns_servers.append(parts[1])
    except Exception:
        pass
    return gateway, dns_servers


def get_active_interfaces() -> List[InterfaceInfo]:
    """Return active IPv4 network interfaces with subnet, gateway, and DNS info."""
    addrs = psutil.net_if_addrs()
    stats = psutil.net_if_stats()
    is_win = platform.system().lower() == "windows"

    win_gateways: Dict[str, str] = {}
    dns_servers: List[str] = []
    unix_gw: Optional[str] = None

    if is_win:
        win_gateways, dns_servers = _get_windows_gateway_and_dns()
    else:
        unix_gw, dns_servers = _get_unix_gateway_and_dns()

    interfaces: List[InterfaceInfo] = []
    for name, addr_list in addrs.items():
        stat = stats.get(name)
        if not stat or not stat.isup:
            continue

        ipv4 = None
        netmask = None
        mac = None
        for addr in addr_list:
            if addr.family == socket.AF_INET and not addr.address.startswith("127."):
                ipv4 = addr.address
                netmask = addr.netmask or "255.255.255.0"
            elif getattr(psutil, "AF_LINK", -1) == addr.family:
                mac = normalize_mac(addr.address)

        if not ipv4 or not netmask:
            continue

        try:
            network = ipaddress.IPv4Network(f"{ipv4}/{netmask}", strict=False)
            cidr = str(network)
        except Exception:
            cidr = f"{ipv4}/24"

        gw = win_gateways.get(ipv4) if is_win else unix_gw
        interfaces.append(
            InterfaceInfo(
                name=name,
                ip_address=ipv4,
                netmask=netmask,
                cidr=cidr,
                gateway=gw,
                dns_servers=dns_servers,
                mac_address=mac,
                is_up=stat.isup,
                speed_mbps=stat.speed if stat.speed > 0 else None,
            )
        )
    return interfaces


def get_arp_table() -> Dict[str, str]:
    """Read OS ARP cache (`arp -a`) to map IP -> MAC address without raw sockets."""
    arp_map: Dict[str, str] = {}
    try:
        output = subprocess.check_output(["arp", "-a"], text=True, errors="ignore", timeout=5)
        for line in output.splitlines():
            m = re.search(
                r"(\d+\.\d+\.\d+\.\d+)\s+([0-9a-fA-F]{2}(?:[:-][0-9a-fA-F]{2}){5})",
                line,
            )
            if m:
                ip, mac = m.group(1), normalize_mac(m.group(2))
                if mac and mac != "FF:FF:FF:FF:FF:FF":
                    arp_map[ip] = mac
    except Exception:
        pass
    return arp_map


async def _ping_host(ip: str, timeout_ms: int) -> Tuple[bool, Optional[float]]:
    """Ping a single IP using OS ping command and return (is_online, latency_ms)."""
    is_win = platform.system().lower() == "windows"
    if is_win:
        cmd = ["ping", "-n", "1", "-w", str(timeout_ms), ip]
    else:
        sec = max(1, round(timeout_ms / 1000))
        cmd = ["ping", "-c", "1", "-W", str(sec), ip]

    start = time.perf_counter()
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=(timeout_ms / 1000) + 1.5)
        elapsed = round((time.perf_counter() - start) * 1000, 2)
        if proc.returncode == 0:
            text = stdout.decode(errors="ignore")
            m = re.search(r"time[=<]\s*([\d.]+)\s*ms", text, re.IGNORECASE)
            latency = float(m.group(1)) if m else elapsed
            return True, latency
    except Exception:
        pass
    return False, None


async def _scan_port(ip: str, port: int, timeout_ms: int) -> Optional[PortInfo]:
    """Attempt a non-destructive TCP connect to check if a port is open."""
    try:
        conn = asyncio.open_connection(ip, port)
        reader, writer = await asyncio.wait_for(conn, timeout=timeout_ms / 1000)
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:
            pass
        return PortInfo(
            port=port,
            protocol="tcp",
            service=COMMON_SERVICES.get(port, f"tcp/{port}"),
            state="open",
        )
    except Exception:
        return None


def _resolve_hostname(ip: str) -> Optional[str]:
    try:
        host, _, _ = socket.gethostbyaddr(ip)
        return host
    except Exception:
        return None


async def run_network_scan(
    req: ScanRequest,
    log_cb: Optional[LogCallback] = None,
) -> ScanResult:
    """
    Execute a safe, rate-limited scan of the connected network.
    """
    async def log(level: str, msg: str) -> None:
        if log_cb:
            await log_cb(level, msg)

    t0 = time.perf_counter()
    warnings: List[str] = []

    interfaces = get_active_interfaces()
    if not interfaces:
        raise RuntimeError("No active IPv4 network interface found.")

    selected = interfaces[0]
    if req.interface_name:
        for iface in interfaces:
            if iface.name == req.interface_name:
                selected = iface
                break

    target_cidr = req.cidr or selected.cidr
    network = ipaddress.IPv4Network(target_cidr, strict=False)
    all_hosts = list(network.hosts())

    if len(all_hosts) > 254:
        warnings.append(
            f"Subnet {target_cidr} has {len(all_hosts)} hosts; capped to first 254 hosts for safe scanning."
        )
        all_hosts = all_hosts[:254]

    await log("info", f"Starting scan on interface '{selected.name}' ({selected.ip_address}) -> {target_cidr}")
    await log("info", f"Probing {len(all_hosts)} addresses (rate limit: {req.rate_limit_ms}ms)...")

    sem = asyncio.Semaphore(32)
    discovered: List[Tuple[str, float]] = []

    async def probe(ip_obj: ipaddress.IPv4Address) -> None:
        ip_str = str(ip_obj)
        async with sem:
            if req.rate_limit_ms > 0:
                await asyncio.sleep(req.rate_limit_ms / 1000)
            ok, lat = await _ping_host(ip_str, req.timeout_ms)
            if ok:
                discovered.append((ip_str, lat or 1.0))

    await asyncio.gather(*(probe(ip) for ip in all_hosts))

    # Refresh ARP table after pings
    arp_table = get_arp_table()
    await log("info", f"Host discovery complete: {len(discovered)} online hosts found.")

    # Ensure local host is included
    discovered_ips = {ip for ip, _ in discovered}
    if selected.ip_address not in discovered_ips:
        discovered.append((selected.ip_address, 0.1))

    hosts: List[HostNode] = []
    loop = asyncio.get_running_loop()

    for ip_str, lat in sorted(discovered, key=lambda x: ipaddress.IPv4Address(x[0])):
        is_local = ip_str == selected.ip_address
        is_gw = ip_str == selected.gateway
        mac = selected.mac_address if is_local else arp_table.get(ip_str)
        vendor = lookup_vendor(mac) if mac else None

        hostname = await loop.run_in_executor(None, _resolve_hostname, ip_str)

        open_ports: List[PortInfo] = []
        if req.scan_ports and req.ports:
            port_tasks = [_scan_port(ip_str, p, req.timeout_ms) for p in req.ports]
            results = await asyncio.gather(*port_tasks)
            open_ports = [r for r in results if r is not None]

        hosts.append(
            HostNode(
                id=f"host-{ip_str.replace('.', '-')}",
                ip_address=ip_str,
                mac_address=mac,
                vendor=vendor,
                hostname=hostname or ("Gateway" if is_gw else ("This Device" if is_local else None)),
                latency_ms=lat,
                status="online",
                is_gateway=is_gw,
                is_local=is_local,
                open_ports=open_ports,
                discovery_method="local" if is_local else "icmp+arp",
            )
        )
        await log(
            "success",
            f"Host {ip_str} ({hostname or 'unknown'}) | {lat}ms | MAC: {mac or 'N/A'} | Ports: {[p.port for p in open_ports]}",
        )

    duration = round(time.perf_counter() - t0, 2)
    await log("info", f"Scan finished in {duration}s. {len(hosts)} hosts ready.")

    return ScanResult(
        scan_id=str(uuid.uuid4())[:8],
        interface=selected,
        hosts=hosts,
        total_scanned=len(all_hosts),
        online_count=len(hosts),
        duration_sec=duration,
        warnings=warnings,
    )
