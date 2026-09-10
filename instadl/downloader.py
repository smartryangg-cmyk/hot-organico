"""Orquestração do download de um perfil inteiro."""

from __future__ import annotations

import json
import re
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, Iterator, List, Optional

import instaloader
from instaloader import exceptions as ig

from .config import Options, in_date_range, older_than_range
from .errors import AccessDenied, InstadlError, ProfileNotFound, RateLimited
from .manifest import Manifest
from .ratelimit import make_rate_controller
from .session import login as do_login, resolve_session_file

#: Chave usada para deduplicar mídia entre seções (um reel aparece no feed e na aba de reels).
MEDIA_KEY = "media"


@dataclass
class SectionStats:
    downloaded: int = 0
    skipped: int = 0
    failed: int = 0

    def as_dict(self) -> Dict[str, int]:
        return asdict(self)


@dataclass
class Report:
    username: str
    started_at: str
    finished_at: str = ""
    output_dir: str = ""
    logged_in_as: Optional[str] = None
    dry_run: bool = False
    profile: Dict[str, Any] = field(default_factory=dict)
    sections: Dict[str, Dict[str, int]] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @property
    def total_downloaded(self) -> int:
        return sum(s.get("downloaded", 0) for s in self.sections.values())

    @property
    def total_failed(self) -> int:
        return sum(s.get("failed", 0) for s in self.sections.values())


def _slug(value: str, fallback: str = "sem-titulo") -> str:
    cleaned = re.sub(r"[^\w\- ]+", "", value, flags=re.UNICODE).strip().replace(" ", "_")
    return cleaned[:60] or fallback


def _escape_braces(path: Path) -> str:
    """`dirname_pattern` passa por `str.format`; chaves literais precisam ser dobradas."""
    return str(path).replace("{", "{{").replace("}", "}}")


class ProfileDownloader:
    """Baixa as seções escolhidas de um perfil, com retomada e limite de ritmo."""

    def __init__(self, options: Options,
                 log: Optional[Callable[[str], None]] = None) -> None:
        options.validate()
        self.options = options
        self._log = log if log is not None else self._default_log
        self.manifest = Manifest.load(options.profile_dir)
        self.report = Report(
            username=options.username,
            started_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            output_dir=str(options.profile_dir),
            dry_run=options.dry_run,
        )
        self.loader = self._build_loader()

    # ------------------------------------------------------------------ infra

    def _default_log(self, message: str) -> None:
        if not self.options.quiet:
            print(message, file=sys.stderr, flush=True)

    def _build_loader(self) -> instaloader.Instaloader:
        opts = self.options
        return instaloader.Instaloader(
            quiet=True,
            dirname_pattern=_escape_braces(opts.profile_dir),
            download_pictures=True,
            download_videos=opts.videos,
            download_video_thumbnails=opts.thumbnails,
            download_geotags=opts.geotags,
            download_comments=opts.comments,
            save_metadata=opts.metadata,
            compress_json=False,
            post_metadata_txt_pattern="{caption}" if opts.captions else "",
            storyitem_metadata_txt_pattern="" if not opts.captions else None,
            max_connection_attempts=opts.max_retries,
            request_timeout=opts.timeout,
            rate_controller=make_rate_controller(opts.delay),
            sanitize_paths=True,
        )

    def _target_dir(self, *parts: str) -> Path:
        directory = self.options.profile_dir.joinpath(*parts)
        self.loader.dirname_pattern = _escape_braces(directory)
        if not self.options.dry_run:
            directory.mkdir(parents=True, exist_ok=True)
        return directory

    def _warn(self, message: str) -> None:
        self.report.warnings.append(message)
        self._log(f"[aviso] {message}")

    # ------------------------------------------------------------------ perfil

    def _fetch_profile(self) -> instaloader.Profile:
        username = self.options.username
        try:
            return instaloader.Profile.from_username(self.loader.context, username)
        except ig.ProfileNotExistsException as exc:
            raise ProfileNotFound(f"perfil @{username} não existe ou foi removido") from exc
        except ig.LoginRequiredException as exc:
            raise AccessDenied(
                f"o Instagram exigiu login para ver @{username}: use --login SEU_USUARIO"
            ) from exc
        except ig.TooManyRequestsException as exc:
            raise RateLimited(
                "o Instagram limitou as requisições; espere alguns minutos e aumente --intervalo"
            ) from exc
        except ig.ConnectionException as exc:
            raise InstadlError(f"falha de conexão ao buscar @{username}: {exc}") from exc

    def _save_profile_metadata(self, profile: instaloader.Profile) -> None:
        data = {
            "username": profile.username,
            "userid": profile.userid,
            "full_name": profile.full_name,
            "biography": profile.biography,
            "external_url": profile.external_url,
            "followers": profile.followers,
            "followees": profile.followees,
            "mediacount": profile.mediacount,
            "is_private": profile.is_private,
            "is_verified": profile.is_verified,
            "is_business_account": profile.is_business_account,
            "profile_pic_url": profile.profile_pic_url,
            "captured_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        self.report.profile = {
            k: data[k] for k in ("username", "userid", "full_name", "followers",
                                 "mediacount", "is_private")
        }
        if self.options.dry_run:
            return
        self.options.profile_dir.mkdir(parents=True, exist_ok=True)
        path = self.options.profile_dir / "perfil.json"
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    # ------------------------------------------------------------------ execução

    def run(self) -> Report:
        opts = self.options
        if opts.login_user:
            session_file = resolve_session_file(opts.login_user, opts.session_file)
            do_login(self.loader, opts.login_user, session_file,
                     password_env=opts.password_env, quiet=opts.quiet)
            self.report.logged_in_as = opts.login_user
        else:
            for section in opts.missing_login_sections():
                self._warn(f"seção '{section}' precisa de --login e será ignorada")

        profile = self._fetch_profile()
        if profile.is_private and not profile.followed_by_viewer and not profile.own_profile:
            raise AccessDenied(
                f"@{profile.username} é privado e a conta usada não segue esse perfil"
            )
        self._log(f"[perfil] @{profile.username} — {profile.mediacount} publicações")
        self._save_profile_metadata(profile)

        try:
            for section in opts.selected_sections():
                if not opts.login_user and section in opts.missing_login_sections():
                    continue
                handler = getattr(self, f"_section_{section}")
                self.report.sections[section] = handler(profile).as_dict()
        finally:
            self.manifest.save()
            self.report.finished_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
            self._write_report()
        return self.report

    def _write_report(self) -> None:
        if not self.options.report or self.options.dry_run:
            return
        path = Path(self.options.report)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.report.as_dict(), ensure_ascii=False, indent=2),
                        encoding="utf-8")

    # ------------------------------------------------------------------ seções

    def _section_profile_pic(self, profile: instaloader.Profile) -> SectionStats:
        stats = SectionStats()
        self._target_dir("perfil")
        if self.options.dry_run:
            self._log("[foto] baixaria a foto de perfil")
            stats.skipped += 1
            return stats
        try:
            self.loader.download_profilepic(profile)
            stats.downloaded += 1
            self._log("[foto] foto de perfil salva")
        except (ig.InstaloaderException, OSError) as exc:
            stats.failed += 1
            self._warn(f"não deu para baixar a foto de perfil: {exc}")
        return stats

    def _section_posts(self, profile: instaloader.Profile) -> SectionStats:
        return self._download_posts("posts", profile.get_posts(), "publicações")

    def _section_reels(self, profile: instaloader.Profile) -> SectionStats:
        return self._download_posts("reels", profile.get_reels(), "reels")

    def _section_igtv(self, profile: instaloader.Profile) -> SectionStats:
        return self._download_posts("igtv", profile.get_igtv_posts(), "vídeos do IGTV")

    def _section_tagged(self, profile: instaloader.Profile) -> SectionStats:
        return self._download_posts("marcados", profile.get_tagged_posts(),
                                    "publicações em que foi marcado", dedupe=False)

    def _section_stories(self, profile: instaloader.Profile) -> SectionStats:
        stats = SectionStats()
        directory = self._target_dir("stories")
        self._log("[stories] procurando stories das últimas 24h")
        try:
            stories = self.loader.get_stories(userids=[profile.userid])
            for story in stories:
                for item in story.get_items():
                    self._download_story_item(item, "stories", directory, stats)
        except ig.LoginRequiredException:
            self._warn("stories exigem login válido; seção ignorada")
        except ig.InstaloaderException as exc:
            self._warn(f"falha ao listar stories: {exc}")
        self._log(f"[stories] {stats.downloaded} baixados, {stats.skipped} pulados")
        return stats

    def _section_highlights(self, profile: instaloader.Profile) -> SectionStats:
        stats = SectionStats()
        self._log("[destaques] listando destaques")
        try:
            highlights = list(self.loader.get_highlights(profile))
        except ig.LoginRequiredException:
            self._warn("destaques exigem login válido; seção ignorada")
            return stats
        except ig.InstaloaderException as exc:
            self._warn(f"falha ao listar destaques: {exc}")
            return stats

        for highlight in highlights:
            name = _slug(highlight.title or str(highlight.unique_id))
            directory = self._target_dir("destaques", name)
            try:
                items = list(highlight.get_items())
            except ig.InstaloaderException as exc:
                self._warn(f"falha ao ler o destaque '{highlight.title}': {exc}")
                continue
            for item in items:
                self._download_story_item(item, f"destaques/{name}", directory, stats)
        self._log(f"[destaques] {stats.downloaded} baixados, {stats.skipped} pulados")
        return stats

    # ------------------------------------------------------------------ itens

    def _download_posts(self, section: str, posts: Iterable[instaloader.Post],
                        label: str, dedupe: bool = True) -> SectionStats:
        opts = self.options
        stats = SectionStats()
        directory = self._target_dir(section)
        self._log(f"[{section}] baixando {label} em {directory}")

        for post in self._iter_with_errors(posts, section):
            when = post.date_utc
            if older_than_range(when, opts):
                self._log(f"[{section}] item de {when:%Y-%m-%d} é anterior a --desde; parando")
                break
            if not in_date_range(when, opts):
                stats.skipped += 1
                continue
            key = post.shortcode
            if opts.resume and (self.manifest.has(section, key)
                                or (dedupe and self.manifest.has(MEDIA_KEY, key))):
                stats.skipped += 1
                continue
            if opts.dry_run:
                self._log(f"[{section}] baixaria {key} ({when:%Y-%m-%d})")
                stats.downloaded += 1
            else:
                try:
                    self.loader.download_post(post, target=Path(directory).name)
                except ig.TooManyRequestsException as exc:
                    raise RateLimited(
                        "o Instagram limitou as requisições no meio do download; "
                        "rode de novo mais tarde (o progresso foi salvo) e aumente --intervalo"
                    ) from exc
                except (ig.InstaloaderException, OSError) as exc:
                    stats.failed += 1
                    self._warn(f"[{section}] falhou em {key}: {exc}")
                    continue
                stats.downloaded += 1
                self.manifest.add(section, key)
                if dedupe:
                    self.manifest.add(MEDIA_KEY, key)
                if stats.downloaded % 10 == 0:
                    self.manifest.save()
                self._log(f"[{section}] {stats.downloaded} ok — {key} ({when:%Y-%m-%d})")
            if opts.limit is not None and stats.downloaded >= opts.limit:
                self._log(f"[{section}] limite de {opts.limit} atingido")
                break

        self.manifest.save()
        self._log(f"[{section}] {stats.downloaded} baixados, {stats.skipped} pulados, "
                  f"{stats.failed} com erro")
        return stats

    def _download_story_item(self, item, section: str, directory: Path,
                             stats: SectionStats) -> None:
        opts = self.options
        when = item.date_utc
        if not in_date_range(when, opts):
            stats.skipped += 1
            return
        key = str(item.mediaid)
        if opts.resume and self.manifest.has(section, key):
            stats.skipped += 1
            return
        if opts.limit is not None and stats.downloaded >= opts.limit:
            stats.skipped += 1
            return
        if opts.dry_run:
            self._log(f"[{section}] baixaria {key} ({when:%Y-%m-%d})")
            stats.downloaded += 1
            return
        try:
            self.loader.download_storyitem(item, target=Path(directory).name)
        except ig.TooManyRequestsException as exc:
            raise RateLimited(
                "o Instagram limitou as requisições; rode de novo mais tarde "
                "(o progresso foi salvo) e aumente --intervalo"
            ) from exc
        except (ig.InstaloaderException, OSError) as exc:
            stats.failed += 1
            self._warn(f"[{section}] falhou em {key}: {exc}")
            return
        stats.downloaded += 1
        self.manifest.add(section, key)
        self.manifest.save()

    def _iter_with_errors(self, iterable: Iterable, section: str) -> Iterator:
        """Percorre um iterador do instaloader traduzindo os erros de paginação."""
        iterator = iter(iterable)
        while True:
            try:
                yield next(iterator)
            except StopIteration:
                return
            except ig.TooManyRequestsException as exc:
                raise RateLimited(
                    "o Instagram limitou as requisições ao paginar; rode de novo mais tarde "
                    "(o progresso foi salvo) e aumente --intervalo"
                ) from exc
            except ig.PrivateProfileNotFollowedException as exc:
                raise AccessDenied(str(exc)) from exc
            except ig.LoginRequiredException as exc:
                raise AccessDenied(
                    f"o Instagram exigiu login para listar '{section}': use --login"
                ) from exc
            except ig.InstaloaderException as exc:
                self._warn(f"[{section}] paginação interrompida: {exc}")
                return
