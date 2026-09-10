import pytest

from instadl.ratelimit import PoliteRateController, make_rate_controller


class ContextoFalso:
    """O RateController do instaloader só usa o contexto para logar erros."""

    is_logged_in = False

    def error(self, *args, **kwargs):
        pass

    def log(self, *args, **kwargs):
        pass


def _controller(min_interval):
    return PoliteRateController(ContextoFalso(), min_interval=min_interval, jitter=0.0)


def test_sem_intervalo_minimo_usa_o_comportamento_padrao():
    controller = _controller(0)
    assert controller.query_waittime("query", current_time=100.0) == 0.0


def test_espera_o_intervalo_minimo_entre_requisicoes():
    controller = _controller(5.0)
    controller._last_query_at = 100.0
    assert controller.query_waittime("query", current_time=101.0) == pytest.approx(4.0)
    assert controller.query_waittime("query", current_time=110.0) == 0.0


def test_fabrica_devolve_controller_configurado():
    controller = make_rate_controller(2.5)(ContextoFalso())
    assert isinstance(controller, PoliteRateController)
    assert controller.min_interval == 2.5
