"""Shared FastAPI dependencies."""

from typing import Annotated

from fastapi import Depends, Request

from app.core.config import Settings


def settings_from_request(request: Request) -> Settings:
    """Return the settings instance owned by the running application."""

    settings: Settings = request.app.state.settings
    return settings


SettingsDependency = Annotated[Settings, Depends(settings_from_request)]
