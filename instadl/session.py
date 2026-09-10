"""Login e reaproveitamento de sessão."""

from __future__ import annotations

import getpass
import os
import stat
import sys
from pathlib import Path
from typing import Optional

import instaloader
from instaloader import exceptions as ig

from .errors import LoginFailed


def default_session_dir() -> Path:
    """`$XDG_CONFIG_HOME/instadl` (ou `~/.config/instadl`)."""
    base = os.environ.get("XDG_CONFIG_HOME")
    root = Path(base) if base else Path.home() / ".config"
    return root / "instadl"


def default_session_file(username: str) -> Path:
    return default_session_dir() / f"session-{username}"


def resolve_session_file(login_user: str, explicit: Optional[Path]) -> Path:
    return Path(explicit) if explicit else default_session_file(login_user)


def _secure(path: Path) -> None:
    """A sessão equivale a um cookie de login: só o dono pode ler."""
    try:
        os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
    except OSError:
        pass


def _read_password(login_user: str, password_env: str) -> str:
    password = os.environ.get(password_env)
    if password:
        return password
    if not sys.stdin.isatty():
        raise LoginFailed(
            f"senha necessária para {login_user}: defina a variável {password_env} "
            "ou rode a ferramenta em um terminal interativo"
        )
    return getpass.getpass(f"Senha do Instagram para {login_user}: ")


def login(loader: instaloader.Instaloader, login_user: str,
          session_file: Path, password_env: str = "INSTADL_PASSWORD",
          quiet: bool = False) -> None:
    """Carrega a sessão salva; se não existir ou estiver expirada, faz login e salva.

    A senha nunca é gravada em disco: só o cookie de sessão devolvido pelo
    Instagram é salvo, com permissão de leitura apenas para o usuário atual.
    """
    session_file = Path(session_file)
    if session_file.exists():
        try:
            loader.load_session_from_file(login_user, str(session_file))
            if loader.test_login() == login_user:
                if not quiet:
                    print(f"[login] sessão reaproveitada de {session_file}", file=sys.stderr)
                return
            if not quiet:
                print("[login] sessão salva expirou, refazendo login", file=sys.stderr)
        except (ig.ConnectionException, ig.LoginException, OSError, ValueError) as exc:
            if not quiet:
                print(f"[login] não deu para usar a sessão salva ({exc}), refazendo login",
                      file=sys.stderr)

    password = _read_password(login_user, password_env)
    try:
        loader.login(login_user, password)
    except ig.TwoFactorAuthRequiredException:
        if not sys.stdin.isatty():
            raise LoginFailed(
                "a conta usa verificação em duas etapas: rode em um terminal interativo "
                "para digitar o código"
            )
        code = input("Código de verificação em duas etapas: ").strip()
        try:
            loader.two_factor_login(code)
        except ig.LoginException as exc:
            raise LoginFailed(f"código de verificação recusado: {exc}") from exc
    except ig.BadCredentialsException as exc:
        raise LoginFailed(f"usuário ou senha incorretos para {login_user}") from exc
    except ig.LoginException as exc:
        raise LoginFailed(f"falha no login de {login_user}: {exc}") from exc
    except ig.ConnectionException as exc:
        raise LoginFailed(f"falha de conexão no login: {exc}") from exc

    session_file.parent.mkdir(parents=True, exist_ok=True)
    loader.save_session_to_file(str(session_file))
    _secure(session_file)
    if not quiet:
        print(f"[login] sessão salva em {session_file}", file=sys.stderr)
