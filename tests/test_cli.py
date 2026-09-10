import pytest

from pathlib import Path

from instadl.cli import build_parser, parse_args
from instadl.errors import UsageError


def test_padrao_baixa_posts_e_foto():
    options = parse_args(["perfil"])
    assert options.username == "perfil"
    assert options.selected_sections() == ("profile_pic", "posts")
    assert options.output_dir == Path("downloads")
    assert options.profile_dir == Path("downloads/perfil")


def test_tudo_liga_todas_as_secoes():
    options = parse_args(["perfil", "--tudo"])
    assert set(options.selected_sections()) == {
        "profile_pic", "posts", "reels", "igtv", "stories", "highlights", "tagged"
    }


def test_secao_explicita_desliga_o_resto():
    options = parse_args(["perfil", "--stories", "--login", "eu"])
    assert options.selected_sections() == ("stories",)


def test_flag_negativa_vence_o_tudo():
    options = parse_args(["perfil", "--tudo", "--sem-reels", "--sem-marcados"])
    assert not options.reels
    assert not options.tagged
    assert options.posts


def test_opcoes_de_conteudo_e_filtros():
    options = parse_args([
        "@perfil", "-o", "/tmp/saida", "--sem-videos", "--comentarios",
        "--desde", "2024-01-01", "--limite", "10", "--intervalo", "3",
    ])
    assert options.videos is False
    assert options.comments is True
    assert options.since.year == 2024
    assert options.limit == 10
    assert options.delay == 3
    assert options.output_dir == Path("/tmp/saida")


def test_sessao_sem_login_e_erro():
    with pytest.raises(UsageError):
        parse_args(["perfil", "--sessao", "/tmp/s"])


def test_limite_zero_e_erro():
    with pytest.raises(UsageError):
        parse_args(["perfil", "--limite", "0"])


def test_desligar_tudo_e_erro():
    with pytest.raises(UsageError):
        parse_args(["perfil", "--sem-posts", "--sem-foto-perfil"])


def test_help_nao_quebra():
    with pytest.raises(SystemExit) as exc:
        build_parser().parse_args(["--help"])
    assert exc.value.code == 0
