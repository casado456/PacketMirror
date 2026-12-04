import React from "react";

export default function TopologyGraph({
  topology,
  failedNodes,
  failedLinks,
  onToggleNodeFailure,
  onToggleLinkFailure,
}) {
  if (!topology || !topology.nodes?.length) {
    return (
      <div className="flex h-[420px] items-center justify-center rounded-xl border border-dashed border-slate-700 bg-slate-900/40 text-slate-400">
        <div className="text-center">
          <p className="text-sm font-medium">No Topology Loaded</p>
          <p className="mt-1 text-xs text-slate-500">
            Scan your connected network and click &quot;Load into Simulator&quot;
          </p>
        </div>
      </div>
    );
  }

  const nodeMap = Object.fromEntries(topology.nodes.map((n) => [n.id, n]));

  const getNodeColor = (node) => {
    if (failedNodes.includes(node.id) || node.status === "failed" || !node.reachable) {
      return { fill: "#7f1d1d", stroke: "#ef4444", text: "#fecaca" };
    }
    if (node.node_type === "gateway") {
      return { fill: "#0c4a6e", stroke: "#38bdf8", text: "#e0f2fe" };
    }
    if (node.node_type === "local") {
      return { fill: "#064e3b", stroke: "#10b981", text: "#d1fae5" };
    }
    if (node.node_type === "hypothetical") {
      return { fill: "#4c1d95", stroke: "#a78bfa", text: "#ede9fe" };
    }
    return { fill: "#1e293b", stroke: "#64748b", text: "#f1f5f9" };
  };

  return (
    <div className="relative overflow-hidden rounded-xl border border-slate-800 bg-[#060911]">
      <div className="flex items-center justify-between border-b border-slate-800 px-4 py-2 text-xs text-slate-400">
        <span>Interactive Topology (Click node or link to toggle failure)</span>
        <div className="flex items-center gap-3">
          <span className="flex items-center gap-1">
            <span className="h-2.5 w-2.5 rounded-full bg-sky-400" /> Gateway
          </span>
          <span className="flex items-center gap-1">
            <span className="h-2.5 w-2.5 rounded-full bg-emerald-400" /> Local
          </span>
          <span className="flex items-center gap-1">
            <span className="h-2.5 w-2.5 rounded-full bg-violet-400" /> What-If
          </span>
          <span className="flex items-center gap-1">
            <span className="h-2.5 w-2.5 rounded-full bg-red-500" /> Failed/Unreachable
          </span>
        </div>
      </div>

      <svg viewBox="0 0 840 520" className="h-[420px] w-full select-none">
        <defs>
          <pattern id="grid" width="32" height="32" patternUnits="userSpaceOnUse">
            <path d="M 32 0 L 0 0 0 32" fill="none" stroke="#111827" strokeWidth="1" />
          </pattern>
        </defs>
        <rect width="840" height="520" fill="url(#grid)" />

        {/* Links */}
        {topology.links.map((lnk) => {
          const src = nodeMap[lnk.source];
          const dst = nodeMap[lnk.target];
          if (!src || !dst) return null;
          const isDown = failedLinks.includes(lnk.id) || lnk.status === "down";
          const isCongested = lnk.status === "congested";
          const stroke = isDown ? "#ef4444" : isCongested ? "#f59e0b" : "#334155";
          const mx = (src.x + dst.x) / 2;
          const my = (src.y + dst.y) / 2;

          return (
            <g
              key={lnk.id}
              className="cursor-pointer"
              onClick={() => onToggleLinkFailure(lnk.id)}
            >
              <line
                x1={src.x}
                y1={src.y}
                x2={dst.x}
                y2={dst.y}
                stroke={stroke}
                strokeWidth={isCongested ? 3 : 2}
                strokeDasharray={isDown ? "6 4" : undefined}
              />
              <rect
                x={mx - 28}
                y={my - 9}
                width="56"
                height="18"
                rx="4"
                fill="#0f172a"
                stroke={stroke}
                strokeWidth="0.8"
              />
              <text
                x={mx}
                y={my + 3}
                textAnchor="middle"
                className="fill-slate-300 text-[9px] font-mono"
              >
                {isDown ? "DOWN" : `${lnk.latency_ms}ms`}
              </text>
            </g>
          );
        })}

        {/* Nodes */}
        {topology.nodes.map((node) => {
          const c = getNodeColor(node);
          const r = node.node_type === "gateway" ? 26 : 20;
          return (
            <g
              key={node.id}
              className="cursor-pointer transition-transform"
              onClick={() => onToggleNodeFailure(node.id)}
            >
              <circle
                cx={node.x}
                cy={node.y}
                r={r}
                fill={c.fill}
                stroke={c.stroke}
                strokeWidth="2.2"
              />
              <text
                x={node.x}
                y={node.y + 3}
                textAnchor="middle"
                fill={c.text}
                className="text-[10px] font-bold"
              >
                {node.node_type === "gateway"
                  ? "GW"
                  : node.node_type === "local"
                  ? "YOU"
                  : node.node_type === "hypothetical"
                  ? "SIM"
                  : "HOST"}
              </text>
              <text
                x={node.x}
                y={node.y + r + 13}
                textAnchor="middle"
                className="fill-slate-200 text-[10px] font-medium"
              >
                {node.label.length > 18 ? `${node.label.slice(0, 16)}..` : node.label}
              </text>
              <text
                x={node.x}
                y={node.y + r + 24}
                textAnchor="middle"
                className="fill-slate-500 text-[9px] font-mono"
              >
                {node.ip_address}
                {node.effective_latency_ms != null ? ` (${node.effective_latency_ms}ms)` : ""}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}
