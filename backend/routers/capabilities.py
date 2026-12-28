"""Expose runtime capabilities (models, permission modes, effort levels) to the app."""

import asyncio

from fastapi import APIRouter, Query

import mcps
from core import cli_manager
from core.config import (
    COLORS,
    MEDIA_LIMIT_BYTES,
    PERMISSION_LABELS,
    SERVER_VERSION,
    SHARED_SCHEME,
    SUPPORTED_APP,
    SUPPORTED_CLI,
    permission_modes,
    resolve_permission_mode,
)
from core.responses import api_response
from services import accounts, attachments, cli_info, git, settings_store
from services.pack_format import SCHEMA as PACK_SCHEMA

router = APIRouter(tags=["Capabilities"])


@router.get("/capabilities")
async def get_capabilities(capabilities: str = Query(""), account: str = Query("")):
    account_list = accounts.list_accounts()
    client = [item.strip() for item in capabilities.split(",") if item.strip()]
    info = await cli_info.server_info(account=account)
    await cli_info.provider_models(account)
    listed = cli_info.models(info, account)
    return api_response(data={
        "version": SERVER_VERSION,
        "supported_app": SUPPORTED_APP,
        "cli_version": await asyncio.to_thread(cli_manager.active_version),
        "supported_cli": SUPPORTED_CLI,
        "permission_modes": [{"id": m, "label": PERMISSION_LABELS.get(m, m)} for m in permission_modes(account)],
        "models": listed,
        "media_models": {
            kind: [{key: entry[key] for key in ("id", "label", "options", "reference", "price", "prices")} for entry in found]
            for kind, found in cli_info.media_models(account).items()
        },
        "subagent_efforts": cli_info.subagent_efforts(info),
        "media_limit": MEDIA_LIMIT_BYTES,
        "shared_scheme": SHARED_SCHEME,
        "pack_schema": PACK_SCHEMA["schema"],
        "git": git.available(),
        "video_stills": True,
        "audio_covers": True,
        "media_streams": True,
        "file_info": True,
        "remote_files": True,
        "rendition_limit": attachments.RENDITION_LIMIT,
        "output_styles": cli_info.output_styles(info),
        "fast_mode": cli_info.fast_mode(info),
        "colors": COLORS,
        "commands": cli_info.commands(info),
        "accounts": [
            {"id": a["id"], "label": a["label"], "provider": a["provider"] is not None}
            for a in account_list if a["logged_in"]
        ],
        "signed_out": [{"id": a["id"], "label": a["label"]} for a in account_list if accounts.login_ended(a["id"])],
        "mcp_tools": mcps.tool_specs(client),
        "defaults": {
            "permission_mode": resolve_permission_mode(settings_store.get("permission_mode"), account),
            "effort": settings_store.get("effort"),
            "model": cli_info.served_model(listed, settings_store.get("model"), account),
            "account": accounts.default_account({a["id"] for a in account_list}),
            "partial": False,
        },
    })
