// Nuvia — firmware do ESP32 (frente C, Anne). Mesmo contrato MQTT/JSON v1 do dispositivo virtual da Lívia.
// Faz: lê solo + DHT -> publica leitura; assina comando/emergencia; aplica limites de segurança no PRÓPRIO
// dispositivo; sem conexão usa regra local de limiar; LWT/status; botão de emergência.
#include <WiFi.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include <DHT.h>
#include <Preferences.h>
#include <time.h>
#include "config.h"
#include "calibracao.h"
#include "logica_local.h"

WiFiClient rede;
PubSubClient mqtt(rede);
DHT dht(PINO_DHT, DHT_TIPO);
Preferences prefs;

const Limites LIM = {TEMPO_MAX_BOMBA_MIN, INTERVALO_MIN_H, MAX_MIN_DIA, LIMIAR_LOCAL_PCT};

String tLeitura, tComando, tStatus, tEmerg;

// ---- estado -------------------------------------------------------------------
bool bombaLigada = false;
unsigned long bombaFimMs = 0;
float bombaMinutos = 0;
char bombaCmdId[24] = "";
bool emergenciaBackend = false, emergenciaLocal = false;
float minutosHoje = 0;
int diaDoAno = -1;
unsigned long ultimaIrrigMs = 0;      // millis() da última irrigação (0 = nunca neste boot)
bool temUltimaIrrig = false;
unsigned long ultimoOnlineMs = 0, ultimaLeituraMs = 0, ultimaRegraLocalMs = 0, ultimaTentativaMs = 0;
bool offlineLocal = false;
int ultimoRaw = -1, igualSeguidas = 0;
float ultimoSoloPct = NAN;
bool ultimoSensorOk = false;
bool ntpOk = false;
bool lastBotao = HIGH;

bool emergenciaAtiva() { return emergenciaBackend || emergenciaLocal; }
const char* modoLocal() { return emergenciaAtiva() ? "emergencia" : (offlineLocal ? "offline_limiar" : "normal"); }

float horasDesdeUltima() {
  if (!temUltimaIrrig) return 1e6f;
  return (millis() - ultimaIrrigMs) / 1000.0f / SEGUNDOS_POR_HORA;
}

String agoraISO() {
  if (!ntpOk) return "";
  time_t t = time(nullptr);
  struct tm tm; localtime_r(&t, &tm);
  char b[40]; strftime(b, sizeof b, "%Y-%m-%dT%H:%M:%S-03:00", &tm);
  return String(b);
}

// ---- publicação ----------------------------------------------------------------
void publicarStatus(const char* ackId = nullptr, const char* resultado = nullptr, float minExec = 0, const char* motivo = "") {
  JsonDocument d;
  d["v"] = 1; d["online"] = true; d["fw"] = FW_VERSAO; d["modo_local"] = modoLocal();
  String ts = agoraISO(); if (ts.length()) d["ts"] = ts;
  if (ackId) {
    JsonObject a = d["ack"].to<JsonObject>();
    a["cmd_id"] = ackId; a["resultado"] = resultado; a["minutos_executados"] = minExec; a["motivo"] = motivo;
  }
  char buf[320]; size_t n = serializeJson(d, buf);
  mqtt.publish(tStatus.c_str(), (const uint8_t*)buf, n, ackId == nullptr);  // sem ack => retain (online/modo)
}

void publicarLeitura(int raw, float soloPct, bool sensorOk, float temp, float umid) {
  JsonDocument d;
  d["v"] = 1; d["campo"] = CAMPO; d["origem"] = ORIGEM;
  String ts = agoraISO(); if (ts.length()) d["ts"] = ts;
  if (sensorOk) { d["solo_pct"] = serialized(String(soloPct, 2)); } else { d["solo_pct"] = nullptr; }
  d["solo_raw"] = raw;
  // DHT falhou (NaN) -> null, NUNCA 0 (contrato)
  if (isnan(temp)) d["temp_c"] = nullptr; else d["temp_c"] = serialized(String(temp, 1));
  if (isnan(umid)) d["umid_ar_pct"] = nullptr; else d["umid_ar_pct"] = serialized(String(umid, 1));
  d["bomba"] = bombaLigada; d["sensor_ok"] = sensorOk;
  char buf[360]; size_t n = serializeJson(d, buf);
  mqtt.publish(tLeitura.c_str(), (const uint8_t*)buf, n, false);
}

// ---- bomba -----------------------------------------------------------------------
void desligarBomba(const char* resultado, const char* motivo) {
  if (!bombaLigada) return;
  float exec = (millis() - (bombaFimMs - (unsigned long)(bombaMinutos * SEGUNDOS_POR_MINUTO * 1000UL))) / 1000.0f / SEGUNDOS_POR_MINUTO;
  if (exec > bombaMinutos) exec = bombaMinutos;
  digitalWrite(PINO_RELE, LOW);
  bombaLigada = false;
  Serial.printf("[bomba] OFF (%.1f min) %s\n", exec, motivo);
  if (mqtt.connected() && bombaCmdId[0]) publicarStatus(bombaCmdId, resultado, exec, motivo);
  bombaCmdId[0] = 0;
}

bool ligarBomba(float minutos, const char* cmdId, bool manual) {
  Veredito v = autorizarIrrigacao(minutos, LIM, emergenciaAtiva(), bombaLigada, horasDesdeUltima(), minutosHoje, manual);
  if (v.minutos <= 0) {
    Serial.printf("[bomba] RECUSADA: %s\n", v.motivo);
    if (cmdId && mqtt.connected()) publicarStatus(cmdId, "recusado", 0, v.motivo);
    return false;
  }
  bombaLigada = true; bombaMinutos = v.minutos;
  bombaFimMs = millis() + (unsigned long)(v.minutos * SEGUNDOS_POR_MINUTO * 1000UL);
  strlcpy(bombaCmdId, cmdId ? cmdId : "", sizeof bombaCmdId);
  ultimaIrrigMs = millis(); temUltimaIrrig = true;
  minutosHoje += v.minutos;
  prefs.putFloat("minhoje", minutosHoje);
  digitalWrite(PINO_RELE, HIGH);
  Serial.printf("[bomba] ON %.1f min%s\n", v.minutos, v.limitado ? " (limitado pelo firmware)" : "");
  return true;
}

// ---- MQTT: comandos -----------------------------------------------------------------
bool comandoExpirado(const char* expiraEm) {
  if (!ntpOk || !expiraEm) return false;       // sem NTP o firmware ignora expira_em (contrato)
  int Y, M, D, h, m, s;
  if (sscanf(expiraEm, "%d-%d-%dT%d:%d:%d", &Y, &M, &D, &h, &m, &s) != 6) return false;
  struct tm tm = {}; tm.tm_year = Y - 1900; tm.tm_mon = M - 1; tm.tm_mday = D; tm.tm_hour = h; tm.tm_min = m; tm.tm_sec = s;
  setenv("TZ", "UTC0", 1); tzset();            // expira_em vem em UTC
  time_t exp = mktime(&tm);
  setenv("TZ", "<-03>3", 1); tzset();
  return time(nullptr) > exp;
}

void aoReceber(char* topico, byte* payload, unsigned int n) {
  JsonDocument d;
  if (deserializeJson(d, payload, n)) { Serial.println("[mqtt] JSON inválido"); return; }
  String t(topico);
  if (t == tEmerg) {
    emergenciaBackend = d["ativa"] | false;
    Serial.printf("[emergencia] backend=%d\n", emergenciaBackend);
    if (emergenciaAtiva()) desligarBomba("executado", "emergencia");
    publicarStatus();
    return;
  }
  const char* id = d["cmd_id"] | "";
  const char* acao = d["acao"] | "";
  if (!strcmp(acao, "parar")) {
    desligarBomba("executado", "parar");
    if (bombaCmdId[0] == 0 && id[0]) publicarStatus(id, "executado", 0, "parar");
    return;
  }
  if (!strcmp(acao, "ligar")) {
    if (comandoExpirado(d["expira_em"].as<const char*>())) { publicarStatus(id, "expirado", 0, "comando velho"); return; }
    const char* origem = d["origem"] | "";
    ligarBomba(d["minutos"] | 0.0f, id, !strcmp(origem, "manual"));  // limites locais sempre aplicados
  }
}

// ---- conexão --------------------------------------------------------------------------
unsigned long ultimaTentativaWifiMs = 0;

void conectar() {
  if (WiFi.status() != WL_CONNECTED) {
    // o setup() já chamou WiFi.begin(); só refaz a tentativa a cada 15 s (chamar begin() a todo loop dá o erro
    // "wifi:sta is connecting, cannot set config")
    if (millis() - ultimaTentativaWifiMs > 15000) {
      ultimaTentativaWifiMs = millis();
      WiFi.disconnect();
      WiFi.begin(WIFI_SSID, WIFI_SENHA);
    }
    return;
  }
  if (mqtt.connected()) return;
  if (millis() - ultimaTentativaMs < 3000) return;
  ultimaTentativaMs = millis();
  String id = String("nuvia-") + CAMPO + "-" + String((uint32_t)ESP.getEfuseMac(), HEX);
  const char* lwt = "{\"v\":1,\"online\":false}";
  if (mqtt.connect(id.c_str(), nullptr, nullptr, tStatus.c_str(), 1, true, lwt)) {
    mqtt.subscribe(tComando.c_str(), 1);
    mqtt.subscribe(tEmerg.c_str(), 1);
    publicarStatus();
    Serial.println("[mqtt] conectado");
  }
}

// ---- sensor ------------------------------------------------------------------------------
void ciclarLeitura() {
  int raw = lerSoloBruto();
  bool ok = rawPlausivel(raw, SOLO_RAW_MIN_OK, SOLO_RAW_MAX_OK);
#if DETECTAR_TRAVAMENTO
  if (ultimoRaw >= 0 && abs(raw - ultimoRaw) <= TRAVADO_TOLERANCIA_RAW) igualSeguidas++; else igualSeguidas = 0;
  if (igualSeguidas >= TRAVADO_N_LEITURAS) ok = false;
#endif
  ultimoRaw = raw;
  float pct = ok ? rawParaPct(raw, SOLO_RAW_AR, SOLO_RAW_AGUA, SOLO_PCT_AGUA) : NAN;
  float t = dht.readTemperature(), u = dht.readHumidity();   // NaN se falhar
  ultimoSoloPct = pct; ultimoSensorOk = ok;
  digitalWrite(PINO_LED_ERRO, (!ok || emergenciaAtiva()) ? HIGH : LOW);
  Serial.printf("[leitura] raw=%d solo=%.1f%% ok=%d T=%.1f UR=%.1f bomba=%d\n", raw, ok ? pct : -1.0f, ok, t, u, bombaLigada);
  if (mqtt.connected()) publicarLeitura(raw, pct, ok, t, u);
}

void regraLocalOffline() {
  // Sem conexão: aplica o limiar local + limites. Sensor falho => não irriga (como o backend).
  if (!ultimoSensorOk || isnan(ultimoSoloPct) || bombaLigada) return;
  float m = minutosRegraLocal(ultimoSoloPct, LIM, CC_PCT, ZR_M, VAZAO_MM_MIN);
  if (m > 0) { Serial.println("[offline] regra local de limiar"); ligarBomba(m, nullptr, false); }
}

void setup() {
  Serial.begin(115200);
  pinMode(PINO_RELE, OUTPUT); digitalWrite(PINO_RELE, LOW);
  pinMode(PINO_LED_ERRO, OUTPUT); pinMode(PINO_EMERG, INPUT_PULLUP);
  analogReadResolution(12);
  dht.begin();
  prefs.begin("nuvia", false);
  minutosHoje = prefs.getFloat("minhoje", 0);   // sobrevive a reinício (reboot não zera o limite diário)
  diaDoAno = prefs.getInt("dia", -1);
  tLeitura = String(PREFIXO) + "/" + CAMPO + "/leitura";
  tComando = String(PREFIXO) + "/" + CAMPO + "/comando";
  tStatus  = String(PREFIXO) + "/" + CAMPO + "/status";
  tEmerg   = String(PREFIXO) + "/" + CAMPO + "/emergencia";
  mqtt.setServer(MQTT_HOST, MQTT_PORTA);
  mqtt.setBufferSize(640);
  mqtt.setKeepAlive(120);   // o Wokwi roda mais devagar que o relógio real: com o padrão (15 s) o broker derrubava a conexão
  mqtt.setCallback(aoReceber);
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_SENHA);
  configTzTime("<-03>3", "pool.ntp.org", "time.google.com");
  Serial.println("[nuvia] iniciado: " FW_VERSAO);
}

void loop() {
  unsigned long agora = millis();
  conectar();
  mqtt.loop();
  bool online = mqtt.connected();
  if (online) { ultimoOnlineMs = agora; if (offlineLocal) { offlineLocal = false; publicarStatus(); } }
  else if (!offlineLocal && agora - ultimoOnlineMs > OFFLINE_APOS_S * 1000UL) { offlineLocal = true; Serial.println("[modo] offline_limiar"); }

  if (!ntpOk && time(nullptr) > 1700000000) ntpOk = true;
  if (ntpOk) {                                    // zera o contador diário na virada do dia
    struct tm tm; time_t t = time(nullptr); localtime_r(&t, &tm);
    if (tm.tm_yday != diaDoAno) { diaDoAno = tm.tm_yday; minutosHoje = 0; prefs.putInt("dia", diaDoAno); prefs.putFloat("minhoje", 0); }
  }

  // botão de emergência (alterna). Local: vale mesmo sem conexão.
  bool b = digitalRead(PINO_EMERG);
  if (lastBotao == HIGH && b == LOW) {
    emergenciaLocal = !emergenciaLocal;
    Serial.printf("[emergencia] botão local=%d\n", emergenciaLocal);
    if (emergenciaAtiva()) desligarBomba("executado", "emergencia");
    if (online) publicarStatus();
    delay(200);
  }
  lastBotao = b;

  // fim do tempo da bomba
  if (bombaLigada && (long)(agora - bombaFimMs) >= 0) desligarBomba("executado", "");

  if (agora - ultimaLeituraMs >= PERIODO_LEITURA_S * 1000UL || ultimaLeituraMs == 0) { ultimaLeituraMs = agora; ciclarLeitura(); }
  if (offlineLocal && agora - ultimaRegraLocalMs >= PERIODO_REGRA_LOCAL_S * 1000UL) { ultimaRegraLocalMs = agora; regraLocalOffline(); }
}
