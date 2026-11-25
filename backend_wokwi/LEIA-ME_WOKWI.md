# Backend ↔ Wokwi (prefixo e broker iguais)

Prefixo combinado: `nuvia-ufv-sin323-nrm46ry4`  — **não publique** no pôster nem em repositório público (broker aberto).

1. **Firmware** (`config.h` no Wokwi): `#define PREFIXO "nuvia-ufv-sin323-nrm46ry4"` e `MQTT_HOST "broker.hivemq.com"`.
2. **Backend** (na raiz do Nuvia-main), uma das opções:
   - Docker: copie `.env` e `docker-compose.yml` desta pasta para a raiz e rode `docker compose up --build` (**sem** `--profile virtual`: o Wokwi é o dispositivo).
   - Sem Docker (Windows): `.\backend_wokwi\iniciar_wokwi.ps1`
3. Painel: `streamlit run painel/app.py`.

Importante: ligue **só um dispositivo por vez** com esse prefixo (Wokwi **ou** dispositivo virtual).
Sem internet, use `NUVIA_CLIMA=arquivo`: tudo funciona, mas a IA não decide (o backend registra `clima_indisponivel` e usa a regra de limiar).

## Scripts disponíveis (Windows)
| Script | Para quê |
|---|---|
| `iniciar_wokwi.ps1` | IA decide (clima ao vivo; precisa de internet) |
| `iniciar_wokwi_veto.ps1` | IA + **veto de seca** (o veto já está aplicado em `app/`; este script o liga em 14 %) |
| `iniciar_wokwi_limiar.ps1` | Sem IA (clima por arquivo → regra de limiar). Para internet ruim |

Detalhes do veto em `docs/VETO_DE_SECA.md`; passo a passo da apresentação em `docs/ROTEIRO_DEMONSTRACAO.md`.
