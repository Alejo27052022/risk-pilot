from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .routers import (
    accounts,
    ai,
    auth,
    bridge,
    config,
    dashboard,
    health,
    journal,
    psychology,
    push,
    recommendations,
    risk,
    strategies,
    symbols,
)
from .settings import get_settings

# Un archivo por área: F2 strategies · F3 recommendations · F5 bridge, accounts, push · F6 psychology, journal,
# dashboard · F7 ai
ROUTERS = (
    health,
    auth,
    symbols,
    config,
    risk,
    strategies,
    recommendations,
    bridge,
    accounts,
    push,
    psychology,
    journal,
    dashboard,
    ai,
)


def create_app() -> FastAPI:
    app = FastAPI(title="risk-pilot API", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_settings().cors_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    for m in ROUTERS:
        app.include_router(m.router)
    return app


app = create_app()
