# Windows (PowerShell), sem Docker. Rode na raiz do Nuvia-main:   .\backend_wokwi\iniciar_wokwi.ps1
# O prefixo tem que ser IDÊNTICO ao PREFIXO do config.h do firmware.
$env:MQTT_HOST     = "broker.hivemq.com"
$env:MQTT_PORT     = "1883"
$env:NUVIA_PREFIXO = "nuvia-ufv-sin323-nrm46ry4"
$env:NUVIA_CLIMA   = "api"      # use "arquivo" se estiver sem internet (a IA não decide: cai para a regra de limiar)
$env:NUVIA_MODO    = "virtual"
python -m scripts.iniciar --sem-broker
