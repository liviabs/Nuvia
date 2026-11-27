# Igual ao iniciar_wokwi.ps1, mas com o VETO DE SECA ligado (o código do veto já está em app\config.py e app\decisao.py).
# Rode na raiz do Nuvia-main:   .\backend_wokwi\iniciar_wokwi_veto.ps1
# Para começar com banco limpo (a 1ª leitura já gera uma decisão): rode antes   Remove-Item data\nuvia.db
$env:MQTT_HOST          = "broker.hivemq.com"
$env:MQTT_PORT          = "1883"
$env:NUVIA_PREFIXO      = "nuvia-ufv-sin323-nrm46ry4"   # IDÊNTICO ao PREFIXO do config.h
$env:NUVIA_CLIMA        = "api"
$env:NUVIA_MODO         = "virtual"
$env:NUVIA_VETO_SECA_PCT = "14"    # irriga se o solo ficar em 14 % ou menos, mesmo com o modelo mandando esperar
python -m scripts.iniciar --sem-broker
