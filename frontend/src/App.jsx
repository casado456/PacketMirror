import React, { useEffect, useRef, useState } from "react";
import {
  Activity,
  Download,
  Network,
  Play,
  Plus,
  RefreshCw,
  RotateCcw,
  ShieldAlert,
  Terminal,
  Upload,
  Wifi,
} from "lucide-react";
import TopologyGraph from "./components/TopologyGraph";

export default function App() {
  const [interfaces, setInterfaces] = useState([]);
  const [selectedIface, setSelectedIface] = useState("");
  const [scanPorts, setScanPorts] = useState(true);
  const [rateLimitMs, setRateLimitMs] = useState(15);
  const [scanning, setScanning] = useState(false);
  const [scanResult, setScanResult] = useState(null);

  const [topology, setTopology] = useState(null);
  const [simResult, setSimResult] = useState(null);
  const [failedNodes, setFailedNodes] = useState([]);
  const [failedLinks, setFailedLinks] = useState([]);
  const [trafficLoad, setTrafficLoad] = useState(25);
  const [overrideLatency, setOverrideLatency] = useState("");
  const [overrideLoss, setOverrideLoss] = useState("");
  const [overrideBw, setOverrideBw] = useState("");
  const [selectedLinkId, setSelectedLinkId] = useState("");

  const [hypoLabel, setHypoLabel] = useState("Test Server");
  const [hypoIp, setHypoIp] = useState("192.168.1.250");

  const [logs, setLogs] = useState([]);
  const logEndRef = useRef(null);

  const addLocalLog = (level, message) => {
    const ts = new Date().toTimeString().slice(0, 8);
    setLogs((prev) => [...prev.slice(-150), { timestamp: ts, level, message }]);
  };

  useEffect(() => {
    fetch("/api/interfaces")
      .then((r) => r.json())
      .then((data) => {
        setInterfaces(data);
        if (data.length > 0) setSelectedIface(data[0].name);
      })
      .catch(() => addLocalLog("error", "Failed to load network interfaces from backend."));

    const proto = window.location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${proto}://${window.location.host}/ws/logs`);
    ws.onmessage = (ev) => {
      try {
        const msg = JSON.parse(ev.data);
        setLogs((prev) => [...prev.slice(-150), msg]);
      } catch {
        // ignore
      }
    };
    return () => ws.close();
  }, []);

  useEffect(() => {
    logEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [logs]);

  const handleScan = async () => {
    setScanning(true);
    addLocalLog("info", "Initiating authorized network scan...");
    try {
      const res = await fetch("/api/scan", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          interface_name: selectedIface || null,
          scan_ports: scanPorts,
          rate_limit_ms: Number(rateLimitMs),
        }),
      });
      if (!res.ok) throw new Error(await res.text());
      const data = await res.json();
      setScanResult(data);
    } catch (err) {
      addLocalLog("error", `Scan error: ${err.message}`);
    } finally {
      setScanning(false);
    }
  };

  const handleLoadSimulator = async () => {
    try {
      const res = await fetch("/api/simulator/load", { method: "POST" });
      if (!res.ok) throw new Error(await res.text());
      const topo = await res.json();
      setTopology(topo);
      setSimResult(null);
      setFailedNodes([]);
      setFailedLinks([]);
      if (topo.links?.length > 0) setSelectedLinkId(topo.links[0].id);
    } catch (err) {
      addLocalLog("error", `Load simulator failed: ${err.message}`);
    }
  };

  const handleRunSimulation = async () => {
    const link_overrides = [];
    if (selectedLinkId && (overrideLatency !== "" || overrideLoss !== "" || overrideBw !== "")) {
      link_overrides.push({
        link_id: selectedLinkId,
        latency_ms: overrideLatency !== "" ? Number(overrideLatency) : null,
        packet_loss_pct: overrideLoss !== "" ? Number(overrideLoss) : null,
        bandwidth_mbps: overrideBw !== "" ? Number(overrideBw) : null,
      });
    }

    try {
      const res = await fetch("/api/simulator/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: "Interactive Scenario",
          failed_node_ids: failedNodes,
          failed_link_ids: failedLinks,
          link_overrides,
          traffic_load_mbps: Number(trafficLoad),
        }),
      });
      if (!res.ok) throw new Error(await res.text());
      const data = await res.json();
      setSimResult(data);
      setTopology(data.topology);
    } catch (err) {
      addLocalLog("error", `Simulation error: ${err.message}`);
    }
  };

  const handleAddHypothetical = async () => {
    try {
      const res = await fetch("/api/simulator/node", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          label: hypoLabel || "What-If Node",
          ip_address: hypoIp || "192.168.1.250",
          latency_ms: 4.0,
          bandwidth_mbps: 100.0,
        }),
      });
      if (!res.ok) throw new Error(await res.text());
      const topo = await res.json();
      setTopology(topo);
    } catch (err) {
      addLocalLog("error", `Add node error: ${err.message}`);
    }
  };

  const handleReset = async () => {
    setFailedNodes([]);
    setFailedLinks([]);
    setOverrideLatency("");
    setOverrideLoss("");
    setOverrideBw("");
    setTrafficLoad(25);
    setSimResult(null);
    const res = await fetch("/api/simulator/reset", { method: "POST" });
    if (res.ok) {
      const topo = await res.json();
      setTopology(topo);
    }
  };

  const toggleNodeFailure = (id) => {
    setFailedNodes((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const toggleLinkFailure = (id) => {
    setFailedLinks((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const activeIface = interfaces.find((i) => i.name === selectedIface);

  return (
    <div className="min-h-screen bg-[#090d16] text-slate-100">
      {/* Header */}
      <header className="border-b border-slate-800 bg-[#0d1320] px-6 py-4">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-sky-500/15 text-sky-400">
              <Network className="h-6 w-6" />
            </div>
            <div>
              <h1 className="text-lg font-bold tracking-tight text-white">
                NetSim &amp; Live Network Scanner
              </h1>
              <p className="text-xs text-slate-400">
                Authorized Connected-Network Discovery &amp; Sandbox Topology Simulator
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              onClick={handleScan}
              disabled={scanning}
              className="flex items-center gap-2 rounded-lg bg-sky-500 px-3.5 py-2 text-xs font-semibold text-slate-950 hover:bg-sky-400 disabled:opacity-50"
            >
              <RefreshCw className={`h-4 w-4 ${scanning ? "animate-spin" : ""}`} />
              {scanning ? "Scanning..." : "Scan Connected Network"}
            </button>

            <button
              onClick={handleLoadSimulator}
              disabled={!scanResult}
              className="flex items-center gap-2 rounded-lg bg-emerald-500/20 px-3.5 py-2 text-xs font-semibold text-emerald-300 ring-1 ring-emerald-500/40 hover:bg-emerald-500/30 disabled:opacity-40"
            >
              <Upload className="h-4 w-4" />
              Load into Simulator
            </button>

            <button
              onClick={handleRunSimulation}
              disabled={!topology}
              className="flex items-center gap-2 rounded-lg bg-violet-500/20 px-3.5 py-2 text-xs font-semibold text-violet-300 ring-1 ring-violet-500/40 hover:bg-violet-500/30 disabled:opacity-40"
            >
              <Play className="h-4 w-4" />
              Run Simulation Scenario
            </button>

            <button
              onClick={handleReset}
              disabled={!topology}
              className="flex items-center gap-2 rounded-lg bg-slate-800 px-3 py-2 text-xs font-medium text-slate-300 hover:bg-slate-700 disabled:opacity-40"
            >
              <RotateCcw className="h-4 w-4" />
              Reset
            </button>

            <div className="flex items-center gap-1">
              <a
                href="/api/scan/export?fmt=json"
                className="flex items-center gap-1.5 rounded-lg bg-slate-800 px-3 py-2 text-xs font-medium text-slate-300 hover:bg-slate-700"
              >
                <Download className="h-3.5 w-3.5" />
                Export JSON
              </a>
              <a
                href="/api/scan/export?fmt=csv"
                className="flex items-center gap-1.5 rounded-lg bg-slate-800 px-3 py-2 text-xs font-medium text-slate-300 hover:bg-slate-700"
              >
                CSV
              </a>
            </div>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-6 p-6">
        {/* Responsible Use Banner */}
        <div className="flex items-center gap-3 rounded-xl border border-amber-500/30 bg-amber-500/10 px-4 py-2.5 text-xs text-amber-200">
          <ShieldAlert className="h-4 w-4 shrink-0 text-amber-400" />
          <span>
            <strong>Responsible Use:</strong> Only scan networks you own or are explicitly authorized to test.
            Simulations run 100% locally in a sandbox without sending traffic to your live network.
          </span>
        </div>

        {/* Interface & Scan Controls */}
        <section className="grid gap-4 md:grid-cols-3">
          <div className="rounded-xl border border-slate-800 bg-[#111827] p-4 md:col-span-2">
            <div className="mb-3 flex items-center gap-2 text-sm font-semibold text-slate-200">
              <Wifi className="h-4 w-4 text-sky-400" />
              Active Network Interface
            </div>
            <div className="grid gap-3 sm:grid-cols-3">
              <div>
                <label className="mb-1 block text-xs text-slate-400">Interface</label>
                <select
                  value={selectedIface}
                  onChange={(e) => setSelectedIface(e.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-slate-100"
                >
                  {interfaces.map((i) => (
                    <option key={i.name} value={i.name}>
                      {i.name} ({i.ip_address})
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-400">Rate Limit (ms)</label>
                <input
                  type="number"
                  min="0"
                  max="500"
                  value={rateLimitMs}
                  onChange={(e) => setRateLimitMs(e.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-slate-100"
                />
              </div>
              <div className="flex items-end pb-2">
                <label className="flex cursor-pointer items-center gap-2 text-xs text-slate-300">
                  <input
                    type="checkbox"
                    checked={scanPorts}
                    onChange={(e) => setScanPorts(e.target.checked)}
                    className="rounded border-slate-600 bg-slate-900"
                  />
                  Scan Common TCP Ports
                </label>
              </div>
            </div>

            {activeIface && (
              <div className="mt-3 flex flex-wrap gap-4 border-t border-slate-800 pt-3 text-xs text-slate-400">
                <span>
                  CIDR: <strong className="text-slate-200">{activeIface.cidr}</strong>
                </span>
                <span>
                  Gateway: <strong className="text-slate-200">{activeIface.gateway || "N/A"}</strong>
                </span>
                <span>
                  DNS:{" "}
                  <strong className="text-slate-200">
                    {activeIface.dns_servers?.join(", ") || "N/A"}
                  </strong>
                </span>
              </div>
            )}
          </div>

          {/* Metrics Summary */}
          <div className="rounded-xl border border-slate-800 bg-[#111827] p-4">
            <div className="mb-3 flex items-center gap-2 text-sm font-semibold text-slate-200">
              <Activity className="h-4 w-4 text-emerald-400" />
              Simulation &amp; Scan Metrics
            </div>
            <div className="grid grid-cols-2 gap-3 text-xs">
              <div className="rounded-lg bg-slate-900/80 p-2.5">
                <div className="text-slate-400">Online Hosts</div>
                <div className="mt-1 text-lg font-bold text-sky-400">
                  {scanResult ? scanResult.online_count : "—"}
                </div>
              </div>
              <div className="rounded-lg bg-slate-900/80 p-2.5">
                <div className="text-slate-400">Reachable (Sim)</div>
                <div className="mt-1 text-lg font-bold text-emerald-400">
                  {simResult ? `${simResult.metrics.reachable_nodes}` : "—"}
                </div>
              </div>
              <div className="rounded-lg bg-slate-900/80 p-2.5">
                <div className="text-slate-400">Avg Latency</div>
                <div className="mt-1 text-lg font-bold text-slate-200">
                  {simResult ? `${simResult.metrics.avg_latency_ms} ms` : "—"}
                </div>
              </div>
              <div className="rounded-lg bg-slate-900/80 p-2.5">
                <div className="text-slate-400">Delivery Rate</div>
                <div className="mt-1 text-lg font-bold text-violet-400">
                  {simResult ? `${simResult.metrics.packet_delivery_rate_pct}%` : "—"}
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* Topology + Simulator Controls */}
        <section className="grid gap-6 lg:grid-cols-3">
          <div className="lg:col-span-2">
            <TopologyGraph
              topology={topology}
              failedNodes={failedNodes}
              failedLinks={failedLinks}
              onToggleNodeFailure={toggleNodeFailure}
              onToggleLinkFailure={toggleLinkFailure}
            />
          </div>

          <div className="space-y-4 rounded-xl border border-slate-800 bg-[#111827] p-4">
            <h2 className="text-sm font-semibold text-slate-200">Simulator Scenario Controls</h2>

            <div>
              <label className="mb-1 flex justify-between text-xs text-slate-400">
                <span>Traffic Load</span>
                <span className="font-mono text-sky-400">{trafficLoad} Mbps</span>
              </label>
              <input
                type="range"
                min="0"
                max="1000"
                step="25"
                value={trafficLoad}
                onChange={(e) => setTrafficLoad(e.target.value)}
                className="w-full accent-sky-400"
              />
            </div>

            <div className="space-y-2 border-t border-slate-800 pt-3">
              <div className="text-xs font-medium text-slate-300">Link Parameter Override</div>
              <select
                value={selectedLinkId}
                onChange={(e) => setSelectedLinkId(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs"
              >
                {topology?.links?.map((l) => (
                  <option key={l.id} value={l.id}>
                    {l.id}
                  </option>
                ))}
              </select>
              <div className="grid grid-cols-3 gap-2">
                <input
                  type="number"
                  placeholder="Lat (ms)"
                  value={overrideLatency}
                  onChange={(e) => setOverrideLatency(e.target.value)}
                  className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-xs"
                />
                <input
                  type="number"
                  placeholder="Loss %"
                  value={overrideLoss}
                  onChange={(e) => setOverrideLoss(e.target.value)}
                  className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-xs"
                />
                <input
                  type="number"
                  placeholder="BW Mbps"
                  value={overrideBw}
                  onChange={(e) => setOverrideBw(e.target.value)}
                  className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-xs"
                />
              </div>
            </div>

            <div className="space-y-2 border-t border-slate-800 pt-3">
              <div className="text-xs font-medium text-slate-300">Add What-If Node</div>
              <div className="flex gap-2">
                <input
                  type="text"
                  value={hypoLabel}
                  onChange={(e) => setHypoLabel(e.target.value)}
                  placeholder="Label"
                  className="w-1/2 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs"
                />
                <input
                  type="text"
                  value={hypoIp}
                  onChange={(e) => setHypoIp(e.target.value)}
                  placeholder="IP Address"
                  className="w-1/2 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs"
                />
              </div>
              <button
                onClick={handleAddHypothetical}
                disabled={!topology}
                className="flex w-full items-center justify-center gap-1.5 rounded-lg bg-slate-800 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700 disabled:opacity-40"
              >
                <Plus className="h-3.5 w-3.5" />
                Add Hypothetical Node
              </button>
            </div>
          </div>
        </section>

        {/* Discovered Hosts Table & Live Logs */}
        <section className="grid gap-6 lg:grid-cols-3">
          <div className="overflow-hidden rounded-xl border border-slate-800 bg-[#111827] lg:col-span-2">
            <div className="border-b border-slate-800 px-4 py-3 text-sm font-semibold text-slate-200">
              Discovered Hosts ({scanResult?.hosts?.length || 0})
            </div>
            <div className="max-h-64 overflow-auto">
              <table className="w-full text-left text-xs">
                <thead className="sticky top-0 bg-slate-900 text-slate-400">
                  <tr>
                    <th className="px-4 py-2">IP Address</th>
                    <th className="px-4 py-2">Hostname</th>
                    <th className="px-4 py-2">MAC / Vendor</th>
                    <th className="px-4 py-2">Latency</th>
                    <th className="px-4 py-2">Open Ports</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800">
                  {scanResult?.hosts?.map((h) => (
                    <tr key={h.id} className="hover:bg-slate-800/40">
                      <td className="px-4 py-2 font-mono text-sky-300">
                        {h.ip_address}
                        {h.is_gateway && (
                          <span className="ml-1.5 rounded bg-sky-500/20 px-1.5 py-0.5 text-[10px] text-sky-300">
                            GW
                          </span>
                        )}
                        {h.is_local && (
                          <span className="ml-1.5 rounded bg-emerald-500/20 px-1.5 py-0.5 text-[10px] text-emerald-300">
                            YOU
                          </span>
                        )}
                      </td>
                      <td className="px-4 py-2 text-slate-300">{h.hostname || "—"}</td>
                      <td className="px-4 py-2 text-slate-400">
                        <div className="font-mono">{h.mac_address || "N/A"}</div>
                        <div className="text-[10px] text-slate-500">{h.vendor || ""}</div>
                      </td>
                      <td className="px-4 py-2 font-mono text-slate-300">
                        {h.latency_ms != null ? `${h.latency_ms} ms` : "—"}
                      </td>
                      <td className="px-4 py-2">
                        <div className="flex flex-wrap gap-1">
                          {h.open_ports?.map((p) => (
                            <span
                              key={p.port}
                              className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] text-slate-300"
                            >
                              {p.port}/{p.service}
                            </span>
                          ))}
                        </div>
                      </td>
                    </tr>
                  ))}
                  {!scanResult && (
                    <tr>
                      <td colSpan="5" className="px-4 py-8 text-center text-slate-500">
                        Click &quot;Scan Connected Network&quot; to discover devices.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>

          <div className="flex flex-col overflow-hidden rounded-xl border border-slate-800 bg-[#111827]">
            <div className="flex items-center gap-2 border-b border-slate-800 px-4 py-3 text-sm font-semibold text-slate-200">
              <Terminal className="h-4 w-4 text-sky-400" />
              Live Logs
            </div>
            <div className="h-64 overflow-auto bg-[#060911] p-3 font-mono text-[11px] leading-relaxed">
              {logs.map((l, idx) => (
                <div key={idx} className="mb-1">
                  <span className="text-slate-500">[{l.timestamp}] </span>
                  <span
                    className={
                      l.level === "error"
                        ? "text-red-400"
                        : l.level === "success"
                        ? "text-emerald-400"
                        : "text-slate-300"
                    }
                  >
                    {l.message}
                  </span>
                </div>
              ))}
              <div ref={logEndRef} />
            </div>
          </div>
        </section>
      </main>
    </div>
  );
}
