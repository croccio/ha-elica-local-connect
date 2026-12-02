"""Raccolta dei dati di supporto senza usare script esterni.

L'utente finale non ha il repository: questi dati si scaricano da Home Assistant
(servizio, pulsante o diagnostica) e contengono solo codici numerici.
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any

from homeassistant.core import HomeAssistant

from .attributes import name_of
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

NOTIFICATION_ID = "elica_connect_support"


def build_support_payload(hass: HomeAssistant, entry, coordinators: dict) -> dict[str, Any]:
    """Costruisce il JSON da allegare a una segnalazione.

    Nessuna credenziale: niente email, password, token, seriale.
    """
    devices: list[dict[str, Any]] = []
    for coordinator in coordinators.values():
        state = coordinator.data
        if state is None:
            continue
        base = state.base_schema
        devices.append(
            {
                "nome": state.name,
                "cuid": state.cuid,
                "prf": state.prf,
                "tipo": state.type,
                "transport": coordinator.transport,
                "connesso": state.connected,
                "data_model_idx": state.data_model_idx,
                "data_model_dedotto": state.schema_inferred,
                "schema_usato": state.schema.description,
                "schema_dedotto_da": (
                    f"{len(state.model)} codici letti dalla cappa"
                    if state.schema_inferred
                    else "dichiarato dal cloud"
                ),
                "capabilities": {str(code): value for code, value in sorted(state.model.items())},
                "capabilities_nomi": {
                    str(code): name_of(code) for code in sorted(state.model)
                },
                "codici_non_mappati": [
                    {"codice": code, "nome": name_of(code)}
                    for code in state.unknown_capabilities
                ],
                "campi_dichiarati_dal_modello": sorted(base.fields),
                "filtri": [
                    {
                        "id": flt.get("id"),
                        "tipo": flt.get("type"),
                        "stato": flt.get("status"),
                        "efficienza": flt.get("efficiency"),
                    }
                    for flt in state.filters
                ],
                "preset": [preset.get("name") for preset in state.presets],
            }
        )

    return {
        "generato": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "integrazione": DOMAIN,
        "home_assistant": getattr(hass.config, "version", None),
        "trasporto": entry.data.get("transport"),
        "host": entry.data.get("host"),
        "note": (
            "File generato da Home Assistant per l'assistenza: contiene solo codici "
            "numerici delle funzioni della cappa, nessuna credenziale o dato personale."
        ),
        "device": devices,
    }


def _write_json(path: str, payload: dict[str, Any]) -> None:
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)


async def async_save_support_file(hass: HomeAssistant, payload: dict[str, Any]) -> str:
    """Scrive il file nella cartella di configurazione di Home Assistant."""
    stamp = time.strftime("%Y%m%d-%H%M%S")
    path = hass.config.path(f"elica_connect_support_{stamp}.json")
    await hass.async_add_executor_job(_write_json, path, payload)
    return path


async def async_notify_support_file(hass: HomeAssistant, path: str, devices: int) -> None:
    """Notifica persistente con il percorso del file e cosa farne."""
    from homeassistant.components import persistent_notification

    message = (
        f"Dati di {devices} dispositivo/i salvati in:\n\n"
        f"`{path}`\n\n"
        "Come recuperarlo:\n"
        "1. Apri l'editor di file di Home Assistant (o l'add-on *Samba* / *Studio Code Server*).\n"
        "2. Vai nella cartella di configurazione di Home Assistant.\n"
        "3. Scarica il file `elica_connect_support_....json`.\n\n"
        "Il file contiene solo codici numerici delle funzioni della cappa: "
        "nessuna credenziale, nessun seriale, nessun dato personale.\n\n"
        "Serve per aggiungere al modello le funzioni che l'integrazione non conosce ancora."
    )
    persistent_notification.async_create(
        hass, message, title="Elica Connect — dati di supporto", notification_id=NOTIFICATION_ID
    )
