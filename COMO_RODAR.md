# Como rodar o Nuvia (Windows, PowerShell, sem Docker)

Tudo já está integrado nesta pasta (backend da Lívia + modelo da Stefanne + painel, firmware, validação e veto de seca).
Abra **esta pasta** (a que contém `app/`, `ia/`, `data/`) no VS Code: *File → Open Folder*.

## 0. Só na primeira vez
```powershell
python -m pip install -r requirements.txt
python -m pip install -r requirements-anne.txt
```

## 1. Wokwi (navegador)
No `config.h` do Wokwi: `#define PREFIXO "nuvia-ufv-sin323-nrm46ry4"` (igual ao dos scripts) e aperte play.
Só um dispositivo por vez com esse prefixo (Wokwi **ou** dispositivo virtual).

## 2. Backend (Terminal 1) — escolha UMA versão
```powershell
Set-ExecutionPolicy -Scope Process Bypass
Remove-Item data\nuvia.db -ErrorAction SilentlyContinue     # banco limpo: a 1ª leitura já gera decisão
```
| Quero mostrar | Comando |
|---|---|
| IA decidindo, **sem** veto (o "antes") | `.\backend_wokwi\iniciar_wokwi.ps1` |
| IA **com veto de seca** (o "depois") | `.\backend_wokwi\iniciar_wokwi_veto.ps1` |
| Sem IA (internet ruim) | `.\backend_wokwi\iniciar_wokwi_limiar.ps1` |

Para trocar de versão: Ctrl+C no Terminal 1, apague o banco de novo e rode o outro script.
Atenção: o comando leva `.\backend_wokwi\` na frente (não basta digitar o nome do script).

## 3. Painel (Terminal 2, outro "+")
```powershell
python -m streamlit run painel/app.py
```

## 4. Demonstração do veto
1. Potenciômetro em raw ≈ 3062 (solo ≈ 11 %).
2. Com `iniciar_wokwi.ps1`: a IA diz "Não irrigar" (captura do "antes").
3. Ctrl+C, apague o banco, rode `iniciar_wokwi_veto.ps1`: aparece a caixa amarela **Veto de seca** e o LED verde acende.

Para a bomba andar mais rápido na demo, `SEGUNDOS_POR_MINUTO` em `config.h` (Wokwi) pode ser 2.

## Testes
```powershell
python -m pytest -q tests
```
(inclui `tests/test_veto_seca.py`). Se o `pytest` não estiver instalado: `python -m pip install pytest`.
