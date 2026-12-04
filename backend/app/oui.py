"""Lightweight OUI (Organizationally Unique Identifier) vendor lookup."""

from typing import Optional

OUI_PREFIXES = {
    "00:0C:29": "VMware, Inc.",
    "00:50:56": "VMware, Inc.",
    "08:00:27": "Oracle VirtualBox",
    "52:54:00": "QEMU/KVM Virtual NIC",
    "00:15:5D": "Microsoft Hyper-V",
    "DC:A6:32": "Raspberry Pi Trading",
    "B8:27:EB": "Raspberry Pi Foundation",
    "E4:5F:01": "Raspberry Pi Trading",
    "D8:3A:DD": "Raspberry Pi Trading",
    "00:1A:2B": "Cisco Systems",
    "00:1B:54": "Cisco Systems",
    "F4:CF:E2": "Cisco Systems",
    "C8:3A:35": "Tenda Technology",
    "50:C7:BF": "TP-Link Technologies",
    "C0:25:E9": "TP-Link Technologies",
    "EC:08:6B": "TP-Link Technologies",
    "B0:BE:76": "TP-Link Technologies",
    "18:D6:C7": "TP-Link Technologies",
    "4C:5E:0C": "MikroTik (Routerboard)",
    "D4:CA:6D": "MikroTik (Routerboard)",
    "E4:8D:8C": "MikroTik (Routerboard)",
    "24:5E:BE": "QNAP Systems",
    "00:11:32": "Synology Incorporated",
    "3C:5A:B4": "Google, Inc.",
    "F4:F5:D8": "Google, Inc.",
    "A4:77:33": "Google, Inc.",
    "00:17:88": "Philips Lighting",
    "28:6C:07": "Xiaomi Communications",
    "64:09:80": "Xiaomi Communications",
    "AC:BC:32": "Apple, Inc.",
    "F0:18:98": "Apple, Inc.",
    "A4:83:E7": "Apple, Inc.",
    "3C:22:FB": "Apple, Inc.",
    "88:66:5A": "Apple, Inc.",
    "00:1B:63": "Apple, Inc.",
    "00:E0:4C": "Realtek Semiconductor",
    "00:D8:61": "Micro-Star INTL (MSI)",
    "18:C0:4D": "GIGA-BYTE Technology",
    "70:85:C2": "ASRock Incorporation",
    "04:D4:C4": "ASUSTek Computer",
    "2C:FD:A1": "ASUSTek Computer",
    "30:9C:23": "Micro-Star INTL (MSI)",
    "00:25:90": "Super Micro Computer",
    "38:F9:D3": "Apple, Inc.",
    "98:FA:9B": "LCFC (Lenovo)",
    "54:EE:75": "Wistron InfoComm (Lenovo)",
    "00:21:CC": "Intel Corporate",
    "A4:4C:C8": "Dell Inc.",
    "F8:B1:56": "Dell Inc.",
    "D4:BE:D9": "Dell Inc.",
    "00:1E:67": "Intel Corporate",
    "8C:8D:28": "Intel Corporate",
    "DC:71:96": "Intel Corporate",
    "74:D4:35": "GIGA-BYTE Technology",
    "94:DE:80": "GIGA-BYTE Technology",
    "88:D7:F6": "ASUSTek Computer",
    "BC:5F:F4": "ASRock Incorporation",
    "00:26:B9": "Dell Inc.",
    "C0:3F:D5": "Intel Corporate",
    "7C:10:C9": "ASUSTek Computer",
    "48:2A:E3": "Wistron InfoComm",
    "E8:9C:25": "ASUSTek Computer",
}


def normalize_mac(mac: Optional[str]) -> Optional[str]:
    if not mac:
        return None
    cleaned = mac.strip().replace("-", ":").upper()
    parts = cleaned.split(":")
    if len(parts) == 6:
        return ":".join(p.zfill(2) for p in parts)
    return cleaned


def lookup_vendor(mac: Optional[str]) -> Optional[str]:
    norm = normalize_mac(mac)
    if not norm or len(norm) < 8:
        return None
    prefix = norm[:8]
    return OUI_PREFIXES.get(prefix, "Unknown Vendor")
