import pytest

from datetime import datetime, timezone

from instadl.config import (Options, in_date_range, normalize_username,
                            older_than_range, parse_date)
from instadl.errors import UsageError


@pytest.mark.parametrize("entrada,esperado", [
    ("perfil", "perfil"),
    ("@perfil", "perfil"),
    ("  Perfil  ", "perfil"),
    ("https://www.instagram.com/perfil/", "perfil"),
    ("instagram.com/perfil/reels/?hl=pt", "perfil"),
])
def test_normalize_username(entrada, esperado):
    assert normalize_username(entrada) == esperado


@pytest.mark.parametrize("entrada", ["", "  ", "perfil com espaço", "a" * 31, "@@"])
def test_normalize_username_invalido(entrada):
    with pytest.raises(UsageError):
        normalize_username(entrada)


def test_parse_date():
    assert parse_date("2024-05-03") == datetime(2024, 5, 3, tzinfo=timezone.utc)
    assert parse_date("2024-05-03T10:30") == datetime(2024, 5, 3, 10, 30, tzinfo=timezone.utc)


def test_parse_date_invalida():
    with pytest.raises(UsageError):
        parse_date("03/05/2024")


def test_filtro_de_data():
    options = Options(username="perfil", since=parse_date("2024-01-01"),
                      until=parse_date("2024-12-31"))
    dentro = datetime(2024, 6, 1, tzinfo=timezone.utc)
    antes = datetime(2023, 6, 1, tzinfo=timezone.utc)
    depois = datetime(2025, 1, 2, tzinfo=timezone.utc)

    assert in_date_range(dentro, options)
    assert not in_date_range(antes, options)
    assert not in_date_range(depois, options)
    assert older_than_range(antes, options)
    assert not older_than_range(depois, options)


def test_datas_ingenuas_sao_tratadas_como_utc():
    options = Options(username="perfil", since=parse_date("2024-01-01"))
    assert in_date_range(datetime(2024, 6, 1), options)


def test_validate_exige_alguma_secao():
    options = Options(username="perfil", posts=False, profile_pic=False)
    with pytest.raises(UsageError):
        options.validate()


def test_validate_rejeita_intervalo_invertido():
    options = Options(username="perfil", since=parse_date("2024-12-31"),
                      until=parse_date("2024-01-01"))
    with pytest.raises(UsageError):
        options.validate()


def test_secoes_que_exigem_login():
    options = Options(username="perfil", stories=True, highlights=True, tagged=True)
    assert options.missing_login_sections() == ("stories", "highlights", "tagged")
    options.login_user = "eu"
    assert options.missing_login_sections() == ()
