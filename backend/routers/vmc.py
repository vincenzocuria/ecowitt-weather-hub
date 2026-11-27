"""API dell'automazione intelligente delle VMC."""
import re

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from backend.vmc_automation import save_config, vmc_automation

router = APIRouter(tags=["VMC"])
_FAN_RE = re.compile(r"^fan\.[a-z0-9_]+$")


@router.get("/api/vmc/automation")
def api_vmc_automation_all():
    """Stato e impostazioni dell'automazione per ogni VMC."""
    return {"fans": {d["raw_id"]: {"name": d["name"], **vmc_automation.status(d["raw_id"])} for d in vmc_automation.fans()}}


@router.get("/api/vmc/automation/{entity_id}")
def api_vmc_automation_get(entity_id: str):
    if not _FAN_RE.match(entity_id):
        return JSONResponse({"error": "entity_id non valido"}, status_code=400)
    return vmc_automation.status(entity_id)


@router.post("/api/vmc/automation/{entity_id}")
async def api_vmc_automation_save(entity_id: str, request: Request):
    """Salva le impostazioni; accendendo l'automazione la ventola viene subito portata nella modalità giusta."""
    if not _FAN_RE.match(entity_id):
        return JSONResponse({"error": "entity_id non valido"}, status_code=400)
    try:
        body = await request.json()
    except Exception:
        body = {}
    if not isinstance(body, dict):
        return JSONResponse({"error": "Payload non valido"}, status_code=400)
    save_config(entity_id, body)
    vmc_automation.resume(entity_id)
    await vmc_automation.tick()
    return {"success": True, **vmc_automation.status(entity_id)}


@router.post("/api/vmc/automation/{entity_id}/resume")
async def api_vmc_automation_resume(entity_id: str):
    """Toglie la pausa dopo un cambio manuale e riapplica subito la modalità giusta."""
    if not _FAN_RE.match(entity_id):
        return JSONResponse({"error": "entity_id non valido"}, status_code=400)
    vmc_automation.resume(entity_id)
    await vmc_automation.tick()
    return {"success": True, **vmc_automation.status(entity_id)}
