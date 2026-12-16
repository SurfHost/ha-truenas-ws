"""Config flow for TrueNAS integration."""

from __future__ import annotations

import logging
from typing import Any

import aiohttp

# HA replaced voluptuous with probatio, a voluptuous-compatible library: from 2026.9
# it aliases voluptuous to probatio at startup, and from 2026.10 flow schemas are
# typed as probatio. HA 2026.8 does not ship probatio, so fall back there.
try:
    import probatio as vol
except ImportError:  # HA 2026.8
    import voluptuous as vol  # type: ignore[no-redef]
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_HOST, CONF_SCAN_INTERVAL, CONF_VERIFY_SSL
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

from .api import TrueNASWebSocketClient
from .const import CONF_API_KEY, DEFAULT_SCAN_INTERVAL, DOMAIN
from .coordinator import TrueNASConfigEntry
from .errors import TrueNASAuthenticationError, TrueNASConnectionError
from .models import SystemInfo

_LOGGER = logging.getLogger(__name__)

_API_KEY_SELECTOR = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))

STEP_USER_DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST): str,
        vol.Required(CONF_API_KEY): _API_KEY_SELECTOR,
        vol.Optional(CONF_VERIFY_SSL, default=True): bool,
    }
)


class TrueNASConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for TrueNAS."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the flow."""
        self._discovered_host: str | None = None

    async def _async_validate(
        self, data: dict[str, Any], errors: dict[str, str]
    ) -> SystemInfo | None:
        """Connect with the given details; return the system info, or fill errors."""
        verify_ssl = data.get(CONF_VERIFY_SSL, True)
        client = TrueNASWebSocketClient(
            host=data[CONF_HOST],
            api_key=data[CONF_API_KEY],
            session=async_get_clientsession(self.hass, verify_ssl=verify_ssl),
            verify_ssl=verify_ssl,
        )
        try:
            await client.connect()
            system_info = await client.get_system_info()
            await client.disconnect()
        except TrueNASConnectionError:
            errors["base"] = "cannot_connect"
        except TrueNASAuthenticationError:
            errors["base"] = "invalid_auth"
        except TimeoutError, aiohttp.ClientError:
            errors["base"] = "cannot_connect"
        except Exception:
            _LOGGER.exception("Unexpected exception")
            errors["base"] = "unknown"
        else:
            return system_info
        return None

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Handle the initial step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            system_info = await self._async_validate(user_input, errors)
            if system_info is not None:
                await self.async_set_unique_id(system_info.hostname)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=system_info.hostname,
                    data=user_input,
                )

        return self.async_show_form(
            step_id="user",
            data_schema=STEP_USER_DATA_SCHEMA,
            errors=errors,
        )

    async def async_step_zeroconf(self, discovery_info: ZeroconfServiceInfo) -> ConfigFlowResult:
        """Handle a TrueNAS system found with mDNS."""
        if discovery_info.ip_address.version != 4:
            return self.async_abort(reason="not_ipv4_address")

        host = str(discovery_info.ip_address)
        name = discovery_info.hostname.removesuffix(".").removesuffix(".local")

        # TrueNAS reports its hostname as the unique ID once connected. The mDNS
        # hostname is the same name, so it already matches an entry set up by hand.
        await self.async_set_unique_id(name)
        self._abort_if_unique_id_configured()
        known_hosts = {host, name, f"{name}.local"}
        for entry in self._async_current_entries(include_ignore=False):
            if str(entry.data.get(CONF_HOST, "")).lower() in known_hosts:
                return self.async_abort(reason="already_configured")

        # The mDNS records are not unique to TrueNAS (any Samba server can claim the
        # same model), so ask the API: only TrueNAS answers /api/versions.
        if not await self._async_is_truenas(host):
            return self.async_abort(reason="not_truenas")

        self._discovered_host = host
        self.context["title_placeholders"] = {"name": name}
        return await self.async_step_discovery_confirm()

    async def _async_is_truenas(self, host: str) -> bool:
        """Return True if the host answers like the TrueNAS API."""
        session = async_get_clientsession(self.hass, verify_ssl=False)
        for scheme in ("https", "http"):
            try:
                async with session.get(
                    f"{scheme}://{host}/api/versions",
                    timeout=aiohttp.ClientTimeout(total=10),
                    allow_redirects=False,
                ) as resp:
                    if resp.status != 200:
                        continue
                    versions = await resp.json(content_type=None)
            except TimeoutError, aiohttp.ClientError, ValueError:
                continue
            if isinstance(versions, list) and any(
                isinstance(v, str) and v.startswith("v") for v in versions
            ):
                return True
        return False

    async def async_step_discovery_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the API key of a discovered TrueNAS system."""
        assert self._discovered_host is not None
        errors: dict[str, str] = {}

        if user_input is not None:
            data = {CONF_HOST: self._discovered_host, **user_input}
            system_info = await self._async_validate(data, errors)
            if system_info is not None:
                await self.async_set_unique_id(system_info.hostname, raise_on_progress=False)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=system_info.hostname, data=data)

        return self.async_show_form(
            step_id="discovery_confirm",
            # Found by IP address, which the default self-signed certificate does not
            # cover, so certificate checks start off here.
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_API_KEY): _API_KEY_SELECTOR,
                    vol.Optional(CONF_VERIFY_SSL, default=False): bool,
                }
            ),
            description_placeholders={
                "name": self.context["title_placeholders"]["name"],
                "host": self._discovered_host,
            },
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: dict[str, Any]) -> ConfigFlowResult:
        """Handle reauth flow."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle reauth confirmation."""
        errors: dict[str, str] = {}
        reauth_entry = self._get_reauth_entry()

        if user_input is not None:
            session = async_get_clientsession(
                self.hass,
                verify_ssl=reauth_entry.data.get(CONF_VERIFY_SSL, True),
            )
            client = TrueNASWebSocketClient(
                host=reauth_entry.data[CONF_HOST],
                api_key=user_input[CONF_API_KEY],
                session=session,
                verify_ssl=reauth_entry.data.get(CONF_VERIFY_SSL, True),
            )

            try:
                await client.connect()
                await client.get_system_info()
                await client.disconnect()
            except TrueNASAuthenticationError:
                errors["base"] = "invalid_auth"
            except TrueNASConnectionError:
                errors["base"] = "cannot_connect"
            except Exception:
                _LOGGER.exception("Unexpected exception")
                errors["base"] = "unknown"
            else:
                return self.async_update_reload_and_abort(
                    reauth_entry,
                    data_updates={CONF_API_KEY: user_input[CONF_API_KEY]},
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_API_KEY): _API_KEY_SELECTOR}),
            description_placeholders={"title": reauth_entry.title},
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: TrueNASConfigEntry,
    ) -> TrueNASOptionsFlowHandler:
        """Get the options flow for this handler."""
        return TrueNASOptionsFlowHandler()


class TrueNASOptionsFlowHandler(OptionsFlow):
    """Handle TrueNAS options."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Manage the options."""
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Optional(
                        CONF_SCAN_INTERVAL,
                        default=self.config_entry.options.get(
                            CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL
                        ),
                    ): vol.All(vol.Coerce(int), vol.Range(min=30, max=900)),
                }
            ),
        )
