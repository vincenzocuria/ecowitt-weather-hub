from __future__ import annotations
import os
import sys
import hmac
import asyncio
import logging
from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse, FileResponse
import uvicorn
from backend.helpers.security import install_token_redaction, request_is_https

# Assicura che la root del progetto sia sempre nel PYTHONPATH
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.config import settings
from backend.alert_engine import engine
from backend.notifier import notifier
from backend.database import (
    get_latest_reading, get_latest_energy, get_recent_rain_totals
)
from backend.forecast_service import forecast_service
from backend.aton_service import aton_service
from backend.thinq_service import thinq_service
from backend.homeassistant_service import homeassistant_service
from backend.device_scheduler import device_scheduler

# Routers modulari
from backend.routers.weather import router as weather_router, build_analytics_context, process_weather_data
from backend.routers.alerts import router as alerts_router
from backend.routers.energy import router as energy_router
from backend.routers.devices import router as devices_router
from backend.routers.system import router as system_router
from backend.routers.views import router as views_router, templates
from backend.routers.routines import router as routines_router
from backend.routines import routine_runner
from backend.routers.vmc import router as vmc_router
from backend.vmc_automation import vmc_automation

# Setup Logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
install_token_redaction()
logger = logging.getLogger("weather_hub")

# Background Watchdog, Daily Digest, Evening Energy Digest & Nightly DB Maintenance Loop
async def watchdog_worker():
    logger.info("[WATCHDOG] Station Offline Watchdog, Daily Digest, Energy Report & Smart Automations loop attivato")
    while True:
        try:
            # Esegue controlli bloccanti di I/O (DPC, Open-Meteo, DB compattazione) in thread pool per non bloccare l'event loop di FastAPI
            await asyncio.to_thread(engine.check_offline_watchdog)
            await asyncio.to_thread(engine.check_rain_forecast)
            await asyncio.to_thread(engine.check_forecast_hazards)
            await asyncio.to_thread(engine.check_civil_protection_alerts)
            await asyncio.to_thread(engine.check_daily_digest)
            await asyncio.to_thread(engine.check_monthly_digest)
            await asyncio.to_thread(engine.check_evening_energy_digest)
            await asyncio.to_thread(engine.check_nightly_maintenance)
            await asyncio.to_thread(notifier.flush_deferred_summary)

            # Automazioni intelligenti Presenza Smartphone, Elettrodomestici, Clima & Solare via Home Assistant
            latest_w = await asyncio.to_thread(get_latest_reading) or {}
            latest_e = aton_service.latest_data or await asyncio.to_thread(get_latest_energy) or {}
            # build_analytics_context può interrogare Open-Meteo (qualità aria): fuori dall'event loop
            an_ctx = await asyncio.to_thread(build_analytics_context, latest_w)
            ha_sum = homeassistant_service.get_summary(latest_e, an_ctx.get("laundry") if an_ctx else None)
            await asyncio.to_thread(engine.evaluate_smartthings_automations, ha_sum, latest_w, latest_e)

            # Automazioni Climatizzatori (Fujitsu FGLair, LG ThinQ - Spegnimento/Accensione Autonoma & Notifiche)
            all_climates = []
            if settings.HASS_ENABLED and homeassistant_service.enabled:
                all_climates.extend(homeassistant_service.parse_climate_data())
            elif settings.LG_THINQ_ENABLED:
                all_climates.extend(thinq_service.get_cached_devices())

            if all_climates:
                await engine.evaluate_climate_automations(
                    all_climates,
                    latest_w,
                    latest_e,
                    ha_sum.get("presence") if ha_sum else None
                )

        except Exception as e:
            logger.error(f"Errore nel watchdog worker: {e}")

        # Irrigazione in un blocco separato: un errore nelle fasi precedenti non deve mai
        # impedire al watchdog di sicurezza di chiudere l'elettrovalvola.
        try:
            latest_w = await asyncio.to_thread(get_latest_reading) or {}
            # Automazioni Irrigazione Intelligente (WH51 + Elettrovalvola Home Assistant + Meteo Predittivo)
            fc_rain = 0.0
            try:
                fc_data = await asyncio.to_thread(forecast_service.fetch_open_meteo) or {}
                fc_rain = float(fc_data.get("rain_24h_sum", 0.0) or 0.0)
            except Exception:
                pass
            recent_rain_mm = 0.0
            try:
                recent_r = await asyncio.to_thread(get_recent_rain_totals) or {}
                recent_rain_mm = float(recent_r.get("rain_48h", 0.0) or 0.0)
            except Exception:
                pass
            await engine.evaluate_smart_irrigation_automations(
                weather_data=latest_w,
                forecast_rain_24h_mm=fc_rain,
                recent_rain_48h_mm=recent_rain_mm
            )
        except Exception as e:
            logger.error(f"Errore nel watchdog irrigazione: {e}")
        await asyncio.sleep(60)

@asynccontextmanager
async def lifespan(app: FastAPI):
    watchdog_task = asyncio.create_task(watchdog_worker())
    aton_task = asyncio.create_task(aton_service.worker_loop())
    thinq_task = asyncio.create_task(thinq_service.worker_loop())
    hass_task = asyncio.create_task(homeassistant_service.worker_loop())
    scheduler_task = asyncio.create_task(device_scheduler.worker_loop())
    routines_task = asyncio.create_task(routine_runner.worker_loop())
    vmc_task = asyncio.create_task(vmc_automation.worker_loop())
    yield
    watchdog_task.cancel()
    aton_service.stop()
    aton_task.cancel()
    thinq_service.stop()
    thinq_task.cancel()
    if hasattr(thinq_service, "close"):
        await thinq_service.close()
    hass_task.cancel()
    await homeassistant_service.close()
    device_scheduler.stop()
    scheduler_task.cancel()
    routine_runner.stop()
    routines_task.cancel()
    vmc_automation.stop()
    vmc_task.cancel()

# Inizializzazione FastAPI
app = FastAPI(title="Ecowitt & Sainlogic Weather Station Hub", lifespan=lifespan)

# CORS: la dashboard è servita dalla stessa origine, quindi di default nessuna origine esterna è ammessa.
# Per integrazioni esterne elencare le origini esplicite in CORS_ALLOWED_ORIGINS (separate da virgola).
if settings.CORS_ALLOWED_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ALLOWED_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"]
    )

@app.middleware("http")
async def add_no_cache_headers(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/static/") or request.url.path == "/":
        response.headers["Cache-Control"] = "no-cache, must-revalidate"
    return response

@app.middleware("http")
async def auth_middleware(request: Request, call_next):
    # Se AUTH_TOKEN non è configurato nel .env, l'autenticazione è aperta
    if not settings.AUTH_TOKEN:
        return await call_next(request)

    path = request.url.path

    # Percorsi esenti dall'autenticazione (ingestione meteo, PWA, asset statici, login)
    if (
        path == "/api/ecowitt" or
        path.startswith("/api/ecowitt") or
        path.startswith("/static/") or
        path in ("/manifest.json", "/sw.js", "/favicon.ico", "/login", "/logout")
    ):
        return await call_next(request)

    # 1. Query parameter (?token=..., ?key=..., ?auth=...)
    token_param = (
        request.query_params.get("token") or
        request.query_params.get("key") or
        request.query_params.get("auth")
    )

    # 2. Cookie permanente su questo dispositivo
    cookie_token = request.cookies.get(settings.AUTH_COOKIE_NAME)

    # 3. Header API (X-Auth-Token o Authorization: Bearer ...)
    header_token = request.headers.get("X-Auth-Token")
    if not header_token and "authorization" in request.headers:
        auth_header = request.headers.get("authorization", "")
        if auth_header.lower().startswith("bearer "):
            header_token = auth_header[7:].strip()

    is_authenticated = False
    set_cookie_needed = False

    def _matches(candidate: str | None) -> bool:
        return bool(candidate) and hmac.compare_digest(candidate, settings.AUTH_TOKEN)

    if _matches(token_param):
        is_authenticated = True
        set_cookie_needed = True
    elif _matches(cookie_token):
        is_authenticated = True
    elif _matches(header_token):
        is_authenticated = True

    if not is_authenticated:
        if path.startswith("/api/"):
            return JSONResponse(
                {"error": "Accesso non autorizzato. Fornisci un token valido via X-Auth-Token o cookie."},
                status_code=401
            )
        from urllib.parse import urlencode
        login_url = f"/login?{urlencode({'next': str(request.url.path)})}"
        return RedirectResponse(url=login_url, status_code=303)

    # Primo accesso da pagina con ?token=...: salva il cookie e ricarica la pagina senza il token
    # nell'URL, così non resta in cronologia, nei log del tunnel o nel Referer.
    if set_cookie_needed and request.method == "GET" and not path.startswith("/api/"):
        from urllib.parse import urlencode
        clean_params = [(k, v) for k, v in request.query_params.multi_items() if k not in ("token", "key", "auth")]
        clean_url = path + (f"?{urlencode(clean_params)}" if clean_params else "")
        response = RedirectResponse(url=clean_url, status_code=303)
    else:
        response = await call_next(request)

    # Se l'utente ha usato ?token=... per il primo accesso, salva il cookie per 10 anni
    if set_cookie_needed:
        response.set_cookie(
            key=settings.AUTH_COOKIE_NAME,
            value=settings.AUTH_TOKEN,
            max_age=315360000,
            path="/",
            httponly=True,
            secure=request_is_https(request),
            samesite="lax"
        )

    return response

# Montaggio Cartelle Risorse Statiche
static_dir = Path(__file__).resolve().parent / "static"
if static_dir.exists():
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

@app.get("/sw.js")
def serve_service_worker():
    """Serve il Service Worker direttamente a livello root ('/') con header Service-Worker-Allowed."""
    sw_file = static_dir / "sw.js"
    return FileResponse(
        str(sw_file),
        media_type="application/javascript",
        headers={
            "Service-Worker-Allowed": "/",
            "Cache-Control": "no-cache, must-revalidate"
        }
    )

@app.get("/manifest.json")
def serve_manifest():
    """Serve il manifest della PWA a livello root."""
    manifest_file = static_dir / "manifest.json"
    return FileResponse(
        str(manifest_file),
        media_type="application/manifest+json",
        headers={"Cache-Control": "no-cache, must-revalidate"}
    )

@app.get("/alerts")
def redirect_alerts():
    """Redirect amichevole da /alerts a /alerts-page."""
    return RedirectResponse(url="/alerts-page", status_code=301)

# Registrazione dei Router Modulari
app.include_router(weather_router)
app.include_router(alerts_router)
app.include_router(energy_router)
app.include_router(devices_router)
app.include_router(system_router)
app.include_router(views_router)
app.include_router(routines_router)
app.include_router(vmc_router)

if __name__ == "__main__":
    uvicorn.run(app, host=settings.HOST, port=settings.PORT)
