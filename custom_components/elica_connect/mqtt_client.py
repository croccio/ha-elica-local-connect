"""Client MQTT per lo stato in tempo reale delle cappe.

Broker: cloudprodmqtt.elica.com:1883 con le credenziali (mqtt_usr / mqtt_psw)
restituite dal login. Topic: ``v1/device/{cuid}/statusjson``.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Callable

from .const import MQTT_HOST, MQTT_KEEPALIVE, MQTT_PORT, MQTT_TOPIC_TEMPLATE

_LOGGER = logging.getLogger(__name__)


def parse_payload(raw: str) -> tuple[bool | None, dict[int, int]]:
    """Estrae (connected, dataModel) dal payload MQTT.

    La cappa a volte incapsula il JSON in un array: l'app toglie ``[`` e ``]``.
    """
    text = (raw or "").strip()
    if text.startswith("["):
        text = text.strip("[]")
    try:
        data = json.loads(text)
    except ValueError:
        return None, {}
    if not isinstance(data, dict):
        return None, {}
    connected = data.get("connected")
    model: dict[int, int] = {}
    for key, value in (data.get("dataModel") or {}).items():
        try:
            model[int(key)] = int(value)
        except (TypeError, ValueError):
            continue
    return (bool(connected) if connected is not None else None), model


class ElicaMqttClient:
    """Wrapper paho-mqtt con consegna dei messaggi nel loop di Home Assistant."""

    def __init__(
        self,
        hass,
        username: str,
        password: str,
        on_message: Callable[[str, bool | None, dict[int, int]], None],
        *,
        host: str = MQTT_HOST,
        port: int = MQTT_PORT,
        client_id: str | None = None,
    ) -> None:
        self._hass = hass
        self._username = username
        self._password = password
        self._on_message = on_message
        self._host = host
        self._port = port
        self._client_id = client_id or f"elica-ha-{id(self):x}"
        self._client: Any = None
        self._topics: set[str] = set()
        self._connected = False

    @property
    def connected(self) -> bool:
        return self._connected

    async def async_connect(self) -> None:
        import paho.mqtt.client as mqtt

        try:  # paho-mqtt >= 2.0
            client = mqtt.Client(
                mqtt.CallbackAPIVersion.VERSION2,
                client_id=self._client_id,
                clean_session=False,
            )
        except (AttributeError, TypeError):
            client = mqtt.Client(client_id=self._client_id, clean_session=False)

        client.username_pw_set(self._username, self._password)
        client.reconnect_delay_set(min_delay=1, max_delay=60)
        client.on_connect = self._on_connect
        client.on_disconnect = self._on_disconnect
        client.on_message = self._on_message_raw
        self._client = client

        await self._hass.async_add_executor_job(self._connect_blocking)

    def _connect_blocking(self) -> None:
        assert self._client is not None
        try:
            self._client.connect(self._host, self._port, MQTT_KEEPALIVE)
            self._client.loop_start()
        except Exception as err:  # noqa: BLE001 - il broker può essere irraggiungibile
            _LOGGER.warning("connessione MQTT fallita (%s:%s): %s", self._host, self._port, err)

    async def async_subscribe(self, cuid: str) -> None:
        if not cuid:
            return
        await self.async_subscribe_topic(MQTT_TOPIC_TEMPLATE.format(cuid=cuid))

    async def async_subscribe_topic(self, topic: str) -> None:
        if not topic:
            return
        if topic in self._topics:
            return
        self._topics.add(topic)
        if self._client is None:
            return
        await self._hass.async_add_executor_job(self._subscribe_blocking, topic)

    def _subscribe_blocking(self, topic: str) -> None:
        assert self._client is not None
        try:
            self._client.subscribe(topic, qos=1)
            _LOGGER.debug("sottoscritto %s", topic)
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("subscribe %s fallita: %s", topic, err)

    async def async_disconnect(self) -> None:
        await self._hass.async_add_executor_job(self._disconnect_blocking)

    def _disconnect_blocking(self) -> None:
        client = self._client
        self._client = None
        self._connected = False
        if client is None:
            return
        try:
            client.disconnect()
            client.loop_stop()
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------------- callback
    def _on_connect(self, client, userdata, flags, rc, properties=None) -> None:
        self._connected = True
        _LOGGER.debug("MQTT connesso (rc=%s)", rc)
        for topic in list(self._topics):
            try:
                client.subscribe(topic, qos=1)
            except Exception:  # noqa: BLE001
                pass

    def _on_disconnect(self, client, userdata, *args) -> None:
        self._connected = False
        _LOGGER.debug("MQTT disconnesso")

    def _on_message_raw(self, client, userdata, message) -> None:
        try:
            payload = message.payload.decode("utf-8", "replace")
            topic = message.topic
            connected, model = parse_payload(payload)
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("payload MQTT illeggibile: %s", err)
            return
        self._hass.loop.call_soon_threadsafe(self._dispatch, topic, connected, model)

    def publish(self, topic: str, payload: str) -> None:
        """Pubblica un comando (da chiamare in executor)."""
        client = self._client
        if client is None:
            raise RuntimeError("client MQTT non connesso")
        client.publish(topic, payload, qos=1)

    async def async_publish(self, topic: str, payload: str) -> None:
        await self._hass.async_add_executor_job(self.publish, topic, payload)

    def _dispatch(self, topic: str, connected: bool | None, model: dict[int, int]) -> None:
        try:
            self._on_message(topic, connected, model)
        except Exception:  # noqa: BLE001
            _LOGGER.exception("errore nel gestore MQTT")
