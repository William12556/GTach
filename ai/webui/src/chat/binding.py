"""
Planner model binding and model list (design-7d400678 §8.1, §9.2; requirements
FR-03-02, FR-13-03; change-e534ddb0).

The planner binding is webui.planner {provider, model} from ai/config.yaml.
The provider name resolves as in providers.build_role_bindings: an entry of
providers:, or 'omlx' from the legacy omlx: block. Without webui.planner the
legacy omlx: block with omlx.default_model binds the planner; otherwise there
is none, and the chat shows NO_PLANNER.

models() lists, per configured provider, the models of GET <base_url>/models
through the provider's client; the planner model is always included. A
provider that fails (no key, unreachable) is listed with its redacted error;
anthropic providers are listed as not usable (FR-03-02). Configuration
errors are returned as text for the chat, never raised to stop the server.
The list is cached for MODELS_TTL seconds.
"""

from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path
from typing import Any, Callable

import yaml

from providers import ConfigError, make_provider

NO_PLANNER = "No planner model configured (webui.planner in ai/config.yaml)."
ANTHROPIC_REASON = "not usable: streaming is not supported for kind anthropic (FR-03-02)"
MODELS_TTL = 60.0
LIST_TIMEOUT = 10.0  # seconds for one GET /models, so an unreachable provider does not hold the list


def read_config(project_root: str | Path) -> dict:
    """ai/config.yaml as a mapping; {} when missing. Raises ConfigError naming the file."""
    path = Path(project_root) / "ai" / "config.yaml"
    if not path.is_file():
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as e:
        first = (str(e).splitlines() or [type(e).__name__])[0]
        raise ConfigError(f"ai/config.yaml: cannot be read: {first}") from None
    if not isinstance(data, dict):
        raise ConfigError("ai/config.yaml: must be a mapping")
    return data


def providers_config(config: dict) -> dict[str, dict]:
    """providers: plus 'omlx' from the legacy omlx: block, as build_role_bindings builds it."""
    raw = config.get("providers") or {}
    if not isinstance(raw, dict):
        raise ConfigError("providers: must be a mapping")
    out = dict(raw)
    omlx_cfg = config.get("omlx")
    if "omlx" not in out and isinstance(omlx_cfg, dict):
        out["omlx"] = {"kind": "omlx", "base_url": omlx_cfg.get("base_url"),
                       "api_key": omlx_cfg.get("api_key", "local")}
        if "request_timeout_seconds" in omlx_cfg:
            out["omlx"]["request_timeout_seconds"] = omlx_cfg["request_timeout_seconds"]
    return out


def planner_binding(config: dict) -> dict[str, str] | None:
    """
    {provider, model} of the planner, or None when none is configured.

    Raises ConfigError for an invalid webui.planner or a provider name that
    is not defined.
    """
    webui = config.get("webui")
    if webui is not None and not isinstance(webui, dict):
        raise ConfigError("webui: must be a mapping")
    planner = (webui or {}).get("planner")
    available = providers_config(config)
    if planner is not None:
        if not isinstance(planner, dict):
            raise ConfigError("webui.planner: must be a mapping {provider, model}")
        name, model = planner.get("provider"), planner.get("model")
        if not isinstance(name, str) or not name:
            raise ConfigError("webui.planner.provider: required")
        if not isinstance(model, str) or not model:
            raise ConfigError("webui.planner.model: required")
        if name not in available:
            # the message of build_role_bindings
            raise ConfigError(f"provider '{name}' is not defined under providers:")
        return {"provider": name, "model": model}
    omlx_cfg = config.get("omlx")
    if isinstance(omlx_cfg, dict) and omlx_cfg.get("default_model"):
        return {"provider": "omlx", "model": str(omlx_cfg["default_model"])}
    return None


def model_key(provider: str, model: str) -> str:
    """'<provider>/<model>', the form the routes and the browser use."""
    return f"{provider}/{model}"


def split_model_key(value: str) -> tuple[str, str] | None:
    """(provider, model) of '<provider>/<model>'; a model id may contain '/'."""
    if not isinstance(value, str) or "/" not in value:
        return None
    provider, _, model = value.partition("/")
    return (provider, model) if provider and model else None


class Providers:
    """
    Provider instances, the planner binding and the cached model list of one
    project. Provider instances are kept per name while their configuration
    is unchanged, so a Keychain key is read once.
    """

    def __init__(self, project_root: str | Path,
                 factory: Callable[[str, dict], Any] = make_provider,
                 clock: Callable[[], float] = time.monotonic,
                 ttl: float = MODELS_TTL) -> None:
        self.project_root = Path(project_root)
        self.factory = factory
        self.clock = clock
        self.ttl = ttl
        self._instances: dict[str, tuple[str, Any]] = {}
        self._models: tuple[float, dict] | None = None
        self._lock = asyncio.Lock()

    def config(self) -> dict:
        return read_config(self.project_root)

    def planner(self) -> tuple[dict[str, str] | None, str | None]:
        """(binding or None, message for the chat or None). Never raises ConfigError."""
        try:
            binding = planner_binding(self.config())
        except ConfigError as e:
            return None, f"Planner model: {e}"
        return binding, (None if binding else NO_PLANNER)

    def provider(self, name: str, config: dict | None = None) -> Any:
        """The provider instance for a configured name. Raises ConfigError."""
        available = providers_config(config if config is not None else self.config())
        if name not in available:
            raise ConfigError(f"provider '{name}' is not defined under providers:")
        pcfg = available[name]
        fingerprint = json.dumps(pcfg, sort_keys=True, default=str)
        cached = self._instances.get(name)
        if cached is not None and cached[0] == fingerprint:
            return cached[1]
        instance = self.factory(name, pcfg)
        self._instances[name] = (fingerprint, instance)
        return instance

    def kind(self, name: str, config: dict | None = None) -> str | None:
        pcfg = providers_config(config if config is not None else self.config()).get(name)
        return pcfg.get("kind") if isinstance(pcfg, dict) else None

    def invalidate(self) -> None:
        self._models = None

    async def models(self) -> dict[str, Any]:
        """
        {providers: [{name, kind, usable, reason, error, models}], planner, notice}.

        Cached for ttl seconds. Errors become text: a configuration error in
        notice, a provider failure in that provider's error.
        """
        async with self._lock:
            now = self.clock()
            if self._models is not None and now - self._models[0] < self.ttl:
                return self._models[1]
            result = await self._list()
            self._models = (now, result)
            return result

    async def _list(self) -> dict[str, Any]:
        binding, notice = self.planner()
        try:
            config = self.config()
            available = providers_config(config)
        except ConfigError as e:
            return {"providers": [], "planner": None, "notice": str(e)}
        out = []
        for name, pcfg in available.items():
            kind = pcfg.get("kind") if isinstance(pcfg, dict) else None
            entry: dict[str, Any] = {"name": name, "kind": kind, "usable": True,
                                     "reason": None, "error": None, "models": []}
            if kind == "anthropic":
                entry.update(usable=False, reason=ANTHROPIC_REASON)
            else:
                provider = None
                try:
                    provider = self.provider(name, config)
                    page = await asyncio.wait_for(provider.client.models.list(), LIST_TIMEOUT)
                    ids = [getattr(m, "id", None) for m in getattr(page, "data", None) or []]
                    entry["models"] = sorted(i for i in ids if isinstance(i, str) and i)
                except ConfigError as e:
                    entry.update(usable=False, reason=str(e), error=str(e))
                except Exception as e:  # noqa: BLE001 - unreachable, refused, ...
                    text = f"{type(e).__name__}: {e}"
                    entry["error"] = provider.redact(text) if provider is not None else text
            if binding and binding["provider"] == name and binding["model"] not in entry["models"]:
                entry["models"].insert(0, binding["model"])
            out.append(entry)
        return {"providers": out,
                "planner": model_key(binding["provider"], binding["model"]) if binding else None,
                "notice": notice}


def find_model(listing: dict[str, Any], key: str) -> dict[str, Any] | None:
    """The provider entry of listing that is usable and lists the model of key, else None."""
    parts = split_model_key(key)
    if parts is None:
        return None
    provider, model = parts
    for entry in listing.get("providers", []):
        if entry["name"] == provider and entry["usable"] and model in entry["models"]:
            return entry
    return None
