from datetime import datetime, timezone

from instadl.config import Options, parse_date
from instadl.downloader import MEDIA_KEY, ProfileDownloader


class PostFalso:
    def __init__(self, shortcode, ano, mes=1, dia=1):
        self.shortcode = shortcode
        self.date_utc = datetime(ano, mes, dia, tzinfo=timezone.utc)


def _downloader(tmp_path, **kwargs):
    options = Options(username="perfil", output_dir=tmp_path, dry_run=True,
                      quiet=True, **kwargs)
    return ProfileDownloader(options, log=lambda _: None)


def test_conta_os_itens_em_modo_simulacao(tmp_path):
    downloader = _downloader(tmp_path)
    posts = [PostFalso("A", 2024), PostFalso("B", 2023)]
    stats = downloader._download_posts("posts", posts, "publicações")
    assert stats.downloaded == 2
    assert stats.failed == 0


def test_para_ao_passar_de_desde(tmp_path):
    downloader = _downloader(tmp_path, since=parse_date("2024-01-01"))
    posts = [PostFalso("A", 2024, 6), PostFalso("B", 2023, 12), PostFalso("C", 2023, 1)]
    stats = downloader._download_posts("posts", posts, "publicações")
    # Para no primeiro item anterior a --desde: o feed vem em ordem decrescente.
    assert stats.downloaded == 1
    assert stats.skipped == 0


def test_pula_itens_posteriores_a_ate(tmp_path):
    downloader = _downloader(tmp_path, until=parse_date("2024-01-01"))
    posts = [PostFalso("A", 2025), PostFalso("B", 2023)]
    stats = downloader._download_posts("posts", posts, "publicações")
    assert stats.downloaded == 1
    assert stats.skipped == 1


def test_respeita_o_limite(tmp_path):
    downloader = _downloader(tmp_path, limit=2)
    posts = [PostFalso(letra, 2024) for letra in "ABCDE"]
    stats = downloader._download_posts("posts", posts, "publicações")
    assert stats.downloaded == 2


def test_pula_o_que_o_indice_ja_registrou(tmp_path):
    downloader = _downloader(tmp_path)
    downloader.manifest.add("posts", "A")
    stats = downloader._download_posts("posts", [PostFalso("A", 2024), PostFalso("B", 2024)],
                                       "publicações")
    assert stats.downloaded == 1
    assert stats.skipped == 1


def test_nao_rebaixa_reel_ja_vindo_do_feed(tmp_path):
    downloader = _downloader(tmp_path)
    downloader.manifest.add(MEDIA_KEY, "A")
    stats = downloader._download_posts("reels", [PostFalso("A", 2024)], "reels")
    assert stats.skipped == 1
    assert stats.downloaded == 0


def test_marcados_nao_deduplicam_com_o_feed(tmp_path):
    downloader = _downloader(tmp_path)
    downloader.manifest.add(MEDIA_KEY, "A")
    stats = downloader._download_posts("marcados", [PostFalso("A", 2024)],
                                       "marcados", dedupe=False)
    assert stats.downloaded == 1


def test_refazer_ignora_o_indice(tmp_path):
    downloader = _downloader(tmp_path, resume=False)
    downloader.manifest.add("posts", "A")
    stats = downloader._download_posts("posts", [PostFalso("A", 2024)], "publicações")
    assert stats.downloaded == 1


class PerfilFalso:
    username = "perfil"
    userid = 42
    full_name = "Perfil de Teste"
    biography = "bio"
    external_url = None
    followers = 10
    followees = 5
    mediacount = 2
    is_private = False
    is_verified = False
    is_business_account = False
    followed_by_viewer = False
    own_profile = False
    profile_pic_url = "https://example.invalid/pic.jpg"

    def get_posts(self):
        return [PostFalso("A", 2024), PostFalso("B", 2024)]


def test_run_monta_o_relatorio_sem_rede(tmp_path, monkeypatch):
    import instaloader

    monkeypatch.setattr(instaloader.Profile, "from_username",
                        staticmethod(lambda context, username: PerfilFalso()))
    downloader = _downloader(tmp_path, stories=True)
    report = downloader.run()

    assert report.username == "perfil"
    assert report.profile["userid"] == 42
    assert report.sections["posts"]["downloaded"] == 2
    # stories foi pedido sem --login: some da execução e vira aviso.
    assert "stories" not in report.sections
    assert any("stories" in aviso for aviso in report.warnings)
    assert report.finished_at
