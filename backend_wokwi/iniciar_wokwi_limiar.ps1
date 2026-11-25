# Demonstração SEM a IA: clima por arquivo => o backend registra "clima_indisponivel" e decide pela regra de limiar.
# Serve para mostrar a irrigação automática quando a IA não está disponível (modo de falha). Diga isso na apresentação.
$env:MQTT_HOST     = "broker.hivemq.com"
$env:MQTT_PORT     = "1883"
$env:NUVIA_PREFIXO = "nuvia-ufv-sin323-nrm46ry4"
$env:NUVIA_CLIMA   = "arquivo"
$env:NUVIA_MODO    = "virtual"
python -m scripts.iniciar --sem-broker
