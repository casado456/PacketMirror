"""
Connected Network Simulator Engine.

Converts real-world ScanResult into an interactive Sandbox Topology
for safe What-If analysis: latency/packet-loss injection, node/link
failures, traffic load & bottleneck simulation, and hypothetical nodes.
"""

from __future__ import annotations

import copy
import heapq
import math
import uuid
from typing import Dict, List, Optional, Tuple

from .models import (
    AddHypotheticalNodeRequest,
    NodeType,
    ScanResult,
    SimLink,
    SimNode,
    SimulationMetrics,
    SimulationResult,
    SimulationScenario,
    TopologyModel,
)


def build_topology_from_scan(scan: ScanResult) -> TopologyModel:
    """Convert a ScanResult into a radial TopologyModel centered on the Gateway."""
    nodes: List[SimNode] = []
    links: List[SimLink] = []

    cx, cy = 420.0, 260.0
    radius = 185.0

    gw_host = next((h for h in scan.hosts if h.is_gateway), None)
    gateway_id = gw_host.id if gw_host else "gateway-virtual"

    if gw_host:
        nodes.append(
            SimNode(
                id=gw_host.id,
                label=gw_host.hostname or "Gateway",
                ip_address=gw_host.ip_address,
                mac_address=gw_host.mac_address,
                vendor=gw_host.vendor,
                node_type=NodeType.GATEWAY,
                status="online",
                base_latency_ms=gw_host.latency_ms or 1.0,
                effective_latency_ms=0.0,
                reachable=True,
                x=cx,
                y=cy,
            )
        )
    else:
        nodes.append(
            SimNode(
                id=gateway_id,
                label="Virtual Gateway",
                ip_address=scan.interface.gateway or "0.0.0.0",
                node_type=NodeType.GATEWAY,
                status="online",
                base_latency_ms=1.0,
                effective_latency_ms=0.0,
                reachable=True,
                x=cx,
                y=cy,
            )
        )

    other_hosts = [h for h in scan.hosts if h.id != gateway_id]
    count = max(1, len(other_hosts))

    for idx, host in enumerate(other_hosts):
        angle = (2 * math.pi * idx) / count - (math.pi / 2)
        nx = round(cx + radius * math.cos(angle), 1)
        ny = round(cy + radius * math.sin(angle), 1)

        ntype = NodeType.LOCAL if host.is_local else NodeType.HOST
        lat = host.latency_ms if host.latency_ms is not None else 2.0

        nodes.append(
            SimNode(
                id=host.id,
                label=host.hostname or host.ip_address,
                ip_address=host.ip_address,
                mac_address=host.mac_address,
                vendor=host.vendor,
                node_type=ntype,
                status="online",
                base_latency_ms=lat,
                effective_latency_ms=lat,
                reachable=True,
                x=nx,
                y=ny,
            )
        )

        links.append(
            SimLink(
                id=f"link-{gateway_id}-{host.id}",
                source=gateway_id,
                target=host.id,
                latency_ms=max(0.5, lat),
                packet_loss_pct=0.0,
                bandwidth_mbps=1000.0 if host.is_local else 100.0,
                status="up",
                utilization_pct=0.0,
            )
        )

    return TopologyModel(nodes=nodes, links=links, gateway_id=gateway_id)


def add_hypothetical_node(
    topology: TopologyModel, req: AddHypotheticalNodeRequest
) -> TopologyModel:
    """Add a hypothetical node to the simulated topology for What-If analysis."""
    topo = copy.deepcopy(topology)
    node_id = f"hypo-{str(uuid.uuid4())[:6]}"
    target_id = req.connect_to_id or topo.gateway_id

    # Place near perimeter
    angle = (len(topo.nodes) * 0.9) % (2 * math.pi)
    nx = round(420.0 + 210.0 * math.cos(angle), 1)
    ny = round(260.0 + 210.0 * math.sin(angle), 1)

    topo.nodes.append(
        SimNode(
            id=node_id,
            label=req.label,
            ip_address=req.ip_address,
            node_type=NodeType.HYPOTHETICAL,
            status="online",
            base_latency_ms=req.latency_ms,
            effective_latency_ms=req.latency_ms,
            reachable=True,
            x=nx,
            y=ny,
        )
    )

    if target_id:
        topo.links.append(
            SimLink(
                id=f"link-{target_id}-{node_id}",
                source=target_id,
                target=node_id,
                latency_ms=req.latency_ms,
                packet_loss_pct=0.0,
                bandwidth_mbps=req.bandwidth_mbps,
                status="up",
                utilization_pct=0.0,
            )
        )

    return topo


def run_simulation(
    base_topology: TopologyModel, scenario: SimulationScenario
) -> SimulationResult:
    """Run a simulation scenario on the topology and compute metrics & bottlenecks."""
    topo = copy.deepcopy(base_topology)
    logs: List[str] = [f"Running scenario: '{scenario.name}'"]
    warnings: List[str] = []

    node_map: Dict[str, SimNode] = {n.id: n for n in topo.nodes}
    link_map: Dict[str, SimLink] = {l.id: l for l in topo.links}

    # 1. Apply node failures
    for nid in scenario.failed_node_ids:
        if nid in node_map:
            node_map[nid].status = "failed"
            node_map[nid].reachable = False
            logs.append(f"[FAILURE] Node '{node_map[nid].label}' ({node_map[nid].ip_address}) marked offline.")

    # 2. Apply link failures & overrides
    for lid in scenario.failed_link_ids:
        if lid in link_map:
            link_map[lid].status = "down"
            logs.append(f"[FAILURE] Link '{lid}' is DOWN.")

    for ov in scenario.link_overrides:
        if ov.link_id in link_map:
            lnk = link_map[ov.link_id]
            if ov.latency_ms is not None:
                lnk.latency_ms = ov.latency_ms
            if ov.packet_loss_pct is not None:
                lnk.packet_loss_pct = ov.packet_loss_pct
            if ov.bandwidth_mbps is not None:
                lnk.bandwidth_mbps = ov.bandwidth_mbps
            if ov.status is not None:
                lnk.status = ov.status
            logs.append(
                f"[OVERRIDE] Link '{lnk.id}': latency={lnk.latency_ms}ms, loss={lnk.packet_loss_pct}%, bw={lnk.bandwidth_mbps}Mbps, status={lnk.status}"
            )

    # 3. Traffic load & bottleneck calculation
    active_links = [
        l
        for l in topo.links
        if l.status != "down"
        and node_map.get(l.source, SimNode(id="", label="", ip_address="")).status != "failed"
        and node_map.get(l.target, SimNode(id="", label="", ip_address="")).status != "failed"
    ]
    bottleneck_links: List[str] = []
    if active_links and scenario.traffic_load_mbps > 0:
        per_link_load = scenario.traffic_load_mbps / max(1, len(active_links))
        for lnk in active_links:
            util = round((per_link_load / max(0.1, lnk.bandwidth_mbps)) * 100.0, 1)
            lnk.utilization_pct = min(100.0, util)
            if util >= 80.0:
                lnk.status = "congested"
                bottleneck_links.append(lnk.id)
                # Add queuing delay when congested
                lnk.latency_ms = round(lnk.latency_ms * (1.0 + (util - 70.0) / 25.0), 2)
                warnings.append(f"Bottleneck on {lnk.id}: {util}% utilization")
                logs.append(f"[CONGESTION] Link '{lnk.id}' at {util}% utilization (added queuing delay).")

    # 4. Dijkstra shortest-path reachability & latency from Gateway
    gw_id = topo.gateway_id
    dist: Dict[str, float] = {}
    if gw_id and gw_id in node_map and node_map[gw_id].status != "failed":
        adj: Dict[str, List[Tuple[str, float]]] = {n.id: [] for n in topo.nodes}
        for lnk in topo.links:
            if lnk.status == "down":
                continue
            if node_map[lnk.source].status == "failed" or node_map[lnk.target].status == "failed":
                continue
            adj[lnk.source].append((lnk.target, lnk.latency_ms))
            adj[lnk.target].append((lnk.source, lnk.latency_ms))

        pq: List[Tuple[float, str]] = [(0.0, gw_id)]
        dist[gw_id] = 0.0
        while pq:
            d, u = heapq.heappop(pq)
            if d > dist.get(u, float("inf")):
                continue
            for v, w in adj.get(u, []):
                nd = d + w
                if nd < dist.get(v, float("inf")):
                    dist[v] = nd
                    heapq.heappush(pq, (nd, v))
    else:
        warnings.append("Gateway is offline or missing: all downstream nodes are unreachable.")
        logs.append("[CRITICAL] Gateway is offline! Network partitioned.")

    reachable_count = 0
    unreachable_count = 0
    latencies: List[float] = []

    for node in topo.nodes:
        if node.status == "failed":
            node.reachable = False
            node.effective_latency_ms = None
            unreachable_count += 1
        elif node.id in dist:
            node.reachable = True
            node.effective_latency_ms = round(dist[node.id], 2)
            reachable_count += 1
            if node.id != gw_id:
                latencies.append(node.effective_latency_ms)
        else:
            node.reachable = False
            node.effective_latency_ms = None
            unreachable_count += 1

    avg_lat = round(sum(latencies) / len(latencies), 2) if latencies else 0.0
    max_lat = round(max(latencies), 2) if latencies else 0.0

    # Packet delivery rate estimation
    avg_loss = (
        sum(l.packet_loss_pct for l in active_links) / len(active_links)
        if active_links
        else 100.0
    )
    delivery_rate = round(max(0.0, 100.0 - avg_loss), 2)

    metrics = SimulationMetrics(
        reachable_nodes=reachable_count,
        unreachable_nodes=unreachable_count,
        avg_latency_ms=avg_lat,
        max_latency_ms=max_lat,
        packet_delivery_rate_pct=delivery_rate,
        bottleneck_links=bottleneck_links,
        warnings=warnings,
    )
    logs.append(
        f"Simulation complete: {reachable_count} reachable, {unreachable_count} unreachable, avg latency={avg_lat}ms."
    )

    return SimulationResult(
        scenario_name=scenario.name,
        topology=topo,
        metrics=metrics,
        logs=logs,
    )
