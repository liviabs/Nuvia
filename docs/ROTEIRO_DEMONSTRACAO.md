# Roteiro de demonstração (Wokwi + backend + painel)

Prefixo MQTT combinado: veja `backend_wokwi/LEIA-ME_WOKWI.md`. **Não** mostre o prefixo no pôster.

## 0. Antes de começar (10 min antes da apresentação)
1. Wokwi aberto, `PREFIXO` igual ao do backend, potenciômetro em **raw ≈ 2050** (solo ≈ 24 %, úmido). Para a demo, `SEGUNDOS_POR_MINUTO` em `config.h` pode ficar em **2** (1 "minuto" de bomba = 2 s) para não esperar.
2. Terminal 1 (raiz do Nuvia-main): `Remove-Item data\nuvia.db` e depois o script do backend (ver passo 2 ou 3).
3. Terminal 2: `python -m streamlit run painel/app.py`.
4. Confira no painel: "dispositivo online" e "origem do dispositivo: wokwi". **Tenha o vídeo gravado de reserva.**

## 1. Irrigação manual
1. No painel, aba **Controles**: minutos = **2**, clique **Irrigar**.
2. O que mostrar: no Wokwi o **LED verde** acende e o monitor serial mostra `[bomba] ON 2.0 min`; no painel a aba **Irrigações** registra o comando e o estado muda para executado.
3. **Emergência:** clique **PARAR TUDO**: LED vermelho aceso, banner no painel, a bomba não liga. Tente irrigar de novo (será recusado) e depois **Liberar emergência**.
4. Fale: "o produtor sempre pode assumir; os limites de 30 min por ciclo e 60 min/dia valem no backend **e** no firmware".
   (Se aparecer `RECUSADA: limite_diario` depois de vários testes, é o limite funcionando; reinicie o Wokwi para zerar.)

## 2. Subir o backend (antes ou entre as demonstrações)
Raiz do Nuvia-main, com o prefixo já combinado:
```powershell
# Ctrl+C no terminal do backend, se estiver rodando
Remove-Item data\nuvia.db                      # banco limpo: a 1ª leitura já gera uma decisão
.\backend_wokwi\iniciar_wokwi.ps1             # IA decide (clima ao vivo, precisa de internet)
```
Alternativas: `iniciar_wokwi_limiar.ps1` (sem IA: regra de limiar, para internet ruim) e `iniciar_wokwi_veto.ps1` (IA + veto de seca).
**Lembre:** o backend decide **uma vez por hora**; por isso o banco limpo e a primeira leitura são o jeito de ver uma decisão na hora.

## 3. Decisão automática e veto de seca
1. Com o backend do veto no ar (`iniciar_wokwi_veto.ps1`; exige copiar os arquivos de `backend_wokwi/veto_seca/`, veja `docs/VETO_DE_SECA.md`), mova o potenciômetro para **raw ≈ 3062** (solo ≈ 11 %, quase no ponto de murcha).
2. Na primeira leitura depois do banco limpo, o painel mostra uma caixa amarela **"Veto de seca"**: o modelo mandou esperar, mas a regra de segurança irrigou (até 30 min). O LED verde acende. A aba **Decisões e justificativas** mostra o texto do "Por quê" (desmarque "só decisões de irrigar" se quiser ver todas).
3. Sem o veto (`iniciar_wokwi.ps1`) você verá a IA dizer "não irrigar" com o solo em 11 %: é o **achado do projeto**; mostre os dois lados, esse é o contraste mais forte da demonstração.
4. Se a bomba ficar ligada por muito tempo, use **PARAR TUDO** e libere.

## 4. O que dizer à banca (curto)
- **Problema:** irrigar na hora certa gastando menos água, sem a planta sofrer.
- **IA:** Random Forest decide *se* e *por quantos minutos* irrigar a cada hora, a partir de umidade, tendência, clima e previsão de chuva.
- **Validação:** 90 dias simulados, mesmo clima para todas as estratégias: 50–65 % menos água que um cronograma fixo, sem estresse relevante. O RF **não** supera claramente a regra de limiar.
- **Achado crítico:** o RF espera chuva mesmo com a planta quase murcha; propusemos e simulamos o veto de seca.
- **Limites honestos:** solo e previsão simulados (validação circular), uma cultura/um solo, falha silenciosa de sensor, QoS 0 no firmware, broker público.
