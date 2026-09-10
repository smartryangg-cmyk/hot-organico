"""Erros da ferramenta e códigos de saída usados pela CLI."""

from __future__ import annotations


class InstadlError(Exception):
    """Erro tratado da ferramenta: a CLI imprime a mensagem e sai com `exit_code`."""

    exit_code = 1


class UsageError(InstadlError):
    """Combinação de argumentos inválida."""

    exit_code = 2


class ProfileNotFound(InstadlError):
    exit_code = 3


class AccessDenied(InstadlError):
    """Perfil privado que a conta usada não segue, ou conteúdo bloqueado."""

    exit_code = 4


class LoginFailed(InstadlError):
    exit_code = 5


class RateLimited(InstadlError):
    exit_code = 6
