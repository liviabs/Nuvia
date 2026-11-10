"""Cliente MQTT (paho 2.x). Assina leitura/status de todos os campos e publica comandos."""
from __future__ import annotations
import json
import logging

import paho.mqtt.client as mqtt

from .config import Settings

log = logging.getLogger("nuvia.mqtt")


class Mqtt:
    def __init__(self, s: Settings, servico):
        self.s, self.servico = s, servico
        self.c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"nuvia-backend-{s.campo}", clean_session=True)
        if s.mqtt_user:
            self.c.username_pw_set(s.mqtt_user, s.mqtt_senha)
        self.c.reconnect_delay_set(1, 30)
        self.c.on_connect = self._on_connect
        self.c.on_message = self._on_message

    def iniciar(self) -> None:
        self.c.connect_async(self.s.mqtt_host, self.s.mqtt_port, keepalive=30)
        self.c.loop_start()

    def parar(self) -> None:
        self.c.loop_stop()
        self.c.disconnect()

    def publicar(self, topico: str, payload: dict, qos: int = 1, retain: bool = False) -> None:
        self.c.publish(topico, json.dumps(payload), qos=qos, retain=retain)

    def _on_connect(self, client, userdata, flags, rc, props=None):
        log.info("MQTT conectado (%s)", rc)
        client.subscribe([(f"{self.s.prefixo}/+/leitura", 1), (f"{self.s.prefixo}/+/status", 1)])

    def _on_message(self, client, userdata, msg):
        try:
            p = json.loads(msg.payload.decode("utf-8"))
            campo = msg.topic.split("/")[-2]
            if msg.topic.endswith("/leitura"):
                p.setdefault("campo", campo)
                self.servico.on_leitura(p)
            elif msg.topic.endswith("/status"):
                self.servico.on_status(p, campo)
        except Exception:
            log.exception("mensagem inválida em %s", msg.topic)  # nunca derruba o loop
