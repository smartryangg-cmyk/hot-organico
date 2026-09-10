import json

from instadl.manifest import MANIFEST_NAME, Manifest


def test_grava_e_recarrega(tmp_path):
    manifest = Manifest.load(tmp_path)
    assert not manifest.has("posts", "ABC")

    manifest.add("posts", "ABC")
    manifest.extend("posts", ["DEF", "GHI"])
    manifest.save()

    recarregado = Manifest.load(tmp_path)
    assert recarregado.has("posts", "ABC")
    assert recarregado.count("posts") == 3
    assert not recarregado.has("stories", "ABC")


def test_save_sem_alteracao_nao_cria_arquivo(tmp_path):
    Manifest.load(tmp_path).save()
    assert not (tmp_path / MANIFEST_NAME).exists()


def test_arquivo_corrompido_nao_quebra(tmp_path):
    (tmp_path / MANIFEST_NAME).write_text("{isso não é json", encoding="utf-8")
    manifest = Manifest.load(tmp_path)
    assert manifest.count("posts") == 0

    manifest.add("posts", "ABC")
    manifest.save()
    dados = json.loads((tmp_path / MANIFEST_NAME).read_text(encoding="utf-8"))
    assert dados["sections"]["posts"] == ["ABC"]
