"""Opções de download e utilidades de validação."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from .errors import UsageError

#: Seções de conteúdo que a ferramenta sabe baixar, na ordem em que são executadas.
SECTIONS = (
    "profile_pic",
    "posts",
    "reels",
    "igtv",
    "stories",
    "highlights",
    "tagged",
)

#: Seções que exigem uma conta logada (o Instagram não as serve anonimamente).
LOGIN_ONLY_SECTIONS = ("stories", "highlights", "tagged")

_USERNAME_RE = re.compile(r"^[A-Za-z0-9._]{1,30}$")


def normalize_username(raw: str) -> str:
    """Aceita `perfil`, `@perfil` ou uma URL de perfil e devolve só o nome de usuário."""
    value = raw.strip()
    if not value:
        raise UsageError("informe o perfil do Instagram a ser baixado")
    if "instagram.com" in value:
        value = value.split("instagram.com", 1)[1]
        value = value.split("?", 1)[0].split("#", 1)[0]
    value = value.strip("/").lstrip("@")
    value = value.split("/", 1)[0]
    if not _USERNAME_RE.match(value):
        raise UsageError(f"nome de usuário inválido: {raw!r}")
    return value.lower()


def parse_date(raw: str) -> datetime:
    """Converte `AAAA-MM-DD` (ou `AAAA-MM-DDTHH:MM`) em datetime UTC."""
    for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(raw, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    raise UsageError(f"data inválida: {raw!r} (use o formato AAAA-MM-DD)")


@dataclass
class Options:
    """Tudo que define uma execução de download."""

    username: str
    output_dir: Path = Path("downloads")

    # seções
    posts: bool = True
    reels: bool = False
    igtv: bool = False
    stories: bool = False
    highlights: bool = False
    tagged: bool = False
    profile_pic: bool = True

    # o que salvar de cada item
    videos: bool = True
    thumbnails: bool = False
    comments: bool = False
    geotags: bool = False
    captions: bool = True
    metadata: bool = True

    # filtros
    since: Optional[datetime] = None
    until: Optional[datetime] = None
    limit: Optional[int] = None

    # sessão
    login_user: Optional[str] = None
    session_file: Optional[Path] = None
    password_env: str = "INSTADL_PASSWORD"

    # execução
    delay: float = 1.5
    max_retries: int = 3
    timeout: float = 300.0
    resume: bool = True
    dry_run: bool = False
    quiet: bool = False
    report: Optional[Path] = None

    def selected_sections(self) -> tuple[str, ...]:
        return tuple(name for name in SECTIONS if getattr(self, name))

    def missing_login_sections(self) -> tuple[str, ...]:
        """Seções pedidas que não funcionam sem `--login`."""
        if self.login_user:
            return ()
        return tuple(name for name in LOGIN_ONLY_SECTIONS if getattr(self, name))

    def validate(self) -> None:
        if not self.selected_sections():
            raise UsageError("nenhuma seção selecionada: nada a baixar")
        if self.since and self.until and self.since > self.until:
            raise UsageError("--desde não pode ser posterior a --ate")
        if self.limit is not None and self.limit <= 0:
            raise UsageError("--limite precisa ser maior que zero")
        if self.delay < 0:
            raise UsageError("--intervalo não pode ser negativo")

    @property
    def profile_dir(self) -> Path:
        return self.output_dir / self.username


def in_date_range(when: datetime, options: Options) -> bool:
    """Diz se um item publicado em `when` (UTC) entra nos filtros de data."""
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    if options.since and when < options.since:
        return False
    if options.until and when > options.until:
        return False
    return True


def older_than_range(when: datetime, options: Options) -> bool:
    """Item mais antigo que `--desde`: como o feed vem em ordem decrescente, pode parar aqui."""
    if options.since is None:
        return False
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return when < options.since
