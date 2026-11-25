"""Configuração única do backend Nuvia (variáveis de ambiente + YAML da parte A).

Dois modos de operação:
  NUVIA_MODO=virtual   -> dispositivo virtual; clima vem do CSV (offline, repetível)
  NUVIA_MODO=hardware  -> ESP32 real; clima e previsão vêm da API (com cache e plano B)
Os limites de segurança vêm do mesmo YAML do simulador (fonte única: parte A).
"""
from __future__ import annotations
import os
from dataclasses import dataclass, field
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[1]


def _env(nome: str, padrao: str) -> str:
    return os.environ.get(nome, padrao)


def _yaml() -> dict:
    caminho = Path(_env("NUVIA_CONFIG_YAML", str(ROOT / "ia" / "config" / "config_cultura_solo.yaml")))
    with caminho.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


@dataclass
class Settings:
    modo: str = field(default_factory=lambda: _env("NUVIA_MODO", "virtual"))
    campo: str = field(default_factory=lambda: _env("NUVIA_CAMPO", "campo01"))
    # MQTT
    mqtt_host: str = field(default_factory=lambda: _env("MQTT_HOST", "localhost"))
    mqtt_port: int = field(default_factory=lambda: int(_env("MQTT_PORT", "1883")))
    mqtt_user: str = field(default_factory=lambda: _env("MQTT_USER", ""))
    mqtt_senha: str = field(default_factory=lambda: _env("MQTT_SENHA", ""))
    # Em broker público use um prefixo exclusivo, ex.: nuvia-ufv-sin323-x7k2
    prefixo: str = field(default_factory=lambda: _env("NUVIA_PREFIXO", "nuvia"))
    # Banco
    db_url: str = field(default_factory=lambda: _env("NUVIA_DB", f"sqlite:///{ROOT / 'data' / 'nuvia.db'}"))
    # Clima
    clima_fonte: str = field(default_factory=lambda: _env("NUVIA_CLIMA", ""))  # arquivo | api
    clima_csv: str = field(default_factory=lambda: _env("NUVIA_CLIMA_CSV", str(ROOT / "ia" / "data" / "clima_90_dias.csv")))
    nivel_previsao: str = field(default_factory=lambda: _env("NUVIA_NIVEL_PREVISAO", "leve"))  # leve | forte
    cache_previsao: str = field(default_factory=lambda: _env("NUVIA_CACHE_PREVISAO", str(ROOT / "data" / "previsao_cache.json")))
    previsao_ttl_min: int = field(default_factory=lambda: int(_env("NUVIA_PREVISAO_TTL_MIN", "60")))
    previsao_max_idade_h: int = field(default_factory=lambda: int(_env("NUVIA_PREVISAO_MAX_IDADE_H", "6")))
    user_agent: str = field(default_factory=lambda: _env("NUVIA_USER_AGENT", "nuvia-ufv-sin323 (contato: preencher@email)"))
    # Bomba real: vazão medida (mm/min sobre a área irrigada). Vazio = igual à do modelo.
    vazao_real_mm_min: str = field(default_factory=lambda: _env("NUVIA_VAZAO_REAL_MM_MIN", ""))
    # Token da API (header X-API-Key) exigido nos endpoints que mudam o estado: modo, manual/irrigar, emergencia.
    # Vazio é aceito só em modo virtual; em modo hardware a API se recusa a subir sem token.
    api_token: str = field(default_factory=lambda: _env("NUVIA_API_TOKEN", ""))
    # Segurança extra (além do YAML)
    max_min_dia: float = field(default_factory=lambda: float(_env("NUVIA_MAX_MIN_DIA", "60")))
    leitura_timeout_s: int = field(default_factory=lambda: int(_env("NUVIA_LEITURA_TIMEOUT_S", "7200")))
    # DHT11 falha com frequência: se temp/umidade do ar vierem nulas ou absurdas, reaproveita a última leitura válida
    # com até esta idade (horas); passou disso, o modelo fica sem esses atributos e o decisor cai na regra de limiar.
    ar_max_idade_h: float = field(default_factory=lambda: float(_env("NUVIA_AR_MAX_IDADE_H", "3")))
    comando_ttl_s: int = field(default_factory=lambda: int(_env("NUVIA_COMANDO_TTL_S", "300")))
    # VETO DE SECA (proposta da frente C): se a umidade do solo estiver neste valor (%) ou abaixo, irriga pela regra de limiar
    # MESMO que o modelo tenha dito "esperar" ou haja previsão de chuva. 0 = desligado (padrão). Sugestão: 14 (ponto de murcha = 11).
    veto_seca_pct: float = field(default_factory=lambda: float(_env("NUVIA_VETO_SECA_PCT", "0")))

    def __post_init__(self) -> None:
        y = _yaml()
        self.yaml = y
        sim, cult, solo = y["simulador"], y["cultura"], y["solo"]
        self.tempo_max_bomba_min = float(sim["tempo_max_bomba_min"])
        self.intervalo_min_h = float(sim["intervalo_min_irrigacao_h"])
        self.vazao_modelo_mm_min = float(y["regressao_duracao_v2"]["vazao_bomba_mm_por_min"])
        self.vazao_sim_mm_min = float(sim["vazao_bomba_mm_por_min"])
        self.cc = float(solo["capacidade_campo"]["valor"])
        self.pm = float(solo["ponto_murcha"]["valor"])
        self.zr = float(cult["profundidade_raiz_m"]["valor"])
        self.p = float(cult["fracao_deplecao_p"]["valor"])
        self.taw_mm = 1000.0 * (self.cc - self.pm) * self.zr
        self.raw_mm = self.p * self.taw_mm
        # Umidade (%) em que a depleção atinge RAW: gatilho agronômico da regra de limiar
        self.limiar_solo_pct = 100.0 * (self.cc - self.raw_mm / (1000.0 * self.zr))
        self.chuva_relevante_mm = float(y["rotulos"]["chuva_relevante_proximas_6h_mm"])
        self.lat = float(y["clima"]["latitude"])
        self.lon = float(y["clima"]["longitude"])
        if not self.clima_fonte:
            self.clima_fonte = "arquivo" if self.modo == "virtual" else "api"

    @property
    def fator_vazao(self) -> float:
        """minutos_bomba_real = minutos_modelo * fator. O modelo v2 assume vazao_modelo_mm_min."""
        if not self.vazao_real_mm_min:
            return 1.0
        return self.vazao_modelo_mm_min / float(self.vazao_real_mm_min)

    def topico(self, campo: str, nome: str) -> str:
        return f"{self.prefixo}/{campo}/{nome}"


def get_settings() -> Settings:
    return Settings()
