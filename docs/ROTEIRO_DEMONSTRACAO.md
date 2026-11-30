# Roteiro de demonstração (protótipo físico, Wokwi, backend e painel)

O prefixo MQTT está em `backend_wokwi/LEIA-ME_WOKWI.md`. **Não** o mostre no pôster nem no vídeo. Comandos detalhados: [`COMO_RODAR.md`](../COMO_RODAR.md).

## 0. Antes de começar (30 min antes)
1. **Rede:** use o hotspot do celular (ou a rede do local, se testada). O backend precisa de internet para o clima ao vivo (Open-Meteo) e para o broker público.
2. **Protótipo físico:** ESP32 com cabo USB bom (alimentação estável), sensor de solo no vaso, bomba na água e a bomba **nunca a seco**. Confira o `PREFIXO` e o Wi-Fi no `config.h` gravado na placa.
3. **Wokwi (para o veto):** aberto, `PREFIXO` igual ao do backend, potenciômetro em raw ≈ 2050 (solo ≈ 24 %, úmido). `SEGUNDOS_POR_MINUTO` em 2 acelera a bomba na demo.
4. **Terminal 1** (raiz do projeto): `Remove-Item data\nuvia.db` e o script do backend (seção 2). **Terminal 2:** `python -m streamlit run painel/app.py`.
5. No painel: "dispositivo online" e a origem do dispositivo (`esp32` ou `wokwi`). **Tenha o vídeo gravado de reserva e o pôster à mão.**
6. **Só um dispositivo por vez** com o mesmo prefixo: ou o protótipo físico, ou o Wokwi.

## 1. Protótipo físico: leituras, irrigação manual e emergência
1. Mostre no painel a umidade do solo, a temperatura e a umidade do ar chegando do sensor, e o gráfico com as linhas de capacidade de campo, gatilho e ponto de murcha.
2. Aba **Controles**: minutos = **2**, clique **Irrigar**. A bomba liga; a aba **Irrigações** registra o comando e o estado passa a "executado" quando termina.
3. **Emergência:** clique **PARAR TUDO**. A bomba desliga, o banner aparece no painel e um novo comando é recusado. Depois, **Liberar emergência**.
4. Fale: "o produtor sempre pode assumir; os limites de 30 min por ciclo, 6 h de intervalo e 60 min por dia valem no backend **e** no firmware".
   (Se aparecer `RECUSADA: limite_diario` depois de vários testes, é o limite funcionando; reinicie o dispositivo para zerar.)

## 2. Subir o backend (antes ou entre as demonstrações)
Na raiz do projeto:
```powershell
# Ctrl+C no terminal do backend, se estiver rodando; feche-o e abra um terminal novo ao trocar de versão
Remove-Item data\nuvia.db                      # banco limpo: a 1ª leitura já gera uma decisão
.\backend_wokwi\iniciar_wokwi.ps1             # IA decide (clima ao vivo, precisa de internet), sem veto
```
Alternativas: `iniciar_wokwi_limiar.ps1` (sem IA: regra de limiar, para internet ruim) e `iniciar_wokwi_veto.ps1` (IA + veto de seca).
**Lembre:** o backend decide **uma vez por hora**; por isso o banco limpo e a primeira leitura são o jeito de ver uma decisão na hora. O veto fica guardado na sessão do PowerShell:
ao trocar entre os scripts, use um terminal novo.

## 3. Decisão automática e veto de seca (Wokwi)
1. Com `iniciar_wokwi.ps1` (sem veto), mova o potenciômetro para **raw ≈ 3062** (solo ≈ 11 %, quase no ponto de murcha). A IA mostra **"Não irrigar"**: é o achado do projeto.
2. Em um **terminal novo**: apague o banco e rode `iniciar_wokwi_veto.ps1`. Na primeira leitura aparece a caixa amarela **"Veto de seca"**: o modelo mandou esperar, mas a regra de segurança irrigou (até 30 min) e o LED verde acende.
   A aba **Decisões e justificativas** mostra o "Por quê" (desmarque "só decisões de irrigar" para ver todas).
3. Uma segunda decisão logo depois será **bloqueada pelo intervalo mínimo de 6 h**, mostrando que os limites valem também para o veto.
4. Se a bomba ficar ligada por muito tempo, use **PARAR TUDO** e libere.
5. Com o protótipo físico, o veto só age com a umidade lida ≤ 17,6 %; veja o "teste do veto" em `COMO_RODAR.md` (seção 5, item 7).

## 4. O que dizer à banca (curto)
- **Problema:** irrigar na hora certa gastando menos água, sem a planta sofrer, em vez de irrigar por calendário ou "a olho".
- **IA:** Random Forest decide *se* e *por quantos minutos* irrigar a cada hora, a partir de umidade, tendência, clima e previsão de chuva.
- **Validação:** 90 dias simulados, mesmo clima para todas as estratégias: 59 % a 92 % menos água que um cronograma fixo. O RF **não** supera claramente a regra de limiar.
- **Achado crítico:** o RF espera chuva mesmo com a planta quase murcha; propusemos o veto de seca (por nível, implementado; por persistência, simulado).
- **Limites honestos:** solo e previsão simulados (validação circular), uma cultura e um solo, falha silenciosa de sensor, QoS 0 no firmware, broker público, sem teste em lavoura.

## 5. Pitch de 5 minutos (estrutura)
Ordem pedida: **Problema → Solução → Papel da IA → Demonstração → Resultados.** Defina o expositor principal e ensaie com cronômetro.

| Bloco | Tempo | Conteúdo |
|---|---|---|
| Problema | ~45 s | Quem irriga (produtor), como faz hoje (calendário ou "a olho"), o que se perde (água em excesso ou estresse da planta). |
| Solução | ~60 s | Sensor de solo e do ar + previsão de chuva + decisão automática com segurança + painel. Mostre o pôster (arquitetura). |
| Papel da IA | ~60 s | O que o Random Forest recebe e devolve (decisão e minutos); por que não só um limiar fixo (usa previsão, tendência e horário). |
| Demonstração | ~90 s | Painel, irrigação manual e emergência no protótipo; se der tempo, o veto de seca no Wokwi. |
| Resultados | ~45 s | Tabela do pôster: 59 % a 92 % menos água que o cronograma fixo; RF não consistentemente melhor que o limiar; limitações (simulado, sem campo). |