"""Read-only FortiOS REST API v2 client with optional demo dataset."""
from typing import Any, Dict, List, Optional
import httpx


DEMO_DATA: Dict[str, Any] = {
    "system_status": {
        "hostname": "FGT-EDGE-01",
        "serial": "FG100FTK20001234",
        "version": "v7.4.4",
        "build": 2662,
        "vdom": "root",
        "model_name": "FortiGate-100F",
        "uptime_days": 42,
    },
    "interfaces": [
        {
            "name": "wan1",
            "alias": "ISP-Primary",
            "ip": "200.10.20.2 255.255.255.252",
            "type": "physical",
            "status": "up",
            "role": "wan",
            "vdom": "root",
            "allowaccess": "ping",
            "description": "Enlace Fibra Principal",
        },
        {
            "name": "wan2",
            "alias": "ISP-Backup",
            "ip": "190.50.10.2 255.255.255.252",
            "type": "physical",
            "status": "up",
            "role": "wan",
            "vdom": "root",
            "allowaccess": "ping",
            "description": "Enlace Respaldo",
        },
        {
            "name": "internal",
            "alias": "LAN-Corp",
            "ip": "10.10.0.1 255.255.255.0",
            "type": "hard-switch",
            "status": "up",
            "role": "lan",
            "vdom": "root",
            "allowaccess": "ping https ssh snmp",
            "description": "Red Corporativa Principal",
        },
        {
            "name": "dmz",
            "alias": "DMZ-Services",
            "ip": "172.16.10.1 255.255.255.0",
            "type": "physical",
            "status": "up",
            "role": "dmz",
            "vdom": "root",
            "allowaccess": "ping",
            "description": "Servidores Publicos",
        },
    ],
    "policies": [
        {
            "policyid": 1,
            "name": "LAN_to_WAN_Internet",
            "srcintf": [{"name": "internal"}],
            "dstintf": [{"name": "wan1"}],
            "srcaddr": [{"name": "LAN_10.10.0.0/24"}],
            "dstaddr": [{"name": "all"}],
            "service": [{"name": "HTTP"}, {"name": "HTTPS"}, {"name": "DNS"}],
            "action": "accept",
            "schedule": "always",
            "nat": "enable",
            "logtraffic": "all",
            "status": "enable",
            "comments": "Salida a Internet corporativa",
        },
        {
            "policyid": 2,
            "name": "DMZ_Web_Inbound",
            "srcintf": [{"name": "wan1"}],
            "dstintf": [{"name": "dmz"}],
            "srcaddr": [{"name": "all"}],
            "dstaddr": [{"name": "VIP_WebServer"}],
            "service": [{"name": "HTTPS"}],
            "action": "accept",
            "schedule": "always",
            "nat": "disable",
            "logtraffic": "all",
            "status": "enable",
            "comments": "Acceso HTTPS a portal web en DMZ",
        },
        {
            "policyid": 3,
            "name": "Block_Insecure_Inbound",
            "srcintf": [{"name": "wan1"}],
            "dstintf": [{"name": "internal"}],
            "srcaddr": [{"name": "all"}],
            "dstaddr": [{"name": "all"}],
            "service": [{"name": "TELNET"}, {"name": "FTP"}],
            "action": "deny",
            "schedule": "always",
            "nat": "disable",
            "logtraffic": "all",
            "status": "enable",
            "comments": "Bloqueo explicito de protocolos inseguros",
        },
    ],
    "addresses": [
        {"name": "all", "type": "ipmask", "subnet": "0.0.0.0 0.0.0.0", "associated-interface": "any", "comment": "Default all"},
        {"name": "LAN_10.10.0.0/24", "type": "ipmask", "subnet": "10.10.0.0 255.255.255.0", "associated-interface": "internal", "comment": "Subred LAN"},
        {"name": "DMZ_172.16.10.0/24", "type": "ipmask", "subnet": "172.16.10.0 255.255.255.0", "associated-interface": "dmz", "comment": "Subred DMZ"},
        {"name": "VIP_WebServer", "type": "ipmask", "subnet": "172.16.10.10 255.255.255.255", "associated-interface": "dmz", "comment": "Servidor Web DMZ"},
    ],
    "services": [
        {"name": "HTTP", "protocol": "TCP/UDP/SCTP", "tcp-portrange": "80", "udp-portrange": "", "category": "Web Access"},
        {"name": "HTTPS", "protocol": "TCP/UDP/SCTP", "tcp-portrange": "443", "udp-portrange": "", "category": "Web Access"},
        {"name": "DNS", "protocol": "TCP/UDP/SCTP", "tcp-portrange": "53", "udp-portrange": "53", "category": "Network Services"},
        {"name": "SSH", "protocol": "TCP/UDP/SCTP", "tcp-portrange": "22", "udp-portrange": "", "category": "Remote Access"},
        {"name": "APP-8080", "protocol": "TCP/UDP/SCTP", "tcp-portrange": "8080", "udp-portrange": "", "category": "Custom"},
    ],
    "routes": [
        {"seq-num": 1, "dst": "0.0.0.0 0.0.0.0", "gateway": "200.10.20.1", "device": "wan1", "distance": 10, "priority": 1, "status": "enable", "comment": "Ruta por defecto ISP Principal"},
        {"seq-num": 2, "dst": "0.0.0.0 0.0.0.0", "gateway": "190.50.10.1", "device": "wan2", "distance": 20, "priority": 1, "status": "enable", "comment": "Ruta respaldo ISP Backup"},
        {"seq-num": 3, "dst": "10.20.0.0 255.255.0.0", "gateway": "10.10.0.254", "device": "internal", "distance": 10, "priority": 1, "status": "enable", "comment": "Red sucursales"},
    ],
    "dns": {
        "config": {
            "primary": "208.91.112.53",
            "secondary": "208.91.112.52",
            "protocol": "cleartext",
            "domain": ["corp.local"],
            "ip6-primary": "::",
            "ip6-secondary": "::",
        },
        "databases": [],
    },
    "sdwan": {
        "config": {
            "status": "enable",
            "load-balance-mode": "source-ip-based",
            "zones": [{"name": "virtual-wan-link"}],
            "members": [
                {"seq-num": 1, "interface": "wan1", "zone": "virtual-wan-link", "gateway": "200.10.20.1", "status": "enable"},
                {"seq-num": 2, "interface": "wan2", "zone": "virtual-wan-link", "gateway": "190.50.10.1", "status": "enable"},
            ],
            "service": [
                {"id": 1, "name": "Prefer_WAN1_Web", "mode": "priority", "status": "enable", "dst": [{"name": "all"}], "priority-members": [{"seq-num": 1}, {"seq-num": 2}]},
            ],
        },
        "members_status": [
            {"seq": 1, "interface": "wan1", "link": "up", "tx_bandwidth": 124000, "rx_bandwidth": 845000, "session": 312},
            {"seq": 2, "interface": "wan2", "link": "up", "tx_bandwidth": 18000, "rx_bandwidth": 42000, "session": 24},
        ],
        "health_checks": {
            "Internet": {
                "wan1": {"status": "up", "latency": 12.4, "jitter": 1.1, "packet_loss": 0.0},
                "wan2": {"status": "up", "latency": 28.9, "jitter": 3.4, "packet_loss": 0.0},
            }
        },
    },
    "policy_routes": [
        {
            "seq-num": 1,
            "input-device": [{"name": "internal"}],
            "src": [{"name": "LAN_10.10.0.0/24"}],
            "dst": [{"name": "all"}],
            "protocol": 6,
            "start-port": 443,
            "end-port": 443,
            "gateway": "200.10.20.1",
            "output-device": "wan1",
            "status": "enable",
            "comments": "Forzar HTTPS por ISP principal",
        }
    ],
    "ospf": {
        "config": {
            "router-id": "0.0.0.0",
            "abr-type": "cisco",
            "area": [],
            "network": [],
            "ospf-interface": [],
            "redistribute": [],
        },
        "neighbors": [],
    },
    "bgp": {
        "config": {
            "as": 0,
            "router-id": "0.0.0.0",
            "keepalive-timer": 60,
            "holdtime-timer": 180,
            "neighbor": [],
            "network": [],
            "redistribute": [],
        },
        "neighbors": [],
    },
    "routing_objects": {
        "prefix_lists": [
            {"name": "LAN_Prefixes", "rule": [{"id": 1, "prefix": "10.10.0.0 255.255.255.0", "action": "permit"}]},
        ],
        "route_maps": [],
        "access_lists": [
            {"name": "RFC1918_ACL", "rule": [{"id": 1, "prefix": "10.0.0.0 255.0.0.0", "action": "permit"}]},
        ],
    },
    "diagnostics": {
        "routing_table": [
            {"ip_version": 4, "type": "static", "ip_mask": "0.0.0.0/0", "distance": 10, "metric": 0, "gateway": "200.10.20.1", "interface": "wan1"},
            {"ip_version": 4, "type": "connect", "ip_mask": "10.10.0.0/24", "distance": 0, "metric": 0, "gateway": "0.0.0.0", "interface": "internal"},
        ],
        "arp_table": [
            {"ip": "10.10.0.10", "mac": "00:11:22:33:44:55", "interface": "internal", "age": 12},
        ],
    },
    "local_in_policies": [
        {
            "policyid": 1,
            "intf": [{"name": "wan1"}],
            "srcaddr": [{"name": "all"}],
            "dstaddr": [{"name": "all"}],
            "service": [{"name": "HTTPS"}],
            "action": "accept",
            "schedule": "always",
            "status": "enable",
            "comments": "Acceso administrativo HTTPS restringido",
        }
    ],
    "dos_policies": [
        {
            "policyid": 1,
            "interface": "wan1",
            "srcaddr": [{"name": "all"}],
            "dstaddr": [{"name": "all"}],
            "service": [{"name": "ALL"}],
            "status": "enable",
            "comments": "Proteccion DoS perimetral WAN1",
        }
    ],
    "webfilter": [
        {"name": "default", "feature-set": "flow", "comment": "Default web filtering profile"},
        {"name": "monitor-all", "feature-set": "flow", "comment": "Monitor all web traffic"},
    ],
    "app_control": [
        {"name": "default", "other-application-action": "pass", "other-application-log": "disable", "comment": "Default application control"},
        {"name": "block-high-risk", "other-application-action": "pass", "other-application-log": "enable", "comment": "Block high risk apps"},
    ],
    "ssl_ssh": [
        {"name": "certificate-inspection", "ssl": {"inspect-all": "certificate-inspection"}, "comment": "Read-only SSL header inspection"},
        {"name": "deep-inspection", "ssl": {"inspect-all": "deep-inspection"}, "comment": "Full SSL/SSH inspection"},
    ],
}


class FortiGateReadOnlyClient:
    """Read-only client for FortiOS REST API v2 with automatic demo fallback."""

    def __init__(
        self,
        host: str = "",
        api_token: str = "",
        vdom: str = "root",
        verify_ssl: bool = False,
        demo_mode: bool = True,
    ):
        self.host = (host or "").strip().rstrip("/")
        self.api_token = (api_token or "").strip()
        self.vdom = (vdom or "root").strip()
        self.verify_ssl = bool(verify_ssl)
        self.demo_mode = bool(demo_mode) or not (self.host and self.api_token)

    @property
    def mode(self) -> str:
        return "demo" if self.demo_mode else "live"

    def _base_url(self) -> str:
        if self.host.startswith("http://") or self.host.startswith("https://"):
            return self.host
        return f"https://{self.host}"

    async def _get(self, path: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        url = f"{self._base_url()}{path}"
        headers = {"Authorization": f"Bearer {self.api_token}"}
        query = {"vdom": self.vdom}
        if params:
            query.update(params)

        async with httpx.AsyncClient(verify=self.verify_ssl, timeout=8.0) as client:
            resp = await client.get(url, headers=headers, params=query)
            resp.raise_for_status()
            return resp.json()

    async def get_system_status(self) -> Dict[str, Any]:
        if self.demo_mode:
            return {**DEMO_DATA["system_status"], "vdom": self.vdom, "mode": "demo"}
        data = await self._get("/api/v2/monitor/system/status")
        results = data.get("results", {})
        return {
            "hostname": results.get("hostname", self.host),
            "serial": data.get("serial", results.get("serial", "")),
            "version": data.get("version", results.get("version", "")),
            "build": data.get("build", results.get("build", "")),
            "vdom": self.vdom,
            "model_name": results.get("model_name", "FortiGate"),
            "mode": "live",
        }

    async def get_policies(self) -> List[Dict[str, Any]]:
        if self.demo_mode:
            return DEMO_DATA["policies"]
        data = await self._get("/api/v2/cmdb/firewall/policy")
        return data.get("results", [])

    async def get_interfaces(self) -> List[Dict[str, Any]]:
        if self.demo_mode:
            return DEMO_DATA["interfaces"]
        data = await self._get("/api/v2/cmdb/system/interface")
        return data.get("results", [])

    async def get_addresses(self) -> List[Dict[str, Any]]:
        if self.demo_mode:
            return DEMO_DATA["addresses"]
        data = await self._get("/api/v2/cmdb/firewall/address")
        return data.get("results", [])

    async def get_services(self) -> List[Dict[str, Any]]:
        if self.demo_mode:
            return DEMO_DATA["services"]
        data = await self._get("/api/v2/cmdb/firewall.service/custom")
        return data.get("results", [])

    async def _get_optional(self, path: str, default: Any) -> Any:
        try:
            data = await self._get(path)
            res = data.get("results")
            return default if res is None else res
        except Exception:
            return default

    async def get_routes(self) -> List[Dict[str, Any]]:
        if self.demo_mode:
            return DEMO_DATA["routes"]
        data = await self._get("/api/v2/cmdb/router/static")
        return data.get("results", [])

    async def get_dns(self) -> Dict[str, Any]:
        if self.demo_mode:
            return DEMO_DATA["dns"]
        config = await self._get_optional("/api/v2/cmdb/system/dns", {})
        databases = await self._get_optional("/api/v2/cmdb/system/dns-database", [])
        return {"config": config, "databases": databases}

    async def get_sdwan(self) -> Dict[str, Any]:
        if self.demo_mode:
            return DEMO_DATA["sdwan"]
        config = await self._get_optional("/api/v2/cmdb/system/sdwan", {})
        members_status = await self._get_optional("/api/v2/monitor/virtual-wan/members", [])
        health_checks = await self._get_optional("/api/v2/monitor/virtual-wan/health-check", {})
        return {
            "config": config,
            "members_status": members_status,
            "health_checks": health_checks,
        }

    async def get_policy_routes(self) -> List[Dict[str, Any]]:
        if self.demo_mode:
            return DEMO_DATA["policy_routes"]
        data = await self._get("/api/v2/cmdb/router/policy")
        return data.get("results", [])

    async def get_ospf(self) -> Dict[str, Any]:
        if self.demo_mode:
            return DEMO_DATA["ospf"]
        config = await self._get_optional("/api/v2/cmdb/router/ospf", {})
        neighbors = await self._get_optional("/api/v2/monitor/router/ospf/neighbors", [])
        return {"config": config, "neighbors": neighbors}

    async def get_bgp(self) -> Dict[str, Any]:
        if self.demo_mode:
            return DEMO_DATA["bgp"]
        config = await self._get_optional("/api/v2/cmdb/router/bgp", {})
        neighbors = await self._get_optional("/api/v2/monitor/router/bgp/neighbors", [])
        return {"config": config, "neighbors": neighbors}

    async def get_routing_objects(self) -> Dict[str, Any]:
        if self.demo_mode:
            return DEMO_DATA["routing_objects"]
        prefix_lists = await self._get_optional("/api/v2/cmdb/router/prefix-list", [])
        route_maps = await self._get_optional("/api/v2/cmdb/router/route-map", [])
        access_lists = await self._get_optional("/api/v2/cmdb/router/access-list", [])
        return {
            "prefix_lists": prefix_lists,
            "route_maps": route_maps,
            "access_lists": access_lists,
        }

    async def get_diagnostics(self) -> Dict[str, Any]:
        if self.demo_mode:
            return DEMO_DATA["diagnostics"]
        routing_table = await self._get_optional("/api/v2/monitor/router/ipv4", [])
        arp_table = await self._get_optional("/api/v2/monitor/network/arp", [])
        return {
            "routing_table": routing_table,
            "arp_table": arp_table,
        }

    async def get_local_in_policies(self) -> List[Dict[str, Any]]:
        if self.demo_mode:
            return DEMO_DATA["local_in_policies"]
        data = await self._get("/api/v2/cmdb/firewall/local-in-policy")
        return data.get("results", [])

    async def get_dos_policies(self) -> List[Dict[str, Any]]:
        if self.demo_mode:
            return DEMO_DATA["dos_policies"]
        data = await self._get("/api/v2/cmdb/firewall/DoS-policy")
        return data.get("results", [])

    async def get_webfilter_profiles(self) -> List[Dict[str, Any]]:
        if self.demo_mode:
            return DEMO_DATA["webfilter"]
        data = await self._get("/api/v2/cmdb/webfilter/profile")
        return data.get("results", [])

    async def get_app_control_lists(self) -> List[Dict[str, Any]]:
        if self.demo_mode:
            return DEMO_DATA["app_control"]
        data = await self._get("/api/v2/cmdb/application/list")
        return data.get("results", [])

    async def get_ssl_ssh_profiles(self) -> List[Dict[str, Any]]:
        if self.demo_mode:
            return DEMO_DATA["ssl_ssh"]
        data = await self._get("/api/v2/cmdb/firewall/ssl-ssh-profile")
        return data.get("results", [])

    async def get_overview(self) -> Dict[str, Any]:
        status = await self.get_system_status()
        counts: Dict[str, int] = {}
        for key, fn in (
            ("policies", self.get_policies),
            ("interfaces", self.get_interfaces),
            ("addresses", self.get_addresses),
            ("services", self.get_services),
            ("routes", self.get_routes),
        ):
            try:
                counts[key] = len(await fn())
            except Exception:
                counts[key] = 0
        return {
            "mode": self.mode,
            "read_only": True,
            "system": status,
            "counts": counts,
        }
