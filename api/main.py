import os
import json
import asyncio
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from fortigate_client import FortiGateReadOnlyClient

DATA_DIR = os.getenv("DATA_DIR", "/app/data")
CONFIG_FILE = os.path.join(DATA_DIR, "config.json")
TUNNEL_STATUS_FILE = os.path.join(DATA_DIR, "tunnel_status.json")
Path(DATA_DIR).mkdir(parents=True, exist_ok=True)

app = FastAPI(
    title="Manager Fortigate - Read-Only API Module",
    version="1.1.0",
    description="Módulo on-premise para consultar la configuración de 1 FortiGate vía REST API (modo solo lectura) con soporte de túnel inverso Chisel.",
)

templates = Jinja2Templates(directory="templates")


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw.strip())
    except ValueError:
        return default


def load_config() -> Dict[str, Any]:
    default_tunnel: Dict[str, Any] = {
        "enabled": False,
        "server_url": os.getenv("CHISEL_SERVER_URL", "").strip().rstrip("/"),
        "auth": os.getenv("CHISEL_AUTH", "").strip(),
        "remote_port": _env_int("TUNNEL_REMOTE_PORT", 0),
        "local_target": os.getenv("TUNNEL_LOCAL_TARGET", "api:8080").strip() or "api:8080",
        "keepalive": os.getenv("TUNNEL_KEEPALIVE", "25s").strip() or "25s",
        "endpoint_url": "",
    }
    defaults: Dict[str, Any] = {
        "device_name": os.getenv("DEVICE_NAME", "FortiGate-OnPrem-01"),
        "location": os.getenv("DEVICE_LOCATION", "On-Premise"),
        "fortigate_host": os.getenv("FORTIGATE_HOST", ""),
        "fortigate_api_token": os.getenv("FORTIGATE_API_TOKEN", ""),
        "fortigate_vdom": os.getenv("FORTIGATE_VDOM", "root"),
        "verify_ssl": _env_bool("FORTIGATE_VERIFY_SSL", False),
        "demo_mode": _env_bool("DEMO_MODE", True),
        "manager_url": os.getenv("MANAGER_URL", "http://host.docker.internal:8000"),
        "connection_mode": os.getenv("CONNECTION_MODE", "tunnel"),
        "endpoint_url": os.getenv("SELF_ENDPOINT_URL", "http://universal_manager_fortigate_api:8080"),
        "device_id": "",
        "enrolled": False,
        "tunnel": default_tunnel,
    }
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f)
            saved_tunnel = saved.get("tunnel") if isinstance(saved.get("tunnel"), dict) else {}
            defaults.update(saved)
            defaults["tunnel"] = {**default_tunnel, **saved_tunnel}
        except Exception:
            pass
    return defaults


def save_config(cfg: Dict[str, Any]) -> None:
    tmp_file = f"{CONFIG_FILE}.tmp"
    with open(tmp_file, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
    os.replace(tmp_file, CONFIG_FILE)


def read_tunnel_status() -> Dict[str, Any]:
    default_status: Dict[str, Any] = {
        "state": "disabled",
        "server_url": "",
        "remote_port": 0,
        "local_target": "api:8080",
        "last_error": "",
        "pid": 0,
        "updated_at": "",
    }
    if os.path.exists(TUNNEL_STATUS_FILE):
        try:
            with open(TUNNEL_STATUS_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f)
            if isinstance(saved, dict):
                default_status.update(saved)
        except Exception:
            pass
    return default_status


def sanitize_config(cfg: Dict[str, Any]) -> Dict[str, Any]:
    tunnel = dict(cfg.get("tunnel") or {})
    has_tunnel_auth = bool(tunnel.get("auth"))
    tunnel["has_auth"] = has_tunnel_auth
    tunnel["auth"] = ""
    return {
        **cfg,
        "has_token": bool(cfg.get("fortigate_api_token")),
        "fortigate_api_token": "",
        "tunnel": tunnel,
    }


async def _notify_manager_ping(manager_url: str, device_id: str, delay_seconds: float = 4.0) -> None:
    """Espera brevemente a que el sidecar Chisel establezca el túnel y avisa al Plano de Control."""
    if not manager_url or not device_id:
        return
    await asyncio.sleep(delay_seconds)
    for attempt in range(3):
        try:
            async with httpx.AsyncClient(timeout=8.0) as http:
                resp = await http.post(f"{manager_url}/api/devices/{device_id}/ping")
                if resp.status_code == 200 and resp.json().get("status") == "online":
                    return
        except Exception:
            pass
        await asyncio.sleep(3.0 * (attempt + 1))


def get_client(cfg: Optional[Dict[str, Any]] = None) -> FortiGateReadOnlyClient:
    c = cfg or load_config()
    return FortiGateReadOnlyClient(
        host=c.get("fortigate_host", ""),
        api_token=c.get("fortigate_api_token", ""),
        vdom=c.get("fortigate_vdom", "root"),
        verify_ssl=c.get("verify_ssl", False),
        demo_mode=c.get("demo_mode", True),
    )


class SettingsPayload(BaseModel):
    device_name: str
    location: Optional[str] = "On-Premise"
    fortigate_host: Optional[str] = ""
    fortigate_api_token: Optional[str] = None
    fortigate_vdom: Optional[str] = "root"
    verify_ssl: Optional[bool] = False
    demo_mode: Optional[bool] = True
    manager_url: Optional[str] = "http://host.docker.internal:8000"
    connection_mode: Optional[str] = "tunnel"
    endpoint_url: Optional[str] = "http://universal_manager_fortigate_api:8080"
    tunnel_server_url: Optional[str] = None
    tunnel_auth: Optional[str] = None
    tunnel_remote_port: Optional[int] = None
    tunnel_enabled: Optional[bool] = None
    tunnel_keepalive: Optional[str] = None


class EnrollPayload(BaseModel):
    manager_url: Optional[str] = None
    enrollment_token: str
    connection_mode: Optional[str] = "tunnel"
    endpoint_url: Optional[str] = None
    tunnel_server_url: Optional[str] = None


@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    cfg = load_config()
    safe_cfg = sanitize_config(cfg)
    tunnel_status = read_tunnel_status()
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={"request": request, "config": safe_cfg, "tunnel_status": tunnel_status},
    )


@app.get("/health")
async def health():
    cfg = load_config()
    client = get_client(cfg)
    tunnel = cfg.get("tunnel") or {}
    t_status = read_tunnel_status()
    return {
        "status": "ok",
        "service": "modulo-manager-fortigate",
        "vendor": "fortigate",
        "module_type": "manager_fortigate",
        "read_only": True,
        "mode": client.mode,
        "connection_mode": cfg.get("connection_mode", "tunnel"),
        "tunnel_state": t_status.get("state", "disabled"),
        "tunnel_remote_port": tunnel.get("remote_port", 0),
        "vdom": client.vdom,
        "timestamp": datetime.utcnow().isoformat(),
    }


@app.get("/api/info")
async def get_info():
    cfg = load_config()
    client = get_client(cfg)
    tunnel = cfg.get("tunnel") or {}
    t_status = read_tunnel_status()
    try:
        system = await client.get_system_status()
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Error consultando FortiGate: {e}")

    return {
        "device_name": cfg.get("device_name"),
        "location": cfg.get("location"),
        "vendor": "fortigate",
        "module_type": "manager_fortigate",
        "read_only": True,
        "mode": client.mode,
        "connection_mode": cfg.get("connection_mode", "tunnel"),
        "tunnel_state": t_status.get("state", "disabled"),
        "tunnel_port": tunnel.get("remote_port", 0) or None,
        "fortigate_host": cfg.get("fortigate_host") or "demo-fortigate",
        "vdom": client.vdom,
        "system": system,
        "enrolled": cfg.get("enrolled", False),
        "device_id": cfg.get("device_id", ""),
    }


@app.get("/api/settings")
async def get_settings():
    cfg = load_config()
    return sanitize_config(cfg)


@app.post("/api/settings")
async def update_settings(payload: SettingsPayload):
    cfg = load_config()
    cfg["device_name"] = payload.device_name.strip() or cfg["device_name"]
    cfg["location"] = (payload.location or "").strip()
    cfg["fortigate_host"] = (payload.fortigate_host or "").strip()
    if payload.fortigate_api_token is not None and payload.fortigate_api_token.strip() != "":
        cfg["fortigate_api_token"] = payload.fortigate_api_token.strip()
    cfg["fortigate_vdom"] = (payload.fortigate_vdom or "root").strip()
    cfg["verify_ssl"] = bool(payload.verify_ssl)
    cfg["demo_mode"] = bool(payload.demo_mode)
    if payload.manager_url:
        cfg["manager_url"] = payload.manager_url.strip().rstrip("/")
    if payload.connection_mode in ("tunnel", "direct"):
        cfg["connection_mode"] = payload.connection_mode
    if payload.endpoint_url:
        cfg["endpoint_url"] = payload.endpoint_url.strip().rstrip("/")

    tunnel = dict(cfg.get("tunnel") or {})
    if payload.tunnel_server_url is not None:
        tunnel["server_url"] = payload.tunnel_server_url.strip().rstrip("/")
    if payload.tunnel_auth is not None and payload.tunnel_auth.strip() != "":
        tunnel["auth"] = payload.tunnel_auth.strip()
    if payload.tunnel_remote_port is not None:
        tunnel["remote_port"] = max(0, int(payload.tunnel_remote_port))
    if payload.tunnel_enabled is not None:
        tunnel["enabled"] = bool(payload.tunnel_enabled)
    if payload.tunnel_keepalive is not None and payload.tunnel_keepalive.strip() != "":
        tunnel["keepalive"] = payload.tunnel_keepalive.strip()
    cfg["tunnel"] = tunnel

    save_config(cfg)
    return {"status": "ok", "mode": get_client(cfg).mode, "connection_mode": cfg["connection_mode"]}


@app.get("/api/tunnel/status")
async def get_tunnel_status():
    cfg = load_config()
    tunnel = dict(cfg.get("tunnel") or {})
    status = read_tunnel_status()
    return {
        "connection_mode": cfg.get("connection_mode", "tunnel"),
        "enabled": bool(tunnel.get("enabled", False)),
        "server_url": tunnel.get("server_url", ""),
        "has_auth": bool(tunnel.get("auth")),
        "remote_port": tunnel.get("remote_port", 0),
        "local_target": tunnel.get("local_target", "api:8080"),
        "keepalive": tunnel.get("keepalive", "25s"),
        "endpoint_url": tunnel.get("endpoint_url", ""),
        "runtime": status,
    }


@app.post("/api/tunnel/disconnect")
async def disconnect_tunnel():
    cfg = load_config()
    tunnel = dict(cfg.get("tunnel") or {})
    tunnel["enabled"] = False
    cfg["tunnel"] = tunnel
    save_config(cfg)
    return {"status": "ok", "enabled": False}


@app.post("/api/enroll")
async def enroll_with_manager(payload: EnrollPayload):
    cfg = load_config()
    manager_url = (payload.manager_url or cfg.get("manager_url") or "").strip().rstrip("/")
    if not manager_url:
        raise HTTPException(status_code=400, detail="Debe especificar la URL del Plano de Control.")

    mode = (payload.connection_mode or cfg.get("connection_mode") or "tunnel").strip().lower()
    if mode not in ("tunnel", "direct"):
        raise HTTPException(status_code=400, detail="Modo de conexión inválido. Use 'tunnel' o 'direct'.")

    endpoint_url = (payload.endpoint_url or cfg.get("endpoint_url") or "").strip().rstrip("/")
    client = get_client(cfg)
    try:
        system = await client.get_system_status()
    except Exception:
        system = {}

    tunnel_cfg = dict(cfg.get("tunnel") or {})
    enroll_body: Dict[str, Any] = {
        "token": payload.enrollment_token.strip(),
        "device_name": cfg.get("device_name", "FortiGate-OnPrem-01"),
        "vendor": "fortigate",
        "module_type": "manager_fortigate",
        "connection_mode": mode,
        "endpoint_url": "" if mode == "tunnel" else endpoint_url,
        "local_target": tunnel_cfg.get("local_target", "api:8080"),
        "location": cfg.get("location", "On-Premise"),
        "fortigate_host": cfg.get("fortigate_host") or "demo-fortigate",
        "fortigate_serial": system.get("serial", ""),
        "fortigate_version": system.get("version", ""),
        "vdom": client.vdom,
    }
    if cfg.get("device_id"):
        enroll_body["device_id"] = cfg["device_id"]

    try:
        async with httpx.AsyncClient(timeout=8.0) as http:
            resp = await http.post(f"{manager_url}/api/devices/enroll", json=enroll_body)
            if resp.status_code != 200:
                raise HTTPException(status_code=resp.status_code, detail=resp.text)
            data = resp.json()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"No se pudo conectar al Plano de Control: {e}")

    cfg["manager_url"] = manager_url
    cfg["connection_mode"] = mode
    cfg["enrolled"] = True
    cfg["device_id"] = data.get("device_id", "")

    if mode == "tunnel":
        assigned = data.get("tunnel") or {}
        override_server = (payload.tunnel_server_url or "").strip().rstrip("/")
        tunnel_cfg["enabled"] = bool(assigned.get("enabled", True))
        tunnel_cfg["server_url"] = (
            override_server
            or (assigned.get("server_url") or "").strip().rstrip("/")
            or tunnel_cfg.get("server_url", "")
        )
        if assigned.get("auth"):
            tunnel_cfg["auth"] = str(assigned["auth"]).strip()
        if assigned.get("remote_port"):
            tunnel_cfg["remote_port"] = int(assigned["remote_port"])
        if assigned.get("local_target"):
            tunnel_cfg["local_target"] = str(assigned["local_target"]).strip()
        if assigned.get("keepalive"):
            tunnel_cfg["keepalive"] = str(assigned["keepalive"]).strip()
        if assigned.get("endpoint_url"):
            tunnel_cfg["endpoint_url"] = str(assigned["endpoint_url"]).strip().rstrip("/")
            cfg["endpoint_url"] = tunnel_cfg["endpoint_url"]
        cfg["tunnel"] = tunnel_cfg
        save_config(cfg)
        asyncio.create_task(_notify_manager_ping(manager_url, cfg["device_id"]))
    else:
        tunnel_cfg["enabled"] = False
        cfg["tunnel"] = tunnel_cfg
        cfg["endpoint_url"] = data.get("endpoint_url") or endpoint_url
        save_config(cfg)

    return data


# ----------------------------------------------------------------------------
# Endpoints FortiGate SOLO LECTURA
# ----------------------------------------------------------------------------
@app.get("/api/fortigate/overview")
async def fg_overview():
    client = get_client()
    try:
        return await client.get_overview()
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Error leyendo overview FortiGate: {e}")


@app.get("/api/fortigate/policies")
async def fg_policies():
    client = get_client()
    try:
        items = await client.get_policies()
        return {"mode": client.mode, "read_only": True, "total": len(items), "items": items}
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Error leyendo politicas FortiGate: {e}")


@app.get("/api/fortigate/interfaces")
async def fg_interfaces():
    client = get_client()
    try:
        items = await client.get_interfaces()
        return {"mode": client.mode, "read_only": True, "total": len(items), "items": items}
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Error leyendo interfaces FortiGate: {e}")


@app.get("/api/fortigate/addresses")
async def fg_addresses():
    client = get_client()
    try:
        items = await client.get_addresses()
        return {"mode": client.mode, "read_only": True, "total": len(items), "items": items}
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Error leyendo objetos de direccion FortiGate: {e}")


@app.get("/api/fortigate/services")
async def fg_services():
    client = get_client()
    try:
        items = await client.get_services()
        return {"mode": client.mode, "read_only": True, "total": len(items), "items": items}
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Error leyendo servicios FortiGate: {e}")


@app.get("/api/fortigate/routes")
async def fg_routes():
    client = get_client()
    try:
        items = await client.get_routes()
        return {"mode": client.mode, "read_only": True, "total": len(items), "items": items}
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Error leyendo rutas estaticas FortiGate: {e}")


@app.get("/api/fortigate/dns")
async def fg_dns():
    client = get_client()
    try:
        data = await client.get_dns()
        return {"mode": client.mode, "read_only": True, **data}
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Error leyendo DNS FortiGate: {e}")


@app.get("/api/fortigate/sdwan")
async def fg_sdwan():
    client = get_client()
    try:
        data = await client.get_sdwan()
        return {"mode": client.mode, "read_only": True, **data}
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Error leyendo SD-WAN FortiGate: {e}")


@app.get("/api/fortigate/policy-routes")
async def fg_policy_routes():
    client = get_client()
    try:
        items = await client.get_policy_routes()
        return {"mode": client.mode, "read_only": True, "total": len(items), "items": items}
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Error leyendo policy routes FortiGate: {e}")


@app.get("/api/fortigate/ospf")
async def fg_ospf():
    client = get_client()
    try:
        data = await client.get_ospf()
        return {"mode": client.mode, "read_only": True, **data}
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Error leyendo OSPF FortiGate: {e}")


@app.get("/api/fortigate/bgp")
async def fg_bgp():
    client = get_client()
    try:
        data = await client.get_bgp()
        return {"mode": client.mode, "read_only": True, **data}
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Error leyendo BGP FortiGate: {e}")


@app.get("/api/fortigate/routing-objects")
async def fg_routing_objects():
    client = get_client()
    try:
        data = await client.get_routing_objects()
        return {"mode": client.mode, "read_only": True, **data}
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Error leyendo routing objects FortiGate: {e}")


@app.get("/api/fortigate/diagnostics")
async def fg_diagnostics():
    client = get_client()
    try:
        data = await client.get_diagnostics()
        return {"mode": client.mode, "read_only": True, **data}
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Error leyendo diagnostics FortiGate: {e}")


@app.get("/api/fortigate/local-in-policies")
async def fg_local_in_policies():
    client = get_client()
    try:
        items = await client.get_local_in_policies()
        return {"mode": client.mode, "read_only": True, "total": len(items), "items": items}
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Error leyendo Local-In policies FortiGate: {e}")


@app.get("/api/fortigate/dos-policies")
async def fg_dos_policies():
    client = get_client()
    try:
        items = await client.get_dos_policies()
        return {"mode": client.mode, "read_only": True, "total": len(items), "items": items}
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Error leyendo DoS policies FortiGate: {e}")


@app.get("/api/fortigate/webfilter")
async def fg_webfilter():
    client = get_client()
    try:
        items = await client.get_webfilter_profiles()
        return {"mode": client.mode, "read_only": True, "total": len(items), "items": items}
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Error leyendo Web Filter FortiGate: {e}")


@app.get("/api/fortigate/app-control")
async def fg_app_control():
    client = get_client()
    try:
        items = await client.get_app_control_lists()
        return {"mode": client.mode, "read_only": True, "total": len(items), "items": items}
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Error leyendo Application Control FortiGate: {e}")


@app.get("/api/fortigate/ssl-ssh")
async def fg_ssl_ssh():
    client = get_client()
    try:
        items = await client.get_ssl_ssh_profiles()
        return {"mode": client.mode, "read_only": True, "total": len(items), "items": items}
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Error leyendo SSL/SSH Inspection FortiGate: {e}")
