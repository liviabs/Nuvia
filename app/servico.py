"""Núcleo do backend: recebe leituras, decide, aplica segurança, comanda a bomba e registra tudo.

Independe de MQTT/HTTP: recebe `publicar(topico, payload_dict, qos, retain)` por injeção (facilita testes).
Tempo: `ts` das leituras é hora local (America/Sao_Paulo). No modo virtual é o tempo SIMULADO.
"""
from __future__ import annotations
import threading
import uuid
from datetime import datetime, timedelta, timezone
from typing import Callable
from zoneinfo import ZoneInfo

from sqlalchemy import func, select

from . import decisao, seguranca, sensor_ar
from .config import Settings
from .db import Comando, Decisao, EstadoCampo, Evento, Leitura

TZ = ZoneInfo("America/Sao_Paulo")
SEM_IRRIGACAO_H = 1_000_000  # mesmo valor usado no treino quando nunca houve irrigação


def parse_ts(valor: str | None) -> datetime:
    """ISO 8601 (com ou sem fuso) -> datetime local naive. Sem ts => agora."""
    if not valor:
        return datetime.now(TZ).replace(tzinfo=None)
    d = datetime.fromisoformat(valor.replace("Z", "+00:00"))
    if d.tzinfo is not None:
        d = d.astimezone(TZ).replace(tzinfo=None)
    return d


def agora_utc() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Servico:
    def __init__(self, s: Settings, Session, clima, publicar: Callable[[str, dict, int, bool], None], predict_fn=None):
        self.s, self.Session, self.clima, self.publicar, self.predict_fn = s, Session, clima, publicar, predict_fn
        self.lock = threading.RLock()

    # ---------- utilidades ----------
    def _estado(self, db, campo: str) -> EstadoCampo:
        e = db.get(EstadoCampo, campo)
        if e is None:
            e = EstadoCampo(campo=campo)
            db.add(e)
            db.flush()
        return e

    def _evento(self, db, campo: str, ts: datetime, tipo: str, detalhe: str = "") -> None:
        db.add(Evento(campo=campo, ts=ts, tipo=tipo, detalhe=detalhe))

    def _leitura_em(self, db, campo: str, alvo: datetime, atual: Leitura) -> float | None:
        """Leitura mais próxima de `alvo` (até 30 min depois dele e nunca no futuro de `atual`)."""
        q = (select(Leitura).where(Leitura.campo == campo, Leitura.ts <= min(alvo + timedelta(minutes=30), atual.ts),
                                   Leitura.ts >= alvo - timedelta(minutes=90), Leitura.sensor_ok == True)  # noqa: E712
             .order_by(Leitura.ts.desc()).limit(1))
        r = db.scalars(q).first()
        return r.solo_pct if r is not None else None

    def _ar_valido(self, db, campo: str, ts: datetime, atual: Leitura):
        """(temp, umidade, idade_h) do ar: a da leitura se plausível; senão a última válida até ar_max_idade_h atrás."""
        if sensor_ar.plausivel_ar(atual.temp_c, atual.umid_ar_pct):
            return atual.temp_c, atual.umid_ar_pct, 0.0
        q = (select(Leitura).where(Leitura.campo == campo, Leitura.ts < ts,
                                   Leitura.ts >= ts - timedelta(hours=self.s.ar_max_idade_h))
             .order_by(Leitura.ts.desc()).limit(50))
        for r in db.scalars(q):
            if sensor_ar.plausivel_ar(r.temp_c, r.umid_ar_pct):
                return r.temp_c, r.umid_ar_pct, round((ts - r.ts).total_seconds() / 3600, 2)
        return None, None, None

    def horas_desde_ultima(self, db, campo: str, ts: datetime) -> float:
        c = db.scalars(select(Comando).where(Comando.campo == campo, Comando.acao == "ligar",
                                             Comando.estado.in_(["enviado", "executado"]), Comando.ts <= ts)
                       .order_by(Comando.ts.desc()).limit(1)).first()
        return SEM_IRRIGACAO_H if c is None else int((ts - c.ts).total_seconds() // 3600)

    def minutos_hoje(self, db, campo: str, ts: datetime) -> float:
        ini = ts.replace(hour=0, minute=0, second=0, microsecond=0)
        v = db.scalar(select(func.coalesce(func.sum(Comando.minutos), 0.0)).where(
            Comando.campo == campo, Comando.acao == "ligar", Comando.estado.in_(["enviado", "executado"]),
            Comando.ts >= ini, Comando.ts <= ts))
        return float(v or 0.0)

    # ---------- features (contrato da parte A) ----------
    def montar_features(self, db, leitura: Leitura, clima: dict | None) -> dict:
        ts, campo = leitura.ts, leitura.campo
        # A parte A calcula lag_kh = umidade DEPOIS da hora t-k, que é a umidade ANTES da hora t-k+1.
        # Para reproduzir o treino: lag_kh = leitura em (ts - (k-1) h). Ver README (ponto a confirmar com a Stefanne).
        def lag(k: int) -> float:
            v = self._leitura_em(db, campo, ts - timedelta(hours=k - 1), leitura)
            return leitura.solo_pct if v is None else v

        temp, umid, ar_idade_h = self._ar_valido(db, campo, ts, leitura)
        f = {
            "solo_pct_antes": leitura.solo_pct, "temp_c": temp, "umid_ar_pct": umid, "ar_idade_h": ar_idade_h,
            "radiacao_w_m2": None, "chuva_mm": None, "chuva_acum_24h_mm": None,
            "solo_pct_lag_1h": lag(1), "solo_pct_lag_3h": lag(3), "solo_pct_lag_6h": lag(6),
            "hora": ts.hour, "dia_ano": ts.timetuple().tm_yday,
            "horas_desde_ultima_irrigacao": self.horas_desde_ultima(db, campo, ts),
            "previsao_chuva_6h_leve_mm": None, "previsao_chuva_6h_leve_sim": None,
        }
        if clima:
            f.update({"radiacao_w_m2": clima.get("radiacao_w_m2"), "chuva_mm": clima.get("chuva_mm"),
                      "chuva_acum_24h_mm": clima.get("chuva_acum_24h_mm"),
                      "previsao_chuva_6h_leve_mm": clima.get("previsao_chuva_6h_mm"),
                      "previsao_chuva_6h_leve_sim": clima.get("previsao_chuva_6h_sim")})
        return f

    # ---------- comandos ----------
    def _enviar_comando(self, db, campo: str, ts: datetime, acao: str, minutos: float, origem: str) -> Comando:
        cmd_id = uuid.uuid4().hex[:16]
        expira = agora_utc() + timedelta(seconds=self.s.comando_ttl_s)
        c = Comando(cmd_id=cmd_id, campo=campo, ts=ts, acao=acao, minutos=minutos, origem=origem)
        db.add(c)
        self.publicar(self.s.topico(campo, "comando"), {
            "v": 1, "cmd_id": cmd_id, "ts": ts.isoformat(), "acao": acao, "minutos": minutos,
            "origem": origem, "expira_em": expira.replace(tzinfo=timezone.utc).isoformat(),
        }, 1, False)
        if acao == "ligar":
            self._estado(db, campo).bomba_ligada_ate = ts + timedelta(minutes=minutos)
        return c

    def _ctx(self, db, campo: str, ts: datetime, solo: float | None, sensor_ok: bool, bomba_flag: bool) -> seguranca.ContextoSeguranca:
        est = self._estado(db, campo)
        ligada = bomba_flag or (est.bomba_ligada_ate is not None and est.bomba_ligada_ate > ts)
        return seguranca.ContextoSeguranca(
            emergencia=est.emergencia, sensor_ok=sensor_ok, solo_pct=solo, bomba_ligada=ligada,
            horas_desde_ultima_irrigacao=self.horas_desde_ultima(db, campo, ts),
            minutos_hoje=self.minutos_hoje(db, campo, ts), tempo_max_bomba_min=self.s.tempo_max_bomba_min,
            intervalo_min_h=self.s.intervalo_min_h, max_min_dia=self.s.max_min_dia,
            solo_min_valido=self.s.pm * 100 - 5, solo_max_valido=self.s.cc * 100 + 10)

    # ---------- entrada: leitura ----------
    def _buscar_clima(self, ts: datetime) -> tuple[dict | None, str | None]:
        """Consulta o clima (pode demorar: rede). Fica FORA do lock para não travar emergência/manual."""
        try:
            return self.clima.obter(ts), None
        except Exception as e:
            return None, type(e).__name__

    def on_leitura(self, p: dict) -> dict | None:
        ts = parse_ts(p.get("ts"))
        solo = p.get("solo_pct")
        clima_pre = None
        if seguranca.sensor_plausivel(solo, bool(p.get("sensor_ok", True)) and solo is not None,
                                      self.s.pm * 100 - 5, self.s.cc * 100 + 10):
            clima_pre = self._buscar_clima(ts)  # antes do lock; o cache do ClimaAPI evita chamadas repetidas
        with self.lock, self.Session() as db:
            campo = p.get("campo") or self.s.campo
            lt = Leitura(campo=campo, ts=ts, recebido_em=agora_utc(), solo_pct=solo, solo_raw=p.get("solo_raw"),
                         temp_c=p.get("temp_c"), umid_ar_pct=p.get("umid_ar_pct"), bomba=bool(p.get("bomba", False)),
                         sensor_ok=bool(p.get("sensor_ok", True)) and solo is not None, origem=p.get("origem", "esp32"))
            db.add(lt)
            est = self._estado(db, campo)
            if not est.online:
                self._evento(db, campo, ts, "dispositivo_online", "leituras voltaram")
            est.online = True
            if est.ultima_decisao_ts is not None and ts < est.ultima_decisao_ts - timedelta(hours=2):
                # relógio voltou (ex.: dispositivo virtual reiniciado com o banco antigo): sem isto o backend
                # acharia que as horas já foram decididas e ficaria mudo até a data antiga ser alcançada.
                self._evento(db, campo, ts, "relogio_voltou",
                             f"leitura de {ts:%Y-%m-%d %H:%M} anterior à última decisão ({est.ultima_decisao_ts:%Y-%m-%d %H:%M}); marcador reiniciado")
                est.ultima_decisao_ts = None
            db.flush()
            # decide no máximo 1x por hora (o modelo foi treinado com passo horário)
            hora = ts.replace(minute=0, second=0, microsecond=0)
            if est.ultima_decisao_ts is not None and est.ultima_decisao_ts.replace(minute=0, second=0, microsecond=0) >= hora:
                db.commit()
                return None
            plausivel = seguranca.sensor_plausivel(lt.solo_pct, lt.sensor_ok, self.s.pm * 100 - 5, self.s.cc * 100 + 10)
            if not plausivel:
                # Leitura ruim NÃO consome a hora: a próxima leitura boa ainda pode decidir.
                # Registra a decisão "sensor_invalido" só uma vez por hora, para não poluir o painel.
                ja = db.scalars(select(Decisao).where(Decisao.campo == campo, Decisao.ts >= hora,
                                                      Decisao.bloqueio == "sensor_invalido").limit(1)).first()
                if ja is not None:
                    db.commit()
                    return None
            else:
                est.ultima_decisao_ts = ts
            resultado = self._decidir_e_agir(db, lt, est, clima_pre)
            db.commit()
            return resultado

    def _decidir_e_agir(self, db, lt: Leitura, est: EstadoCampo, clima_pre=None) -> dict:
        campo, ts = lt.campo, lt.ts
        plausivel = seguranca.sensor_plausivel(lt.solo_pct, lt.sensor_ok, self.s.pm * 100 - 5, self.s.cc * 100 + 10)
        if not plausivel:
            self._evento(db, campo, ts, "sensor_invalido", f"solo_pct={lt.solo_pct} sensor_ok={lt.sensor_ok}")
            d = Decisao(campo=campo, ts=ts, origem="seguranca", irrigar_modelo=False, minutos_modelo=0, minutos_final=0,
                        executada=False, bloqueio="sensor_invalido",
                        motivo="Não irrigar — sensor de solo inválido ou fora de faixa; sem decisão automática até normalizar.")
            db.add(d)
            return {"decisao": d.motivo}
        clima, erro_clima = clima_pre if clima_pre is not None else self._buscar_clima(ts)
        if erro_clima:
            self._evento(db, campo, ts, "clima_erro", erro_clima)
        if clima is None:
            self._evento(db, campo, ts, "clima_indisponivel", "usando regra de limiar")
        elif clima.get("previsao_chuva_6h_mm") is None:
            self._evento(db, campo, ts, "previsao_indisponivel", "modelo reserva (sem previsão)")
        f = self.montar_features(db, lt, clima)
        res = decisao.decidir(f, self.s, predict_fn=self.predict_fn)
        veto = self.s.cc * 100 - 1.0
        motivo, minutos_final, bloqueio, executada = res.motivo, 0.0, None, False
        if res.irrigar and res.origem != "limiar" and lt.solo_pct > veto:
            bloqueio, motivo = "solo_umido", f"Não irrigar — veto de segurança: solo em {lt.solo_pct:.1f}% (próximo da capacidade de campo). {res.motivo}"
        elif res.irrigar:
            min_real = res.minutos * self.s.fator_vazao
            ctx = self._ctx(db, campo, ts, lt.solo_pct, lt.sensor_ok, lt.bomba)
            minutos_final, bloq = seguranca.aplicar(min_real, ctx)
            if minutos_final <= 0:
                bloqueio, motivo = bloq, f"Não irrigar — bloqueado por segurança ({bloq}). {res.motivo}"
            else:
                bloqueio = bloq
                if bloq == "minutos_limitados":
                    motivo += f" Duração limitada a {minutos_final:.1f} min pela segurança."
                if self.s.modo != "virtual" and self.s.fator_vazao != 1.0:
                    motivo += f" (ajuste de vazão x{self.s.fator_vazao:.2f})"
                if est.modo == "manual":
                    minutos_final, bloqueio, motivo = 0.0, "modo_manual", f"Modo manual: decisão da IA registrada e não executada. {res.motivo}"
                elif not est.online:
                    minutos_final, bloqueio, motivo = 0.0, "dispositivo_offline", f"Dispositivo offline: comando não enviado. {res.motivo}"
                else:
                    self._enviar_comando(db, campo, ts, "ligar", minutos_final, res.origem)
                    executada = True
        d = Decisao(campo=campo, ts=ts, origem=res.origem, irrigar_modelo=res.irrigar, prob=res.prob,
                    minutos_modelo=res.minutos, minutos_final=minutos_final, executada=executada,
                    bloqueio=bloqueio, motivo=motivo, features=f)
        db.add(d)
        return {"decisao": motivo, "minutos": minutos_final}

    # ---------- entrada: status / ack ----------
    def on_status(self, p: dict, campo: str | None = None) -> None:
        with self.lock, self.Session() as db:
            campo = campo or p.get("campo") or self.s.campo
            ts = parse_ts(p.get("ts"))
            est = self._estado(db, campo)
            if "online" in p:
                if est.online and not p["online"]:
                    self._evento(db, campo, ts, "dispositivo_offline", "LWT/status offline")
                est.online = bool(p["online"])
            if p.get("modo_local"):
                est.modo_local = p["modo_local"]
            ack = p.get("ack")
            if ack:
                c = db.scalars(select(Comando).where(Comando.cmd_id == ack.get("cmd_id"))).first()
                if c:
                    c.estado = ack.get("resultado", "executado")
                    c.minutos_executados = ack.get("minutos_executados")
                    c.detalhe = ack.get("motivo")
                    if c.estado != "executado":
                        est.bomba_ligada_ate = None
                        self._evento(db, campo, ts, f"comando_{c.estado}", f"{c.cmd_id} {c.detalhe or ''}")
            db.commit()

    # ---------- watchdog (sem leituras) ----------
    def watchdog(self, campo: str | None = None) -> None:
        campo = campo or self.s.campo
        with self.lock, self.Session() as db:
            est = self._estado(db, campo)
            ult = db.scalars(select(Leitura).where(Leitura.campo == campo).order_by(Leitura.id.desc()).limit(1)).first()
            if ult and est.online and (agora_utc() - ult.recebido_em).total_seconds() > self.s.leitura_timeout_s:
                est.online = False
                self._evento(db, campo, ult.ts, "dispositivo_offline", "sem leituras: backend não envia comandos; vale a regra local do firmware")
            db.commit()

    # ---------- ações do painel ----------
    def set_modo(self, campo: str, modo: str) -> None:
        with self.lock, self.Session() as db:
            self._estado(db, campo).modo = modo
            self._evento(db, campo, datetime.now(TZ).replace(tzinfo=None), "modo", modo)
            db.commit()

    def set_emergencia(self, campo: str, ativa: bool) -> None:
        with self.lock, self.Session() as db:
            ts = self._ultimo_ts(db, campo)
            est = self._estado(db, campo)
            est.emergencia = ativa
            if ativa:
                est.bomba_ligada_ate = None
                self._enviar_comando(db, campo, ts, "parar", 0.0, "emergencia")
            self.publicar(self.s.topico(campo, "emergencia"), {"v": 1, "ativa": ativa, "ts": ts.isoformat()}, 1, True)
            self._evento(db, campo, ts, "emergencia", "ATIVADA" if ativa else "liberada")
            db.commit()

    def _ultimo_ts(self, db, campo: str) -> datetime:
        u = db.scalars(select(Leitura).where(Leitura.campo == campo).order_by(Leitura.id.desc()).limit(1)).first()
        return u.ts if u else datetime.now(TZ).replace(tzinfo=None)

    def irrigar_manual(self, campo: str, minutos: float) -> dict:
        with self.lock, self.Session() as db:
            ts = self._ultimo_ts(db, campo)
            u = db.scalars(select(Leitura).where(Leitura.campo == campo).order_by(Leitura.id.desc()).limit(1)).first()
            if not self._estado(db, campo).online:
                # mesma regra do automático: dispositivo offline não recebe comando (vale a regra local do firmware)
                self._evento(db, campo, ts, "manual_bloqueado", "dispositivo_offline")
                db.add(Decisao(campo=campo, ts=ts, origem="manual", irrigar_modelo=False, minutos_final=0, executada=False,
                               bloqueio="dispositivo_offline",
                               motivo=f"Irrigação manual de {minutos:.1f} min bloqueada: dispositivo offline."))
                db.commit()
                return {"enviado": False, "bloqueio": "dispositivo_offline"}
            ctx = self._ctx(db, campo, ts, u.solo_pct if u else None, u.sensor_ok if u else True, u.bomba if u else False)
            permitido, bloq = seguranca.aplicar(minutos, ctx, manual=True)
            if permitido <= 0:
                self._evento(db, campo, ts, "manual_bloqueado", str(bloq))
                db.add(Decisao(campo=campo, ts=ts, origem="manual", irrigar_modelo=False, minutos_final=0, executada=False,
                               bloqueio=bloq, motivo=f"Irrigação manual de {minutos:.1f} min bloqueada ({bloq})."))
                db.commit()
                return {"enviado": False, "bloqueio": bloq}
            self._enviar_comando(db, campo, ts, "ligar", permitido, "manual")
            db.add(Decisao(campo=campo, ts=ts, origem="manual", irrigar_modelo=True, minutos_modelo=minutos,
                           minutos_final=permitido, executada=True, bloqueio=bloq,
                           motivo=f"Irrigação manual solicitada pelo painel: {permitido:.1f} min."))
            db.commit()
            return {"enviado": True, "minutos": permitido, "bloqueio": bloq}
