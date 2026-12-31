import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.core import errors, logs
from app.core.config import settings
from app.modules.accounts.router import router as accounts
from app.modules.assistant.documents import router as documents
from app.modules.assistant.router import router as assistant
from app.modules.booking.router import router as booking
from app.modules.checkins.router import router as check_ins
from app.modules.coaches.router import router as coaches
from app.modules.fees.router import router as fees
from app.modules.gyms.admin import router as admin_gyms
from app.modules.gyms.router import router as gym_setup
from app.modules.gyms.staff import router as staff
from app.modules.members.import_router import router as imports
from app.modules.members.router import router as members
from app.modules.plans.router import router as plans
from app.modules.reports.analytics import router as analytics
from app.modules.reports.router import router as reports
from app.modules.signup.router import router as signup
from app.modules.training.router import router as training
from app.modules.whatsapp.admin import router as whatsapp_admin
from app.modules.whatsapp.router import router as messages
from app.modules.whatsapp.webhook import router as webhook

logs.setup()
is_development = settings.app_env == "development"
app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    # Bodies are read before the login is checked. The largest upload allowed is 10 MB.
    max_body_size=11 * 1024 * 1024,
    docs_url="/docs" if is_development else None,
    redoc_url=None,
    openapi_url="/openapi.json" if is_development else None,
)
errors.install(app)
logs.install(app)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_methods=["*"],
    allow_headers=["*"],
)
for router in (
    accounts,
    admin_gyms,
    gym_setup,
    staff,
    plans,
    imports,
    members,
    check_ins,
    fees,
    whatsapp_admin,
    messages,
    webhook,
    signup,
    coaches,
    booking,
    training,
    reports,
    analytics,
    assistant,
    documents,
):
    app.include_router(router)


class Health(BaseModel):
    status: str
    name: str
    version: str


@app.get("/health")
def health() -> Health:
    return Health(status="ok", name=settings.app_name, version=settings.app_version)


if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        port=settings.api_port,
        reload=is_development,
        log_config=None,
    )
