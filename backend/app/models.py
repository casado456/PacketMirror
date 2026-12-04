from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Dict, List, Optional
from pydantic import BaseModel, Field


class InterfaceInfo(BaseModel):
    name: str
    ip_address: str
    netmask: str
    cidr: str
    gateway: Optional[str] = None
    dns_servers: List[str] = Field(default_factory=list)
    mac_address: Optional[str] = None
    is_up: bool = True
    speed_mbps: Optional[int] = None


class PortInfo(BaseModel):
    port: int
    protocol: str = "tcp"
    service: str
    state: str = "open"


class HostNode(BaseModel):
    id: str
    ip_address: str
    mac_address: Optional[str] = None
    vendor: Optional[str] = None
    hostname: Optional[str] = None
    latency_ms: Optional[float] = None
    status: str = "online"
    is_gateway: bool = False
    is_local: bool = False
    open_ports: List[PortInfo] = Field(default_factory=list)
    discovery_method: str = "icmp/arp"


class ScanRequest(BaseModel):
    interface_name: Optional[str] = None
    cidr: Optional[str] = None
    scan_ports: bool = True
    ports: List[int] = Field(default_factory=lambda: [21, 22, 23, 53, 80, 443, 445, 3389, 8080])
    rate_limit_ms: int = Field(default=15, ge=0, le=1000)
    timeout_ms: int = Field(default=400, ge=100, le=5000)


class ScanResult(BaseModel):
    scan_id: str
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    interface: InterfaceInfo
    hosts: List[HostNode]
    total_scanned: int
    online_count: int
    duration_sec: float
    warnings: List[str] = Field(default_factory=list)


class NodeType(str, Enum):
    GATEWAY = "gateway"
    LOCAL = "local"
    HOST = "host"
    HYPOTHETICAL = "hypothetical"


class SimNode(BaseModel):
    id: str
    label: str
    ip_address: str
    mac_address: Optional[str] = None
    vendor: Optional[str] = None
    node_type: NodeType = NodeType.HOST
    status: str = "online"  # online | failed | degraded
    base_latency_ms: float = 2.0
    effective_latency_ms: Optional[float] = None
    reachable: bool = True
    queue_load_pct: float = 0.0
    x: float = 0.0
    y: float = 0.0


class SimLink(BaseModel):
    id: str
    source: str
    target: str
    latency_ms: float = 2.0
    packet_loss_pct: float = 0.0
    bandwidth_mbps: float = 100.0
    status: str = "up"  # up | down | congested
    utilization_pct: float = 0.0


class TopologyModel(BaseModel):
    nodes: List[SimNode]
    links: List[SimLink]
    gateway_id: Optional[str] = None


class LinkOverride(BaseModel):
    link_id: str
    latency_ms: Optional[float] = None
    packet_loss_pct: Optional[float] = None
    bandwidth_mbps: Optional[float] = None
    status: Optional[str] = None  # up | down


class SimulationScenario(BaseModel):
    name: str = "Custom Scenario"
    failed_node_ids: List[str] = Field(default_factory=list)
    failed_link_ids: List[str] = Field(default_factory=list)
    link_overrides: List[LinkOverride] = Field(default_factory=list)
    traffic_load_mbps: float = Field(default=25.0, ge=0.0, le=10000.0)
    target_node_id: Optional[str] = None


class SimulationMetrics(BaseModel):
    reachable_nodes: int
    unreachable_nodes: int
    avg_latency_ms: float
    max_latency_ms: float
    packet_delivery_rate_pct: float
    bottleneck_links: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)


class SimulationResult(BaseModel):
    scenario_name: str
    topology: TopologyModel
    metrics: SimulationMetrics
    logs: List[str] = Field(default_factory=list)


class AddHypotheticalNodeRequest(BaseModel):
    label: str
    ip_address: str
    connect_to_id: Optional[str] = None
    latency_ms: float = 5.0
    bandwidth_mbps: float = 100.0
