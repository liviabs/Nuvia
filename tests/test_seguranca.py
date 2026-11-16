from app import seguranca as sg


def ctx(**kw):
    base = dict(emergencia=False, sensor_ok=True, solo_pct=17.0, bomba_ligada=False, horas_desde_ultima_irrigacao=48,
                minutos_hoje=0, tempo_max_bomba_min=30, intervalo_min_h=6, max_min_dia=60, solo_min_valido=6, solo_max_valido=33)
    base.update(kw)
    return sg.ContextoSeguranca(**base)


def test_bomba_nunca_excede_tempo_maximo():
    for pedido in (5, 30, 31, 100, 1e6):
        m, _ = sg.aplicar(pedido, ctx())
        assert m <= 30


def test_manual_tambem_respeita_maximo():
    m, _ = sg.aplicar(500, ctx(), manual=True)
    assert m == 30


def test_intervalo_minimo():
    assert sg.aplicar(10, ctx(horas_desde_ultima_irrigacao=3)) == (0.0, "intervalo_minimo")
    assert sg.aplicar(10, ctx(horas_desde_ultima_irrigacao=3), manual=True)[0] == 10  # manual ignora intervalo


def test_emergencia_bloqueia_tudo():
    assert sg.aplicar(10, ctx(emergencia=True))[1] == "emergencia_ativa"
    assert sg.aplicar(10, ctx(emergencia=True), manual=True)[1] == "emergencia_ativa"


def test_sensor_invalido_bloqueia_automatico():
    assert sg.aplicar(10, ctx(sensor_ok=False))[1] == "sensor_invalido"
    assert sg.aplicar(10, ctx(solo_pct=None))[1] == "sensor_invalido"
    assert sg.aplicar(10, ctx(solo_pct=80.0))[1] == "sensor_invalido"


def test_limite_diario_reduz_e_bloqueia():
    assert sg.aplicar(30, ctx(minutos_hoje=45))[0] == 15
    assert sg.aplicar(30, ctx(minutos_hoje=60)) == (0.0, "limite_diario")


def test_bomba_ja_ligada():
    assert sg.aplicar(10, ctx(bomba_ligada=True))[1] == "bomba_ja_ligada"
