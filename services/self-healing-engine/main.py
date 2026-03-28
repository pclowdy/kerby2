from fastapi import FastAPI, BackgroundTasks, Request, Response
from fastapi.responses import JSONResponse
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from pydantic import BaseModel
import asyncio
import logging

from chaos_injector import ChaosInjector
from self_healing import SelfHealingEngine
from reporter import IncidentReporter

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

limiter = Limiter(key_func=get_remote_address)
app = FastAPI()
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

log_lock = asyncio.Lock()
incident_log = []

namespace = "default"  # Using default namespace for microservices

class InjectRequest(BaseModel):
    target_app: str
    chaos_type: str

@app.on_event("startup")
async def startup_event():
    # Start self-healing loop in background
    app.state.engine = SelfHealingEngine(incident_log, log_lock, namespace)
    asyncio.create_task(app.state.engine.monitor_loop())
    
    app.state.injector = ChaosInjector(namespace)
    app.state.reporter = IncidentReporter(incident_log, log_lock)
    logger.info("NEXUS Agent started.")

@app.on_event("shutdown")
def shutdown_event():
    if hasattr(app.state, "engine"):
        app.state.engine.stop()

@app.get("/_health")
def health_check():
    return {"status": "ok"}

@app.post("/api/chaos/inject")
@limiter.limit("5/minute")
async def inject_chaos(request: Request, body: InjectRequest):
    if body.chaos_type.lower() == "podkill":
        result = app.state.injector.inject_pod_kill(body.target_app)
        async with log_lock:
            incident_log.append({
                "timestamp": asyncio.get_event_loop().time(),
                "app": body.target_app,
                "action": "ChaosInjected",
                "details": f"Type: {body.chaos_type}, Result: {result.get('status')}"
            })
        return JSONResponse(status_code=202, content=result)
    else:
        return JSONResponse(status_code=400, content={"error": f"Unsupported chaos type: {body.chaos_type}"})

@app.get("/api/chaos/report")
@limiter.limit("10/minute")
async def get_report(request: Request):
    pdf_bytes = await app.state.reporter.generate_pdf()
    headers = {
        'Content-Disposition': 'attachment; filename="nexus-report.pdf"'
    }
    return Response(content=pdf_bytes, media_type="application/pdf", headers=headers)
