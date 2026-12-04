"""FastAPI application for Network Scanner & Connected Network Simulator."""

from __future__ import annotations

import csv
import io
import json
from datetime import datetime, timezone
from typing import Dict, List, Optional

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response

from .models import (
    AddHypotheticalNodeRequest,
    InterfaceInfo,
    ScanRequest,
    ScanResult,
    SimulationResult,
    SimulationScenario,
    TopologyModel,
)
from .scanner import get_active_interfaces, run_network_scan
from .simulator import add_hypothetical_node, build_topology_from_scan, run_simulation

app = FastAPI(
    title="NetSim & Live Network Scanner",
    description="Authorized Live Network Scanner & Connected Network Simulator",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ConnectionManager:
    def __init__(self) -> None:
        self.active: List[WebSocket] = []

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self.active.append(ws)

    def disconnect(self, ws: WebSocket) -> None:
        if ws in self.active:
            self.active.remove(ws)

    async def broadcast(self, level: str, message: str) -> None:
        payload = json.dumps(
            {
                "timestamp": datetime.now(timezone.utc).strftime("%H:%M:%S"),
                "level": level,
                "message": message,
            }
        )
        dead: List[WebSocket] = []
        for ws in self.active:
            try:
                await ws.send_text(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws)


log_manager = ConnectionManager()

# In-memory session state
state: Dict[str, Optional[object]] = {
    "last_scan": None,
    "base_topology": None,
    "current_topology": None,
}


@app.get("/api/health")
def health() -> Dict[str, str]:
    return {"status": "ok"}


@app.get("/api/interfaces", response_model=List[InterfaceInfo])
def list_interfaces() -> List[InterfaceInfo]:
    return get_active_interfaces()


@app.post("/api/scan", response_model=ScanResult)
async def start_scan(req: ScanRequest) -> ScanResult:
    try:
        result = await run_network_scan(req, log_cb=log_manager.broadcast)
        state["last_scan"] = result
        return result
    except Exception as exc:
        await log_manager.broadcast("error", f"Scan failed: {exc}")
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/scan/latest", response_model=Optional[ScanResult])
def get_latest_scan() -> Optional[ScanResult]:
    return state["last_scan"]  # type: ignore[return-value]


@app.get("/api/scan/export")
def export_scan(fmt: str = "json") -> Response:
    scan: Optional[ScanResult] = state["last_scan"]  # type: ignore[assignment]
    if not scan:
        raise HTTPException(status_code=404, detail="No scan result available to export.")

    if fmt.lower() == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            ["IP", "MAC", "Vendor", "Hostname", "Latency(ms)", "Status", "Gateway", "Local", "Open Ports"]
        )
        for h in scan.hosts:
            ports_str = ";".join(f"{p.port}/{p.service}" for p in h.open_ports)
            writer.writerow(
                [
                    h.ip_address,
                    h.mac_address or "",
                    h.vendor or "",
                    h.hostname or "",
                    h.latency_ms if h.latency_ms is not None else "",
                    h.status,
                    h.is_gateway,
                    h.is_local,
                    ports_str,
                ]
            )
        return Response(
            content=buf.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename=network-scan-{scan.scan_id}.csv"},
        )

    return Response(
        content=scan.model_dump_json(indent=2),
        media_type="application/json",
        headers={"Content-Disposition": f"attachment; filename=network-scan-{scan.scan_id}.json"},
    )


@app.post("/api/simulator/load", response_model=TopologyModel)
async def load_into_simulator(scan: Optional[ScanResult] = None) -> TopologyModel:
    target_scan = scan or state["last_scan"]
    if not target_scan:
        raise HTTPException(status_code=404, detail="No scan result available. Run a scan first.")
    topo = build_topology_from_scan(target_scan)  # type: ignore[arg-type]
    state["base_topology"] = topo
    state["current_topology"] = topo
    await log_manager.broadcast(
        "info", f"Loaded {len(topo.nodes)} nodes and {len(topo.links)} links into Simulator."
    )
    return topo


@app.post("/api/simulator/run", response_model=SimulationResult)
async def run_sim(scenario: SimulationScenario) -> SimulationResult:
    topo: Optional[TopologyModel] = state["current_topology"]  # type: ignore[assignment]
    if not topo:
        raise HTTPException(status_code=400, detail="Simulator is empty. Load a scan first.")
    res = run_simulation(topo, scenario)
    for line in res.logs:
        await log_manager.broadcast("info", line)
    return res


@app.post("/api/simulator/node", response_model=TopologyModel)
async def add_node(req: AddHypotheticalNodeRequest) -> TopologyModel:
    topo: Optional[TopologyModel] = state["current_topology"]  # type: ignore[assignment]
    if not topo:
        raise HTTPException(status_code=400, detail="Simulator is empty. Load a scan first.")
    updated = add_hypothetical_node(topo, req)
    state["current_topology"] = updated
    await log_manager.broadcast("success", f"Added hypothetical node '{req.label}' ({req.ip_address}).")
    return updated


@app.post("/api/simulator/reset", response_model=Optional[TopologyModel])
async def reset_simulator() -> Optional[TopologyModel]:
    state["current_topology"] = state["base_topology"]
    await log_manager.broadcast("info", "Simulator reset to baseline scanned topology.")
    return state["current_topology"]  # type: ignore[return-value]


@app.websocket("/ws/logs")
async def websocket_logs(ws: WebSocket) -> None:
    await log_manager.connect(ws)
    try:
        await ws.send_text(
            json.dumps(
                {
                    "timestamp": datetime.now(timezone.utc).strftime("%H:%M:%S"),
                    "level": "info",
                    "message": "Connected to NetSim Live Log Stream.",
                }
            )
        )
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        log_manager.disconnect(ws)
