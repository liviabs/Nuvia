# Wireframe do painel Nuvia + dados necessários (tarefa 1 da Anne → entrega para a Lívia)

O painel implementado (`painel/app.py`) segue este desenho. Todos os dados já existem na API da Lívia; **nenhum endpoint novo é necessário**.

```
┌────────────────────────────────────────────────────────────────────────────────┐
│ 💧 Nuvia — irrigação inteligente           Campo campo01 · feijão · franco-arenoso │
├────────────────────────────────────────────────────────────────────────────────┤
│ [faixa de alerta, só quando houver]: 🛑 EMERGÊNCIA | ⚠ dispositivo OFFLINE | ⚠ sensor com falha │
├──────────────┬──────────┬────────────┬────────────┬──────────────────────────────┤
│ Umidade solo │  Bomba   │ Temp. ar   │ Umid. ar   │ Modo: AUTO · dispositivo online│
│ 18,4 %       │ desligada│ 31 °C      │ 30 %       │                                │
│ +0,8 pp gatilho                                                                  │
├────────────────────────────────────────────────────────────────────────────────┤
│ ÚLTIMA DECISÃO  IA (modelo v2) · 2026-03-01 10:00                               │
│ "Não irrigar — umidade 16,0 % (gatilho 17,6 %), chuva prevista 6 h 2,1 mm, prob. 0,07" │
├────────────────────────────────────────────────────────────────────────────────┤
│ Gráfico: umidade do solo × tempo, linhas de capacidade de campo / gatilho /     │
│ ponto de murcha, ▲ = irrigações, × = sensor falhou       [slider: horas de histórico] │
├────────────────────────────────────────────────────────────────────────────────┤
│ Abas: Decisões e justificativas | Irrigações | Eventos | Controles | Validação  │
└────────────────────────────────────────────────────────────────────────────────┘
```

**Aba Controles:** Modo auto/manual · "Irrigar agora" (minutos, limitado a 30) · 🛑 PARAR TUDO / Liberar.

## Dados que o painel consome (todos já existem)
| Tela | Endpoint | Campos usados |
|---|---|---|
| Cartões, alertas | `GET /api/campos/{c}/estado` | `online`, `modo`, `emergencia`, `modo_local`, `ultima_leitura.*`, `ultima_decisao.*` |
| Limites e linhas do gráfico | `GET /api/config` | `limiar_solo_pct`, `cc_pct`, `pm_pct`, `tempo_max_bomba_min`, `max_min_dia`, `api_exige_token` |
| Gráfico | `GET /api/campos/{c}/leituras?limite=` | `ts`, `solo_pct`, `sensor_ok` |
| Decisões | `GET /api/campos/{c}/decisoes` | `ts`, `origem`, `prob`, `irrigar_modelo`, `minutos_final`, `executada`, `bloqueio`, **`motivo`** |
| Irrigações | `GET /api/campos/{c}/irrigacoes` | `ts`, `minutos`, `minutos_executados`, `origem`, `estado`, `detalhe` |
| Eventos | `GET /api/campos/{c}/eventos` | `ts`, `tipo`, `detalhe` |
| Controles | `POST .../modo`, `.../manual/irrigar`, `.../emergencia` | header `X-API-Key` (variável `NUVIA_API_TOKEN`) |
