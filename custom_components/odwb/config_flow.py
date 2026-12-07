"""Flux de configuration et d'options pour l'intégration ODWB."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, OptionsFlow
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .api import OdwbError, fetch_status
from .const import (
    CONF_GROUPS,
    CONF_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    KNOWN_GROUPS,
    SCAN_INTERVAL_OPTIONS,
)


def _interval_label(seconds: int) -> str:
    """Libellé lisible pour un intervalle en secondes."""
    if seconds < 60:
        return f"{seconds} secondes"
    minutes = seconds // 60
    return f"{minutes} minute{'s' if minutes > 1 else ''}"


INTERVAL_OPTIONS = [
    SelectOptionDict(value=str(seconds), label=_interval_label(seconds))
    for seconds in SCAN_INTERVAL_OPTIONS
]


def _config_schema(default_groups: list[str], default_interval: int) -> vol.Schema:
    """Schéma du formulaire : groupes (choix multiples) + intervalle."""
    return vol.Schema(
        {
            vol.Required(CONF_GROUPS, default=default_groups): cv.multi_select(
                {value: label for value, label in KNOWN_GROUPS.items()}
            ),
            vol.Required(
                CONF_SCAN_INTERVAL, default=str(default_interval)
            ): SelectSelector(
                SelectSelectorConfig(
                    options=INTERVAL_OPTIONS,
                    mode=SelectSelectorMode.DROPDOWN,
                    sort=False,
                )
            ),
        }
    )


async def async_validate(hass: HomeAssistant, user_input: dict[str, Any]) -> str | None:
    """Teste l'API ODWB avec le premier groupe sélectionné.

    Retourne la clé d'erreur à afficher, ou ``None`` si tout va bien.
    """
    groups = user_input.get(CONF_GROUPS) or []
    if not groups:
        return "no_groups"
    group = groups[0]
    session = async_get_clientsession(hass)
    try:
        await fetch_status(session, group, KNOWN_GROUPS.get(group, group))
    except OdwbError:
        return "cannot_connect"
    except Exception:  # noqa: BLE001 - on remonte une erreur générique au formulaire
        return "unknown"
    return None


class OdwbConfigFlow(ConfigFlow, domain=DOMAIN):
    """Flux de configuration (instance unique)."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None):
        if self._async_current_entries():
            return self.async_abort(reason="already_configured")

        errors: dict[str, str] = {}
        if user_input is not None:
            user_input[CONF_SCAN_INTERVAL] = int(user_input[CONF_SCAN_INTERVAL])
            error = await async_validate(self.hass, user_input)
            if error:
                errors["base"] = error
            else:
                return self.async_create_entry(title="ODWB Parkings", data=user_input)

        return self.async_show_form(
            step_id="user",
            data_schema=_config_schema(list(KNOWN_GROUPS), DEFAULT_SCAN_INTERVAL),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OdwbOptionsFlow:
        """Flux d'options (paramètres avancés)."""
        return OdwbOptionsFlow()


class OdwbOptionsFlow(OptionsFlow):
    """Options : changer les groupes suivis et l'intervalle."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None):
        errors: dict[str, str] = {}
        if user_input is not None:
            user_input[CONF_SCAN_INTERVAL] = int(user_input[CONF_SCAN_INTERVAL])
            error = await async_validate(self.hass, user_input)
            if error:
                errors["base"] = error
            else:
                return self.async_create_entry(data=user_input)

        current = {**self.config_entry.data, **self.config_entry.options}
        groups = current.get(CONF_GROUPS) or list(KNOWN_GROUPS)
        interval = int(current.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL))
        return self.async_show_form(
            step_id="init",
            data_schema=_config_schema(list(groups), interval),
            errors=errors,
        )
