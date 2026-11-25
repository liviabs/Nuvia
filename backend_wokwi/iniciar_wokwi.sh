#!/usr/bin/env bash
# Linux/macOS, sem Docker. Rode na raiz do Nuvia-main:   bash backend_wokwi/iniciar_wokwi.sh
export MQTT_HOST=broker.hivemq.com MQTT_PORT=1883 NUVIA_PREFIXO=nuvia-ufv-sin323-nrm46ry4 NUVIA_CLIMA=api NUVIA_MODO=virtual
python -m scripts.iniciar --sem-broker
