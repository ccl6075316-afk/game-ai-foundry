"""Resolve which image model / credentials to use (default vs bulk stills)."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from typing import Any, Literal

GenerateTier = Literal["default", "bulk"]

_LOG = logging.getLogger("gamefactory.image_model_route")

DEFAULT_API_BASE = "https://openrouter.ai/api/v1"

# Normalized route aliases so config keys like "ui" also match "ui_element" / "icon_kit".
_ROUTE_FALLBACK_CHAIN: dict[str, tuple[str, ...]] = {
    "signage": ("signage", "poster", "text"),
    "poster": ("poster", "signage", "text"),
    "character": ("character", "npc", "turnaround"),
    "npc": ("npc", "character", "turnaround"),
    "ui": ("ui", "ui_element", "icon"),
    "ui_element": ("ui_element", "ui", "icon"),
    "icon": ("icon", "ui", "ui_element"),
    "icon_kit": ("icon_kit", "icon", "ui"),
    "clay_lock": ("clay_lock", "img2img"),
}

_SIGNAGE_HINTS = (
    "educational plaque",
    "info plaque",
    "wall plaque",
    "signage",
    "exhibition board",
    "科普展板",
    "科普牌",
    "导视牌",
    "展板",
    "海报",
)
_CHARACTER_HINTS = (
    "character turnaround",
    "turnaround reference sheet",
    "character sheet",
    "npc",
    "饲养员",
    "游客角色",
    "角色三视图",
    "人物三视图",
)
_UI_HINTS = (
    "game ui",
    "ui icon",
    "ui emblem",
    "ui badge",
    "collector's badge",
    "徽章图标",
    "游戏图标",
    "ui图标",
)
_CLAY_LOCK_HINTS = (
    "silhouette-locked",
    "clay silhouette",
    "clay render",
    "灰模",
)


def infer_image_route_key(
    *,
    asset_type: str | None = None,
    usage: str | None = None,
    prompt: str | None = None,
    explicit_route: str | None = None,
) -> str | None:
    """Infer a dynamic image route key from explicit route, asset_type, usage, or prompt.

    Returns None for core 3D/world assets (fish, plants, rocks, textures, props) so they
    continue using the default ``image.model`` without accidental style drift.
    """
    exp = str(explicit_route or "").strip().lower()
    if exp:
        return exp

    atype = str(asset_type or "").strip().lower()
    if atype in ("signage", "poster", "plaque"):
        return "signage"
    if atype in ("character", "npc", "character_turnaround", "human"):
        return "character"
    if atype in ("ui", "ui_element", "ui_badge", "badge"):
        return "ui"
    if atype in ("icon", "icon_kit"):
        return "icon"
    if atype in ("clay_lock", "clay_retexture"):
        return "clay_lock"

    text = f"{usage or ''} {prompt or ''}".strip().lower()
    if not text:
        return None
    if any(k in text for k in _CLAY_LOCK_HINTS):
        return "clay_lock"
    if any(k in text for k in _SIGNAGE_HINTS):
        return "signage"
    if any(k in text for k in _CHARACTER_HINTS):
        return "character"
    if any(k in text for k in _UI_HINTS):
        return "ui"
    return None


def resolve_image_route_override(
    config: dict[str, Any] | None,
    route_key: str | None,
) -> tuple[str | None, str | None]:
    """Return ``(model, provider)`` override from ``image.routes`` if ``route_key`` matches."""
    key = str(route_key or "").strip().lower()
    if not key:
        return None, None
    image_cfg = _section(config, "image")
    routes = image_cfg.get("routes")
    if not isinstance(routes, dict) or not routes:
        return None, None
    lowered = {str(k).strip().lower(): v for k, v in routes.items() if str(k).strip()}
    candidates = _ROUTE_FALLBACK_CHAIN.get(key, (key,))
    for cand in candidates:
        entry = lowered.get(cand)
        if entry is None:
            continue
        if isinstance(entry, str) and entry.strip():
            return entry.strip(), None
        if isinstance(entry, dict):
            m = str(entry.get("model") or "").strip() or None
            p = str(entry.get("provider") or "").strip() or None
            if m or p:
                return m, p
    return None, None


def normalize_generate_tier(raw: str | None) -> GenerateTier | None:
    text = str(raw or "").strip().lower()
    if not text:
        return None
    if text in ("default", "bulk"):
        return text  # type: ignore[return-value]
    raise ValueError(f"generate_tier must be 'default' or 'bulk', got {raw!r}")


def effective_generate_tier(
    *,
    generate_tier: str | None,
    for_icon_kit_item: bool = False,
) -> GenerateTier:
    """Kit expanded items default to bulk; otherwise honor explicit tier or default."""
    normalized = None
    try:
        normalized = normalize_generate_tier(generate_tier)
    except ValueError:
        normalized = None
    if normalized:
        return normalized
    if for_icon_kit_item:
        return "bulk"
    return "default"


def _section(config: dict[str, Any] | None, name: str) -> dict[str, Any]:
    if not isinstance(config, dict):
        return {}
    block = config.get(name)
    return block if isinstance(block, dict) else {}


def _key_usable(value: Any) -> bool:
    if value is None:
        return False
    text = str(value).strip()
    return bool(text) and "YOUR_" not in text.upper()


def resolve_image_provider_id(config: dict[str, Any] | None, tier: GenerateTier) -> str:
    """Pick provider id for tier. Missing bulk_provider falls back to image.provider."""
    image = _section(config, "image")
    host = _section(config, "host")
    if tier == "bulk":
        pid = str(image.get("bulk_provider") or image.get("provider") or "").strip()
    else:
        if image.get("use_text_provider") is True:
            pid = str(host.get("provider") or image.get("provider") or "").strip()
        else:
            pid = str(image.get("provider") or "").strip()
    if not pid:
        pid = str(host.get("provider") or "").strip()
    return pid or "openrouter"


def resolve_image_model_for_tier(
    config: dict[str, Any] | None,
    tier: GenerateTier,
    *,
    explicit_model: str | None = None,
    route_key: str | None = None,
) -> str:
    """Pick model id for generate.

    Priority: ``explicit_model`` (CLI --model) > ``bulk_model`` (when tier == 'bulk')
    > ``image.routes[route_key]`` > ``image.model``.
    Keeping ``bulk_model`` ahead of generic scene routes prevents bulk icon_kit
    expansions from accidentally routing to slower/pricier hero UI models.
    """
    if explicit_model and str(explicit_model).strip():
        return str(explicit_model).strip()
    image_cfg = _section(config, "image")
    default = str(image_cfg.get("model") or "").strip()
    if tier == "bulk":
        bulk = str(image_cfg.get("bulk_model") or "").strip()
        if bulk:
            return bulk
        route_model, _ = resolve_image_route_override(config, route_key)
        if route_model:
            _LOG.info("image.routes[%s] matched model=%s (bulk fallback)", route_key, route_model)
            return route_model
        if default:
            _LOG.info(
                "image.bulk_model unset; falling back to image.model=%s",
                default,
            )
            return default
        return ""
    route_model, _ = resolve_image_route_override(config, route_key)
    if route_model:
        _LOG.info("image.routes[%s] matched model=%s", route_key, route_model)
        return route_model
    return default


@dataclass(frozen=True)
class ImageCredentials:
    provider: str
    api_key: str | None
    api_base: str
    model: str
    tier: GenerateTier
    route: str | None = None


def _provider_account(config: dict[str, Any] | None, provider_id: str) -> dict[str, Any]:
    accounts = _section(config, "provider_accounts")
    acc = accounts.get(provider_id)
    return acc if isinstance(acc, dict) else {}


def _known_api_base(provider_id: str) -> str:
    try:
        from provider_upsert import BUILTIN_PROVIDERS, KNOWN_PROVIDERS

        known = KNOWN_PROVIDERS.get(provider_id) or BUILTIN_PROVIDERS.get(provider_id) or {}
        base = str(known.get("api_base") or "").strip()
        return base
    except Exception:
        return ""


def resolve_image_credentials(
    config: dict[str, Any] | None,
    tier: GenerateTier = "default",
    *,
    explicit_model: str | None = None,
    explicit_key: str | None = None,
    explicit_base: str | None = None,
    route_key: str | None = None,
) -> ImageCredentials:
    """Resolve Key/Base/model for default, bulk, or scene-routed image generation.

    Priority for model: CLI override > image.routes[route_key] > tier (bulk/default) > provider default.
    Priority for key/base: CLI override > provider_accounts[provider] >
    legacy image.* (when same provider) > host.* > env.
    Missing ``bulk_provider`` uses ``image.provider``.
    """
    image = _section(config, "image")
    host = _section(config, "host")
    bulk_wins = tier == "bulk" and bool(str(image.get("bulk_model") or "").strip())
    route_model, route_provider = (
        (None, None) if bulk_wins else resolve_image_route_override(config, route_key)
    )
    provider = route_provider or resolve_image_provider_id(config, tier)
    acc = _provider_account(config, provider)

    model = resolve_image_model_for_tier(
        config, tier, explicit_model=explicit_model, route_key=route_key
    )
    if not model:
        model = str(acc.get("image_model") or "").strip()

    api_key: str | None = None
    if explicit_key and str(explicit_key).strip():
        api_key = str(explicit_key).strip()
    elif _key_usable(acc.get("api_key")):
        api_key = str(acc.get("api_key")).strip()
    elif _key_usable(image.get("api_key")) and str(image.get("provider") or provider) == provider:
        api_key = str(image.get("api_key")).strip()
    elif _key_usable(host.get("api_key")) and str(host.get("provider") or provider) == provider:
        api_key = str(host.get("api_key")).strip()
    else:
        api_key = (
            os.environ.get("GAMEFACTORY_API_KEY")
            or os.environ.get("OPENROUTER_API_KEY")
            or None
        )
        if api_key:
            api_key = api_key.strip() or None

    if explicit_base and str(explicit_base).strip():
        api_base = str(explicit_base).strip()
    elif str(acc.get("api_base") or "").strip():
        api_base = str(acc.get("api_base")).strip()
    elif (
        str(image.get("api_base") or "").strip()
        and str(image.get("provider") or provider) == provider
    ):
        api_base = str(image.get("api_base")).strip()
    elif (
        str(host.get("api_base") or "").strip()
        and str(host.get("provider") or provider) == provider
    ):
        api_base = str(host.get("api_base")).strip()
    else:
        api_base = (
            os.environ.get("GAMEFACTORY_API_BASE")
            or _known_api_base(provider)
            or DEFAULT_API_BASE
        )

    return ImageCredentials(
        provider=provider,
        api_key=api_key,
        api_base=api_base,
        model=model,
        tier=tier,
        route=route_key if (route_model or route_provider) and not explicit_model else None,
    )
