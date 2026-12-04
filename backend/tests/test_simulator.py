from app.models import (
    AddHypotheticalNodeRequest,
    HostNode,
    InterfaceInfo,
    ScanResult,
    SimulationScenario,
)
from app.simulator import (
    add_hypothetical_node,
    build_topology_from_scan,
    run_simulation,
)


def _sample_scan() -> ScanResult:
    iface = InterfaceInfo(
        name="eth0",
        ip_address="192.168.1.10",
        netmask="255.255.255.0",
        cidr="192.168.1.0/24",
        gateway="192.168.1.1",
        dns_servers=["1.1.1.1"],
    )
    hosts = [
        HostNode(
            id="host-192-168-1-1",
            ip_address="192.168.1.1",
            hostname="router",
            latency_ms=1.5,
            is_gateway=True,
        ),
        HostNode(
            id="host-192-168-1-10",
            ip_address="192.168.1.10",
            hostname="workstation",
            latency_ms=0.2,
            is_local=True,
        ),
        HostNode(
            id="host-192-168-1-20",
            ip_address="192.168.1.20",
            hostname="nas",
            latency_ms=3.0,
        ),
    ]
    return ScanResult(
        scan_id="test123",
        interface=iface,
        hosts=hosts,
        total_scanned=254,
        online_count=3,
        duration_sec=1.2,
    )


def test_build_topology_and_node_failure():
    topo = build_topology_from_scan(_sample_scan())
    assert len(topo.nodes) == 3
    assert len(topo.links) == 2

    res = run_simulation(
        topo,
        SimulationScenario(
            name="Node Failure",
            failed_node_ids=["host-192-168-1-20"],
            traffic_load_mbps=20.0,
        ),
    )
    assert res.metrics.reachable_nodes == 2
    assert res.metrics.unreachable_nodes == 1


def test_add_hypothetical_node_and_congestion():
    topo = build_topology_from_scan(_sample_scan())
    topo2 = add_hypothetical_node(
        topo,
        AddHypotheticalNodeRequest(
            label="Test Server",
            ip_address="192.168.1.250",
            latency_ms=5.0,
            bandwidth_mbps=10.0,
        ),
    )
    assert len(topo2.nodes) == 4
    res = run_simulation(
        topo2,
        SimulationScenario(name="High Traffic", traffic_load_mbps=300.0),
    )
    assert len(res.metrics.bottleneck_links) >= 1
