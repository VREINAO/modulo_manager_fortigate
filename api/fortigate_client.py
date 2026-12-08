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

    async def get_routes(self) -> List[Dict[str, Any]]:
        if self.demo_mode:
            return DEMO_DATA["routes"]
        data = await self._get("/api/v2/cmdb/router/static")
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
