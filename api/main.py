import os
import json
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
Path(DATA_DIR).mkdir(parents=True, exist_ok=True)

app = FastAPI(
    title="Manager Fortigate - Read-Only API Module",
    version="1.0.0",
    description="Módulo on-premise para consultar la configuración de 1 FortiGate vía REST API (modo solo lectura).",
)

templates = Jinja2Templates(directory="templates")


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def load_config() -> Dict[str, Any]:
    defaults: Dict[str, Any] = {
        "device_name": os.getenv("DEVICE_NAME", "FortiGate-OnPrem-01"),
        "location": os.getenv("DEVICE_LOCATION", "On-Premise"),
        "fortigate_host": os.getenv("FORTIGATE_HOST", ""),
        "fortigate_api_token": os.getenv("FORTIGATE_API_TOKEN", ""),
        "fortigate_vdom": os.getenv("FORTIGATE_VDOM", "root"),
        "verify_ssl": _env_bool("FORTIGATE_VERIFY_SSL", False),
        "demo_mode": _env_bool("DEMO_MODE", True),
        "manager_url": os.getenv("MANAGER_URL", "http://universal_manager_web:8000"),
        "endpoint_url": os.getenv("SELF_ENDPOINT_URL", "http://universal_manager_fortigate_api:8080"),
        "device_id": "",
        "enrolled": False,
    }
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f)
            defaults.update(saved)
        except Exception:
            pass
    return defaults


def save_config(cfg: Dict[str, Any]) -> None:
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)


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
    manager_url: Optional[str] = "http://universal_manager_web:8000"
    endpoint_url: Optional[str] = "http://universal_manager_fortigate_api:8080"


class EnrollPayload(BaseModel):
    manager_url: Optional[str] = None
    enrollment_token: str
    endpoint_url: Optional[str] = None


@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    cfg = load_config()
    safe_cfg = {**cfg, "has_token": bool(cfg.get("fortigate_api_token")), "fortigate_api_token": ""}
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={"request": request, "config": safe_cfg},
    )


@app.get("/health")
async def health():
    cfg = load_config()
    client = get_client(cfg)
    return {
        "status": "ok",
        "service": "modulo-manager-fortigate",
        "vendor": "fortigate",
        "module_type": "manager_fortigate",
        "read_only": True,
        "mode": client.mode,
        "vdom": client.vdom,
        "timestamp": datetime.utcnow().isoformat(),
    }


@app.get("/api/info")
async def get_info():
    cfg = load_config()
    client = get_client(cfg)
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
        "fortigate_host": cfg.get("fortigate_host") or "demo-fortigate",
        "vdom": client.vdom,
        "system": system,
        "enrolled": cfg.get("enrolled", False),
        "device_id": cfg.get("device_id", ""),
    }


@app.get("/api/settings")
async def get_settings():
    cfg = load_config()
    return {
        **cfg,
        "has_token": bool(cfg.get("fortigate_api_token")),
        "fortigate_api_token": "",
    }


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
    if payload.endpoint_url:
        cfg["endpoint_url"] = payload.endpoint_url.strip().rstrip("/")
    save_config(cfg)
    return {"status": "ok", "mode": get_client(cfg).mode}


@app.post("/api/enroll")
async def enroll_with_manager(payload: EnrollPayload):
    cfg = load_config()
    manager_url = (payload.manager_url or cfg.get("manager_url") or "").strip().rstrip("/")
    if not manager_url:
        raise HTTPException(status_code=400, detail="Debe especificar la URL del Plano de Control.")

    endpoint_url = (payload.endpoint_url or cfg.get("endpoint_url") or "").strip().rstrip("/")
    client = get_client(cfg)
    try:
        system = await client.get_system_status()
    except Exception:
        system = {}

    enroll_body = {
        "token": payload.enrollment_token.strip(),
        "device_name": cfg.get("device_name", "FortiGate-OnPrem-01"),
        "vendor": "fortigate",
        "module_type": "manager_fortigate",
        "endpoint_url": endpoint_url,
        "location": cfg.get("location", "On-Premise"),
        "fortigate_host": cfg.get("fortigate_host") or "demo-fortigate",
        "fortigate_serial": system.get("serial", ""),
        "fortigate_version": system.get("version", ""),
        "vdom": client.vdom,
    }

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
    cfg["endpoint_url"] = endpoint_url
    cfg["enrolled"] = True
    cfg["device_id"] = data.get("device_id", "")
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
