"""Claude Code management: prompts, plugins, marketplaces, skills, hooks, MCP, styles, memories."""

import asyncio
import html
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel, Field

from core.config import DEFAULT_CWD
from core.responses import api_response, derived_response, fixed_response
from schemas.accounts import ProviderAuth
from services import (
    asset_icons,
    claude_assets,
    claude_custom,
    claude_manage,
    claude_status,
    mcp_lazy,
    mcp_remote,
    mcp_skills,
    plugin_secrets,
    plugin_updates,
    usage_sources,
)
from services import usage as usage_service

router = APIRouter(tags=["Claude"])
_SIGN_IN_PAGE = '<!doctype html><meta charset="utf-8"><title>CConnect</title><p style="font:16px system-ui;margin:3em;text-align:center">{}</p>'


@router.get("/claude/usage")
async def get_usage(account: str | None = None, lang: str | None = None):
    return api_response(data=await usage_service.usage_data(account, lang))


@router.get("/claude/usage/sources")
async def get_usage_sources():
    sources = await usage_sources.read()
    return api_response(data=sources, status=502 if sources is None else 200)


@router.get("/claude/status")
async def get_status():
    return api_response(data=await claude_status.service_status())


class PromptBody(BaseModel):
    text: str


class PluginActionBody(BaseModel):
    action: str
    plugin: str


class PluginOptionsBody(BaseModel):
    plugin: str
    values: dict[str, str]


class LocalPluginBody(BaseModel):
    path: str


class PluginReloadBody(BaseModel):
    force: bool = False


class SkillInstallBody(BaseModel):
    source: str
    path: str = ""
    ref: str = ""


class MarketplaceActionBody(BaseModel):
    action: str
    target: str


class McpAddBody(BaseModel):
    name: str
    target: str
    transport: str = "stdio"
    auth: ProviderAuth = Field(default_factory=ProviderAuth)
    env: list[str] = Field(default_factory=list)
    web: bool = False


class McpConfig(BaseModel):
    command: str = ""
    args: list[str] = Field(default_factory=list)
    env: dict[str, str] = Field(default_factory=dict)
    url: str = ""
    type: str = ""
    headers: dict[str, str] = Field(default_factory=dict)


class McpConfigBody(BaseModel):
    name: str
    config: McpConfig


class ToggleBody(BaseModel):
    name: str
    enabled: bool


class McpLoginBody(BaseModel):
    name: str
    cwd: str | None = None


class McpCallbackBody(BaseModel):
    name: str
    url: str


class CustomizationBody(BaseModel):
    scope: str
    cwd: str | None = None
    file: str | None = None
    name: str
    description: str = ""
    keep_coding_instructions: bool = False
    body: str = ""


@router.get("/claude/prompts")
def get_prompts():
    return api_response(data=claude_assets.prompts())


@router.get("/claude/prompt")
def get_user_prompt():
    return api_response(data={"text": claude_assets.get_user_prompt()})


@router.put("/claude/prompt")
def set_user_prompt(body: PromptBody):
    claude_assets.set_user_prompt(body.text)
    return api_response()


@router.get("/claude/commit-prompt")
def get_commit_prompt():
    return api_response(data={"text": claude_assets.get_commit_prompt()})


@router.put("/claude/commit-prompt")
def set_commit_prompt(body: PromptBody):
    claude_assets.set_commit_prompt(body.text)
    return api_response()


class ProjectPromptBody(BaseModel):
    project: str
    text: str


@router.get("/claude/project-prompt")
def get_project_prompt(project: str = ""):
    return api_response(data={"text": claude_assets.get_project_prompt(project)})


@router.put("/claude/project-prompt")
def set_project_prompt(body: ProjectPromptBody):
    claude_assets.set_project_prompt(body.project, body.text)
    return api_response()


@router.get("/claude/plugins")
async def get_plugins():
    await claude_manage.ensure_official_marketplace()
    plugins = await asyncio.to_thread(claude_assets.listed_plugins)
    return api_response(data={
        "plugins": plugins,
        "marketplaces": claude_assets.list_marketplaces(),
        "chat_mods": claude_assets.list_chat_mods({plugin["name"] for plugin in plugins}),
        "updates": plugin_updates.updates.snapshot(),
        "marketplace_updates": plugin_updates.updates.markets(),
    })


def _icon_response(request: Request, icon: Path | str | None) -> Response:
    if isinstance(icon, Path):
        made = derived_response(request, icon, "icon", lambda: asset_icons.rendered(icon.read_bytes()))
    elif icon:
        made = fixed_response(request, asset_icons.uri_version(icon), lambda: asset_icons.rendered(asset_icons.fetched(icon)))
    else:
        made = None
    if made is None:
        raise HTTPException(status_code=404, detail="no icon")
    return made


@router.get("/claude/plugins/icon")
def plugin_icon(request: Request, plugin: str):
    return _icon_response(request, claude_assets.plugin_icon(plugin))


@router.get("/claude/mcp/icon")
def mcp_icon(request: Request, name: str, cwd: str | None = None):
    return _icon_response(request, claude_assets.mcp_icon(name, cwd))


@router.post("/claude/plugins/action")
async def plugin_action(body: PluginActionBody):
    if body.action == plugin_updates.UPDATE:
        return api_response(data={"ok": True, "message": "", "updates": plugin_updates.updates.enqueue(body.plugin)})
    return api_response(data=await plugin_updates.updates.act(body.action, body.plugin))


@router.post("/claude/plugins/update-all")
async def update_all_plugins():
    return api_response(data=await plugin_updates.updates.update_all())


@router.post("/claude/marketplaces/update-all")
async def update_all_marketplaces():
    return api_response(data=await plugin_updates.updates.refresh_marketplaces())


@router.post("/claude/plugins/reload")
async def reload_plugins(body: PluginReloadBody):
    return api_response(data=await claude_manage.reload_plugins(body.force))


@router.get("/claude/plugins/review")
def plugin_review(plugin: str):
    review = claude_manage.plugin_review(plugin)
    if review is None:
        raise HTTPException(status_code=404, detail="plugin not found")
    return api_response(data=review)


@router.get("/claude/plugins/options")
def plugin_options(plugin: str):
    options = claude_manage.plugin_options(plugin)
    if options is None:
        raise HTTPException(status_code=404, detail="plugin has no options")
    return api_response(data=options)


@router.put("/claude/plugins/options")
def set_plugin_options(body: PluginOptionsBody):
    result = claude_manage.set_plugin_options(body.plugin, body.values)
    if result["ok"]:
        plugin_secrets.share(body.plugin, body.values)
    return api_response(data=result)


@router.post("/claude/plugins/local")
async def add_local_plugin(body: LocalPluginBody):
    return api_response(data=await claude_manage.add_local_plugin(body.path))


@router.post("/claude/marketplaces/action")
async def marketplace_action(body: MarketplaceActionBody):
    return api_response(data=await plugin_updates.updates.marketplace(body.action, body.target))


@router.post("/claude/marketplaces/auto-update")
def marketplace_auto_update(body: ToggleBody):
    return api_response(data=claude_manage.set_marketplace_auto_update(body.name, body.enabled))


@router.get("/claude/marketplaces/{name}/catalog")
def marketplace_catalog(name: str):
    try:
        return api_response(data=claude_assets.marketplace_catalog(name))
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/claude/skills")
async def get_skills(cwd: str | None = None, refresh: bool = False):
    own, served = await asyncio.gather(asyncio.to_thread(claude_assets.list_skills), mcp_skills.listed(cwd or DEFAULT_CWD, refresh))
    return api_response(data=sorted([*own, *served], key=lambda skill: (not skill["enabled"], skill["name"])))


@router.get("/claude/skills/mcp-file")
async def get_mcp_skill_file(server: str, uri: str, cwd: str | None = None):
    text = await mcp_skills.read(server, uri, cwd or DEFAULT_CWD)
    if text is None:
        raise HTTPException(status_code=404, detail="skill file not found")
    return Response(content=text, media_type="text/markdown; charset=utf-8")


@router.get("/claude/skills/files")
def get_skill_files(skill: str, plugin: str | None = None):
    try:
        files = claude_assets.list_skill_files(plugin, skill)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return api_response(data={"files": files})


@router.get("/claude/skills/file")
def get_skill_file(skill: str, plugin: str | None = None, file: str = "SKILL.md"):
    try:
        text = claude_assets.read_skill(plugin, skill, file)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if text is None:
        raise HTTPException(status_code=404, detail="skill not found")
    return Response(content=text, media_type="text/markdown; charset=utf-8")


@router.post("/claude/skills/install")
async def install_skill(body: SkillInstallBody):
    return api_response(data=await claude_manage.install_skill(body.source, body.path, body.ref))


@router.get("/claude/mcp")
def get_mcp(cwd: str | None = None):
    return api_response(data=claude_assets.list_mcp_servers(cwd, mcp_remote.held_urls()))


@router.get("/claude/hooks")
def get_hooks(cwd: str | None = None):
    return api_response(data=claude_assets.list_hooks(cwd))


@router.post("/claude/mcp")
def add_mcp(body: McpAddBody):
    if body.web:
        return api_response(data=claude_manage.mcp_add_web(body.name, body.target))
    return api_response(
        data=claude_manage.mcp_add(body.name, body.target, body.transport, body.auth.model_dump(), body.env)
    )


@router.post("/claude/mcp/config")
def add_mcp_config(body: McpConfigBody):
    return api_response(data=claude_manage.mcp_add_config(body.name, body.config.model_dump()))


@router.post("/claude/mcp/toggle")
def toggle_mcp(body: ToggleBody):
    return api_response(data=claude_manage.mcp_set_enabled(body.name, body.enabled))


@router.post("/claude/mcp/login")
async def start_mcp_login(body: McpLoginBody):
    return api_response(data=await mcp_remote.start(body.name, body.cwd))


@router.post("/claude/mcp/login/wait")
async def wait_mcp_login(body: McpLoginBody):
    signed_in = await mcp_remote.wait(body.name)
    if signed_in:
        await mcp_lazy.prepare(body.name, body.cwd)
    return api_response(data={"signed_in": signed_in})


@router.post("/claude/mcp/login/callback")
async def submit_mcp_callback(body: McpCallbackBody):
    return api_response(data=await mcp_remote.submit(body.name, body.url))


@router.get(mcp_remote.CALLBACK_ROUTE)
async def finish_mcp_login(request: Request):
    outcome = await mcp_remote.redirected(request.url.query)
    if outcome is None:
        return HTMLResponse(_SIGN_IN_PAGE.format("No sign-in is waiting for this answer."), status_code=404)
    text = "Signed in. You can close this window." if outcome["ok"] else outcome["message"]
    return HTMLResponse(_SIGN_IN_PAGE.format(html.escape(text)))


@router.post("/claude/mcp/login/cancel")
async def cancel_mcp_login(body: McpLoginBody):
    await mcp_remote.cancel(body.name)
    return api_response()


@router.post("/claude/mcp/logout")
async def sign_out_mcp(body: McpLoginBody):
    return api_response(data=await mcp_remote.sign_out(body.name, body.cwd))


@router.delete("/claude/mcp/{name}")
def remove_mcp(name: str):
    return api_response(data=claude_manage.mcp_remove(name))


@router.get("/claude/customizations")
async def get_customizations(cwd: str | None = None):
    return api_response(data=await claude_custom.listing(cwd))


@router.put("/claude/customizations/{kind}")
def save_customization(kind: str, body: CustomizationBody):
    try:
        saved = claude_custom.save(
            kind, body.scope, body.cwd, body.file, body.name, body.description, body.keep_coding_instructions, body.body
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return api_response(data=saved)


@router.delete("/claude/customizations/{kind}")
def delete_customization(kind: str, scope: str, file: str, cwd: str | None = None):
    try:
        deleted = claude_custom.delete(kind, scope, cwd, file)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if not deleted:
        raise HTTPException(status_code=404, detail="file not found")
    return api_response()


@router.get("/claude/memories")
def get_memories(project: str | None = None):
    return api_response(data=claude_assets.list_memories(project))


@router.get("/claude/memories/file")
def get_memory_file(scope: str, name: str, project: str = ""):
    try:
        text = claude_assets.read_memory(scope, project, name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if text is None:
        raise HTTPException(status_code=404, detail="memory not found")
    return Response(content=text, media_type="text/markdown; charset=utf-8")


@router.delete("/claude/memories")
def delete_memory(scope: str, name: str, project: str = ""):
    try:
        deleted = claude_assets.delete_memory(scope, project, name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if not deleted:
        raise HTTPException(status_code=404, detail="memory not found")
    return api_response()
