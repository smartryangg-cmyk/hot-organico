"""Interface de linha de comando do instadl."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import List, Optional, Sequence

from . import __version__
from .config import Options, normalize_username, parse_date
from .errors import InstadlError, UsageError

EPILOG = """\
exemplos:
  instadl nome_do_perfil                       baixa publicações e foto de perfil
  instadl nome_do_perfil --tudo --login voce   baixa tudo que a sua conta enxerga
  instadl nome_do_perfil --stories --destaques --login voce
  instadl nome_do_perfil --desde 2024-01-01 --limite 50
  instadl nome_do_perfil --simular             mostra o que seria baixado

O download é retomável: rodar de novo no mesmo diretório pula o que já veio.

Use apenas em perfis públicos, no seu próprio perfil ou com autorização de quem
publicou. Baixar e redistribuir conteúdo de terceiros pode violar os Termos de
Uso do Instagram e a lei de direitos autorais.
"""

#: (flag positiva, flag negativa, campo em Options, ajuda)
SECTION_FLAGS = (
    ("--posts", "--sem-posts", "posts", "publicações do feed (padrão: ligado)"),
    ("--reels", "--sem-reels", "reels", "aba de reels"),
    ("--igtv", "--sem-igtv", "igtv", "vídeos do IGTV"),
    ("--stories", "--sem-stories", "stories", "stories das últimas 24h (precisa de --login)"),
    ("--destaques", "--sem-destaques", "highlights", "stories em destaque (precisa de --login)"),
    ("--marcados", "--sem-marcados", "tagged",
     "publicações em que o perfil foi marcado (precisa de --login)"),
    ("--foto-perfil", "--sem-foto-perfil", "profile_pic",
     "foto de perfil em alta resolução (padrão: ligado)"),
)

DEFAULT_SECTIONS = ("posts", "profile_pic")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="instadl",
        description="Baixa todo o conteúdo público de um perfil do Instagram.",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("perfil", help="nome de usuário, @usuario ou URL do perfil")
    parser.add_argument("-o", "--saida", "--output", dest="saida", default="downloads",
                        help="diretório de saída (padrão: downloads)")
    parser.add_argument("--versao", "--version", action="version",
                        version=f"instadl {__version__}")

    grupo = parser.add_argument_group("o que baixar")
    grupo.add_argument("--tudo", "--all", dest="tudo", action="store_true",
                       help="todas as seções que a conta usada conseguir ver")
    for positiva, negativa, campo, ajuda in SECTION_FLAGS:
        grupo.add_argument(positiva, dest=campo, action="store_true", default=None, help=ajuda)
        grupo.add_argument(negativa, dest=f"no_{campo}", action="store_true",
                           help=argparse.SUPPRESS)

    conteudo = parser.add_argument_group("o que salvar de cada item")
    conteudo.add_argument("--sem-videos", dest="no_videos", action="store_true",
                          help="baixa só imagens")
    conteudo.add_argument("--miniaturas", dest="thumbnails", action="store_true",
                          help="salva também a miniatura dos vídeos")
    conteudo.add_argument("--comentarios", dest="comments", action="store_true",
                          help="salva os comentários (bem mais lento)")
    conteudo.add_argument("--geotags", dest="geotags", action="store_true",
                          help="salva a localização quando existir")
    conteudo.add_argument("--sem-legendas", dest="no_captions", action="store_true",
                          help="não gera o .txt com a legenda")
    conteudo.add_argument("--sem-metadados", dest="no_metadata", action="store_true",
                          help="não gera o .json de metadados de cada item")

    filtros = parser.add_argument_group("filtros")
    filtros.add_argument("--desde", "--since", dest="desde",
                         help="só itens a partir desta data (AAAA-MM-DD)")
    filtros.add_argument("--ate", "--until", dest="ate",
                         help="só itens até esta data (AAAA-MM-DD)")
    filtros.add_argument("--limite", "--limit", dest="limite", type=int,
                         help="máximo de itens novos por seção")

    conta = parser.add_argument_group("conta")
    conta.add_argument("--login", dest="login",
                       help="usuário do Instagram para autenticar (necessário para stories, "
                            "destaques, marcados e perfis privados que você segue)")
    conta.add_argument("--sessao", "--session-file", dest="sessao",
                       help="arquivo de sessão (padrão: ~/.config/instadl/session-USUARIO)")
    conta.add_argument("--senha-env", dest="senha_env", default="INSTADL_PASSWORD",
                       help="variável de ambiente com a senha (padrão: INSTADL_PASSWORD)")

    execucao = parser.add_argument_group("execução")
    execucao.add_argument("--intervalo", "--delay", dest="intervalo", type=float, default=1.5,
                          help="segundos mínimos entre requisições (padrão: 1.5)")
    execucao.add_argument("--tentativas", dest="tentativas", type=int, default=3,
                          help="tentativas por requisição antes de desistir (padrão: 3)")
    execucao.add_argument("--timeout", dest="timeout", type=float, default=300.0,
                          help="timeout de cada requisição em segundos (padrão: 300)")
    execucao.add_argument("--refazer", dest="refazer", action="store_true",
                          help="ignora o índice e rebaixa tudo")
    execucao.add_argument("--simular", "--dry-run", dest="simular", action="store_true",
                          help="lista o que seria baixado sem baixar nada")
    execucao.add_argument("--silencioso", "-q", dest="silencioso", action="store_true",
                          help="não imprime o progresso")
    execucao.add_argument("--relatorio", dest="relatorio",
                          help="arquivo JSON com o resumo da execução")
    return parser


def _resolve_sections(args: argparse.Namespace) -> dict:
    campos = [campo for _, _, campo, _ in SECTION_FLAGS]
    if args.tudo:
        selecionadas = {campo: True for campo in campos}
    elif any(getattr(args, campo) for campo in campos):
        # Pediu seções explicitamente: só elas entram.
        selecionadas = {campo: bool(getattr(args, campo)) for campo in campos}
    else:
        selecionadas = {campo: campo in DEFAULT_SECTIONS for campo in campos}
    for campo in campos:
        if getattr(args, f"no_{campo}"):
            selecionadas[campo] = False
    return selecionadas


def options_from_args(args: argparse.Namespace) -> Options:
    options = Options(
        username=normalize_username(args.perfil),
        output_dir=Path(args.saida),
        videos=not args.no_videos,
        thumbnails=args.thumbnails,
        comments=args.comments,
        geotags=args.geotags,
        captions=not args.no_captions,
        metadata=not args.no_metadata,
        since=parse_date(args.desde) if args.desde else None,
        until=parse_date(args.ate) if args.ate else None,
        limit=args.limite,
        login_user=args.login,
        session_file=Path(args.sessao) if args.sessao else None,
        password_env=args.senha_env,
        delay=args.intervalo,
        max_retries=args.tentativas,
        timeout=args.timeout,
        resume=not args.refazer,
        dry_run=args.simular,
        quiet=args.silencioso,
        report=Path(args.relatorio) if args.relatorio else None,
    )
    for campo, ligado in _resolve_sections(args).items():
        setattr(options, campo, ligado)
    if args.sessao and not args.login:
        raise UsageError("--sessao só faz sentido junto com --login")
    options.validate()
    return options


def parse_args(argv: Optional[Sequence[str]] = None) -> Options:
    args = build_parser().parse_args(argv)
    return options_from_args(args)


def _print_summary(report, quiet: bool) -> None:
    if quiet:
        return
    linhas: List[str] = [f"\nResumo de @{report.username}:"]
    for section, stats in report.sections.items():
        linhas.append(
            f"  {section:<12} {stats['downloaded']:>5} baixados  "
            f"{stats['skipped']:>5} pulados  {stats['failed']:>5} com erro"
        )
    linhas.append(f"  total        {report.total_downloaded:>5} arquivos novos")
    linhas.append(f"  destino      {report.output_dir}")
    print("\n".join(linhas), file=sys.stderr)


def main(argv: Optional[Sequence[str]] = None) -> int:
    try:
        options = parse_args(argv)
    except InstadlError as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return exc.exit_code

    # Importado aqui para que `--help` e a validação não dependam da rede/instaloader.
    from .downloader import ProfileDownloader

    try:
        downloader = ProfileDownloader(options)
        report = downloader.run()
    except InstadlError as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return exc.exit_code
    except KeyboardInterrupt:
        print("\ninterrompido; o progresso foi salvo, rode de novo para continuar",
              file=sys.stderr)
        return 130

    _print_summary(report, options.quiet)
    return 1 if report.total_failed else 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
