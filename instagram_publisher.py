"""Publish human-approved Reels through the official Instagram API.

This module intentionally uses only the Python standard library.  New Meta
apps use Unified Login (``graph.facebook.com``) by default; existing apps can
select the legacy Instagram Login host (``graph.instagram.com``) with
``INSTAGRAM_LOGIN_MODE=instagram``.  Publishing either uploads a local
MP4/MOV file directly with Meta's resumable-upload protocol (primary path)
or asks Meta to download a publicly reachable HTTPS ``video_url``.

The module never prints the access token.  Callers are responsible for the
project's human-review gate: importing or constructing a client does not imply
that a video has been approved for publication.
"""

from __future__ import annotations

import argparse
import ipaddress
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping, Optional, Sequence


DEFAULT_API_VERSION = "v25.0"
LOGIN_MODE_UNIFIED = "unified"
LOGIN_MODE_INSTAGRAM = "instagram"
DEFAULT_LOGIN_MODE = LOGIN_MODE_UNIFIED
API_HOSTS_BY_LOGIN_MODE = {
    LOGIN_MODE_UNIFIED: "graph.facebook.com",
    LOGIN_MODE_INSTAGRAM: "graph.instagram.com",
}
ALLOWED_API_HOSTS = frozenset(API_HOSTS_BY_LOGIN_MODE.values())
DEFAULT_BASE_URL = f"https://{API_HOSTS_BY_LOGIN_MODE[DEFAULT_LOGIN_MODE]}"
MAX_CAPTION_LENGTH = 2200
MAX_VIDEO_FILE_BYTES = 1024 * 1024 * 1024  # Meta Reels limit: 1 GB
ALLOWED_VIDEO_EXTENSIONS = frozenset({".mp4", ".mov"})
UPLOAD_HOST = "rupload.facebook.com"
_API_VERSION_RE = re.compile(r"^v\d+\.\d+$")


class InstagramError(Exception):
    """Base class for errors raised by this module."""


class InstagramConfigError(InstagramError):
    """Raised when required configuration is missing or invalid."""


class InstagramValidationError(InstagramError, ValueError):
    """Raised when caller-supplied publishing data is invalid."""


class InstagramAPIError(InstagramError):
    """A sanitized error returned by, or while calling, the Instagram API."""

    def __init__(
        self,
        message: str,
        *,
        status_code: Optional[int] = None,
        error_code: Optional[Any] = None,
        error_subcode: Optional[Any] = None,
        error_type: Optional[str] = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code
        self.error_subcode = error_subcode
        self.error_type = error_type


class InstagramContainerError(InstagramError):
    """Raised when Instagram reports that a media container cannot publish."""


class InstagramContainerTimeout(InstagramContainerError):
    """Raised when a media container does not finish processing in time."""


@dataclass(frozen=True)
class TransportResponse:
    status_code: int
    data: Optional[Mapping[str, Any]] = None
    text: str = ""


# A transport receives (method, url, headers, form_data, timeout_seconds)
# and, for resumable file upload only, a ``body`` keyword with raw bytes.
# Tests can inject a fake transport; production uses urllib below.
Transport = Callable[..., TransportResponse]


def _normalize_login_mode(value: Optional[str]) -> str:
    mode = (value or DEFAULT_LOGIN_MODE).strip().lower()
    if mode not in API_HOSTS_BY_LOGIN_MODE:
        raise InstagramConfigError(
            "INSTAGRAM_LOGIN_MODE 必須是 unified 或 instagram"
        )
    return mode


def _normalize_api_host(value: str) -> str:
    """Return an allowed Meta Graph API host or raise a config error."""

    raw = value.strip()
    parsed = urllib.parse.urlsplit(raw if "://" in raw else f"https://{raw}")
    try:
        port = parsed.port
    except ValueError:
        port = -1
    host = (parsed.hostname or "").rstrip(".").lower()
    if (
        parsed.scheme.lower() != "https"
        or parsed.username
        or parsed.password
        or port is not None
        or parsed.path not in ("", "/")
        or parsed.query
        or parsed.fragment
        or host not in ALLOWED_API_HOSTS
    ):
        raise InstagramConfigError(
            "INSTAGRAM_API_HOST 只能是 graph.facebook.com 或 "
            "graph.instagram.com"
        )
    return host


@dataclass(frozen=True)
class InstagramConfig:
    access_token: str
    user_id: str = ""
    api_version: str = DEFAULT_API_VERSION
    login_mode: str = DEFAULT_LOGIN_MODE
    base_url: Optional[str] = None
    timeout_seconds: float = 30.0

    def __post_init__(self) -> None:
        mode = _normalize_login_mode(self.login_mode)
        object.__setattr__(self, "login_mode", mode)
        if self.base_url:
            host = _normalize_api_host(self.base_url)
        else:
            host = API_HOSTS_BY_LOGIN_MODE[mode]
        object.__setattr__(self, "base_url", f"https://{host}")

    @property
    def api_host(self) -> str:
        return urllib.parse.urlsplit(self.base_url or "").hostname or ""

    @classmethod
    def from_env(
        cls,
        environ: Optional[Mapping[str, str]] = None,
        *,
        require_user_id: bool = True,
    ) -> "InstagramConfig":
        env = os.environ if environ is None else environ
        access_token = (env.get("INSTAGRAM_ACCESS_TOKEN") or "").strip()
        user_id = (env.get("INSTAGRAM_USER_ID") or "").strip()
        api_version = (env.get("INSTAGRAM_API_VERSION") or DEFAULT_API_VERSION).strip()
        login_mode = _normalize_login_mode(env.get("INSTAGRAM_LOGIN_MODE"))
        api_host = (env.get("INSTAGRAM_API_HOST") or "").strip()
        base_url = (
            f"https://{_normalize_api_host(api_host)}" if api_host else None
        )

        missing = []
        if not access_token:
            missing.append("INSTAGRAM_ACCESS_TOKEN")
        if require_user_id and not user_id:
            missing.append("INSTAGRAM_USER_ID")
        if missing:
            raise InstagramConfigError(
                "缺少必要的 Instagram 環境變數：" + ", ".join(missing)
            )
        if not _API_VERSION_RE.fullmatch(api_version):
            raise InstagramConfigError(
                "INSTAGRAM_API_VERSION 格式應類似 v25.0"
            )
        return cls(
            access_token=access_token,
            user_id=user_id,
            api_version=api_version,
            login_mode=login_mode,
            base_url=base_url,
        )


def _redact_secret(text: str, secret: str) -> str:
    """Remove a token and token-like query values from an error message."""

    redacted = text
    if secret:
        redacted = redacted.replace(secret, "[REDACTED]")
        quoted = urllib.parse.quote(secret, safe="")
        if quoted != secret:
            redacted = redacted.replace(quoted, "[REDACTED]")
    redacted = re.sub(
        r"(?i)(access_token\s*[=:]\s*)[^\s&'\"]+",
        r"\1[REDACTED]",
        redacted,
    )
    redacted = re.sub(
        r"(?i)(authorization\s*[=:]\s*(?:oauth|bearer)\s+)[^\s&'\"]+",
        r"\1[REDACTED]",
        redacted,
    )
    return redacted


def validate_public_https_url(url: str, *, field_name: str = "URL") -> str:
    """Validate that a media URL is a public-looking HTTPS URL.

    This is a client-side sanity check, not a DNS lookup.  It rejects URL
    credentials, localhost names, and non-public IP literals.  Meta must still
    be able to download the URL without a login.
    """

    value = (url or "").strip()
    if not value:
        raise InstagramValidationError(f"{field_name} 不可為空")

    parsed = urllib.parse.urlsplit(value)
    if parsed.scheme.lower() != "https":
        raise InstagramValidationError(f"{field_name} 必須使用 https://")
    if parsed.username or parsed.password:
        raise InstagramValidationError(f"{field_name} 不可包含帳號或密碼")
    if not parsed.hostname:
        raise InstagramValidationError(f"{field_name} 缺少主機名稱")
    try:
        # Accessing .port validates an explicitly supplied port.
        _ = parsed.port
    except ValueError as exc:
        raise InstagramValidationError(f"{field_name} 的連接埠無效") from exc

    hostname = parsed.hostname.rstrip(".").lower()
    if hostname == "localhost" or hostname.endswith(".localhost"):
        raise InstagramValidationError(f"{field_name} 不可指向 localhost")
    if hostname.endswith(".local") or hostname.endswith(".internal"):
        raise InstagramValidationError(f"{field_name} 不可指向內部主機名稱")

    try:
        ip = ipaddress.ip_address(hostname)
    except ValueError:
        ip = None

    if ip is not None:
        if not ip.is_global:
            raise InstagramValidationError(
                f"{field_name} 不可指向私人或非公開 IP 位址"
            )
    elif "." not in hostname:
        raise InstagramValidationError(
            f"{field_name} 必須使用公開網域名稱或公開 IP 位址"
        )

    return value


def validate_caption(caption: str) -> str:
    value = caption or ""
    if len(value) > MAX_CAPTION_LENGTH:
        raise InstagramValidationError(
            f"caption 不可超過 {MAX_CAPTION_LENGTH} 個字元"
        )
    return value


def build_reel_container_payload(
    *,
    video_url: str,
    caption: str = "",
    cover_url: Optional[str] = None,
    share_to_feed: bool = True,
    ai_generated: bool = False,
) -> dict[str, str]:
    """Build and validate the form payload for a Reels media container."""

    payload: dict[str, str] = {
        "media_type": "REELS",
        "video_url": validate_public_https_url(video_url, field_name="video_url"),
        "share_to_feed": "true" if share_to_feed else "false",
    }
    caption = validate_caption(caption)
    if caption:
        payload["caption"] = caption
    if cover_url:
        payload["cover_url"] = validate_public_https_url(
            cover_url, field_name="cover_url"
        )
    # Only send the disclosure flag when the caller explicitly enables it.
    # ``is_ai_generated`` is the container parameter used for Instagram's
    # AI-generated content label; omitting it sends no self-disclosure.
    if ai_generated:
        payload["is_ai_generated"] = "true"
    return payload


def validate_video_file(path: "str | Path") -> Path:
    """Validate a local MP4/MOV file for direct resumable upload."""

    video_path = Path(path)
    if video_path.suffix.lower() not in ALLOWED_VIDEO_EXTENSIONS:
        raise InstagramValidationError("影片檔案必須是 .mp4 或 .mov")
    if not video_path.is_file():
        raise InstagramValidationError(f"找不到影片檔案：{video_path}")
    size = video_path.stat().st_size
    if size <= 0:
        raise InstagramValidationError("影片檔案不可為空")
    if size > MAX_VIDEO_FILE_BYTES:
        raise InstagramValidationError("影片檔案不可超過 1 GB")
    return video_path


def build_resumable_container_payload(
    *,
    caption: str = "",
    cover_url: Optional[str] = None,
    ai_generated: bool = False,
) -> dict[str, str]:
    """Build the container payload for Meta's resumable-upload protocol.

    ``share_to_feed`` is intentionally omitted: Meta does not list it among
    the parameters supported on resumable-upload Reel containers.
    """

    payload: dict[str, str] = {
        "media_type": "REELS",
        "upload_type": "resumable",
    }
    caption = validate_caption(caption)
    if caption:
        payload["caption"] = caption
    if cover_url:
        payload["cover_url"] = validate_public_https_url(
            cover_url, field_name="cover_url"
        )
    if ai_generated:
        payload["is_ai_generated"] = "true"
    return payload


def validate_upload_uri(uri: str) -> str:
    """Validate the rupload URI returned when opening an upload session."""

    value = (uri or "").strip()
    parsed = urllib.parse.urlsplit(value)
    try:
        port = parsed.port
    except ValueError:
        port = -1
    if (
        parsed.scheme.lower() != "https"
        or (parsed.hostname or "").rstrip(".").lower() != UPLOAD_HOST
        or parsed.username
        or parsed.password
        or port is not None
    ):
        raise InstagramAPIError(
            "Instagram API 回傳了非預期的上傳位址，已停止上傳"
        )
    return value


def _urllib_transport(
    method: str,
    url: str,
    headers: Mapping[str, str],
    form_data: Optional[Mapping[str, str]],
    timeout_seconds: float,
    body: Optional[bytes] = None,
) -> TransportResponse:
    request_headers = dict(headers)
    if form_data is not None:
        body = urllib.parse.urlencode(form_data).encode("utf-8")
        request_headers.setdefault(
            "Content-Type", "application/x-www-form-urlencoded"
        )

    request = urllib.request.Request(
        url,
        data=body,
        headers=request_headers,
        method=method,
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
            raw = response.read().decode("utf-8", errors="replace")
            return TransportResponse(
                status_code=response.status,
                data=_parse_json_object(raw),
                text=raw,
            )
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        return TransportResponse(
            status_code=exc.code,
            data=_parse_json_object(raw),
            text=raw,
        )
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        # The caller sanitizes this message before exposing it.
        raise InstagramAPIError(f"無法連線至 Instagram API：{exc}") from exc


def _parse_json_object(raw: str) -> Optional[Mapping[str, Any]]:
    if not raw.strip():
        return None
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None


class InstagramClient:
    """Small client for Unified Login and legacy Instagram Login publishing."""

    def __init__(
        self,
        config: InstagramConfig,
        *,
        transport: Optional[Transport] = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if not config.access_token.strip():
            raise InstagramConfigError("缺少必要的 Instagram 環境變數：INSTAGRAM_ACCESS_TOKEN")
        if not _API_VERSION_RE.fullmatch(config.api_version):
            raise InstagramConfigError("INSTAGRAM_API_VERSION 格式應類似 v25.0")
        _normalize_login_mode(config.login_mode)
        _normalize_api_host(config.base_url or "")
        self.config = config
        self._transport = transport or _urllib_transport
        self._sleep = sleep
        self._clock = clock

    @classmethod
    def from_env(
        cls,
        environ: Optional[Mapping[str, str]] = None,
        *,
        require_user_id: bool = True,
        transport: Optional[Transport] = None,
    ) -> "InstagramClient":
        return cls(
            InstagramConfig.from_env(environ, require_user_id=require_user_id),
            transport=transport,
        )

    def _require_user_id(self) -> str:
        if not self.config.user_id.strip():
            raise InstagramConfigError(
                "缺少必要的 Instagram 環境變數：INSTAGRAM_USER_ID"
            )
        return self.config.user_id.strip()

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: Optional[Mapping[str, str]] = None,
        form_data: Optional[Mapping[str, str]] = None,
    ) -> Mapping[str, Any]:
        url = (
            (self.config.base_url or DEFAULT_BASE_URL).rstrip("/")
            + "/"
            + self.config.api_version
            + "/"
            + path.lstrip("/")
        )
        if params:
            url += "?" + urllib.parse.urlencode(params)

        headers = {
            "Accept": "application/json",
            "Authorization": f"Bearer {self.config.access_token}",
        }
        try:
            response = self._transport(
                method,
                url,
                headers,
                form_data,
                self.config.timeout_seconds,
            )
        except InstagramAPIError as exc:
            raise InstagramAPIError(
                _redact_secret(str(exc), self.config.access_token),
                status_code=exc.status_code,
                error_code=exc.error_code,
                error_subcode=exc.error_subcode,
                error_type=exc.error_type,
            ) from None

        data = response.data or {}
        error = data.get("error") if isinstance(data, Mapping) else None
        if response.status_code >= 400 or isinstance(error, Mapping):
            raise self._api_error(response, error if isinstance(error, Mapping) else None)
        if not isinstance(data, Mapping) or not data:
            raise InstagramAPIError(
                "Instagram API 回傳了無法解析的回應",
                status_code=response.status_code,
            )
        return data

    def _api_error(
        self,
        response: TransportResponse,
        error: Optional[Mapping[str, Any]],
    ) -> InstagramAPIError:
        if error:
            message = str(
                error.get("message")
                or error.get("error_user_msg")
                or "Instagram API 請求失敗"
            )
            error_type = error.get("type")
            return InstagramAPIError(
                _redact_secret(message, self.config.access_token),
                status_code=response.status_code,
                error_code=error.get("code"),
                error_subcode=error.get("error_subcode"),
                error_type=str(error_type) if error_type is not None else None,
            )

        detail = response.text.strip()
        message = "Instagram API 請求失敗"
        if detail:
            message += "：" + detail[:500]
        return InstagramAPIError(
            _redact_secret(message, self.config.access_token),
            status_code=response.status_code,
        )

    def check_account(self) -> Mapping[str, Any]:
        """Return basic information for the configured Instagram account.

        Unified Login system-user tokens are not tied to ``/me`` in the same
        way as legacy Instagram Login tokens, so unified mode reads the IG
        professional account node directly and requires its user ID.
        """

        if self.config.login_mode == LOGIN_MODE_UNIFIED:
            user_id = urllib.parse.quote(self._require_user_id(), safe="")
            return self._request(
                "GET",
                user_id,
                params={"fields": "id,username,name"},
            )
        return self._request(
            "GET",
            "me",
            params={"fields": "user_id,username,account_type"},
        )

    def create_reel_container(
        self,
        *,
        video_url: str,
        caption: str = "",
        cover_url: Optional[str] = None,
        share_to_feed: bool = True,
        ai_generated: bool = False,
    ) -> str:
        payload = build_reel_container_payload(
            video_url=video_url,
            caption=caption,
            cover_url=cover_url,
            share_to_feed=share_to_feed,
            ai_generated=ai_generated,
        )
        user_id = urllib.parse.quote(self._require_user_id(), safe="")
        data = self._request("POST", f"{user_id}/media", form_data=payload)
        container_id = data.get("id")
        if not container_id:
            raise InstagramAPIError("Instagram API 未回傳 media container ID")
        return str(container_id)

    def get_container_status(self, container_id: str) -> Mapping[str, Any]:
        if not str(container_id).strip():
            raise InstagramValidationError("container_id 不可為空")
        quoted_id = urllib.parse.quote(str(container_id).strip(), safe="")
        return self._request(
            "GET",
            quoted_id,
            params={"fields": "status_code,status"},
        )

    def wait_for_container(
        self,
        container_id: str,
        *,
        poll_interval_seconds: float = 10.0,
        timeout_seconds: float = 300.0,
        sleep: Optional[Callable[[float], None]] = None,
        clock: Optional[Callable[[], float]] = None,
    ) -> Mapping[str, Any]:
        if poll_interval_seconds <= 0:
            raise InstagramValidationError("poll interval 必須大於 0 秒")
        if timeout_seconds < 0:
            raise InstagramValidationError("timeout 不可小於 0 秒")

        sleep_fn = sleep or self._sleep
        clock_fn = clock or self._clock
        deadline = clock_fn() + timeout_seconds

        while True:
            status_data = self.get_container_status(container_id)
            status_code = str(status_data.get("status_code") or "").upper()
            if status_code in {"FINISHED", "PUBLISHED"}:
                return status_data
            if status_code in {"ERROR", "EXPIRED"}:
                detail = str(status_data.get("status") or status_code)
                detail = _redact_secret(detail, self.config.access_token)
                raise InstagramContainerError(
                    f"Instagram media container 處理失敗（{status_code}）：{detail}"
                )

            remaining = deadline - clock_fn()
            if remaining <= 0:
                raise InstagramContainerTimeout(
                    "等待 Instagram 處理影片逾時；container 尚未確認完成，"
                    "請勿直接重複發布，先檢查該 container 狀態"
                )
            sleep_fn(min(poll_interval_seconds, remaining))

    def publish_container(self, container_id: str) -> str:
        if not str(container_id).strip():
            raise InstagramValidationError("container_id 不可為空")
        user_id = urllib.parse.quote(self._require_user_id(), safe="")
        data = self._request(
            "POST",
            f"{user_id}/media_publish",
            form_data={"creation_id": str(container_id).strip()},
        )
        media_id = data.get("id")
        if not media_id:
            raise InstagramAPIError("Instagram API 未回傳已發布 media ID")
        return str(media_id)

    def publish_reel(
        self,
        *,
        video_url: str,
        caption: str = "",
        cover_url: Optional[str] = None,
        share_to_feed: bool = True,
        ai_generated: bool = False,
        poll_interval_seconds: float = 10.0,
        timeout_seconds: float = 300.0,
    ) -> dict[str, str]:
        """Create, wait for, and publish one Reel container.

        The caller must already have completed human review.  This method does
        not decide whether content is approved.
        """

        container_id = self.create_reel_container(
            video_url=video_url,
            caption=caption,
            cover_url=cover_url,
            share_to_feed=share_to_feed,
            ai_generated=ai_generated,
        )
        status_data = self.wait_for_container(
            container_id,
            poll_interval_seconds=poll_interval_seconds,
            timeout_seconds=timeout_seconds,
        )
        if str(status_data.get("status_code") or "").upper() == "PUBLISHED":
            return {
                "container_id": container_id,
                "media_id": container_id,
                "status_code": "PUBLISHED",
            }
        media_id = self.publish_container(container_id)
        return {
            "container_id": container_id,
            "media_id": media_id,
            "status_code": "PUBLISHED",
        }

    def create_resumable_container(
        self,
        *,
        caption: str = "",
        cover_url: Optional[str] = None,
        ai_generated: bool = False,
    ) -> tuple[str, str]:
        """Open a resumable-upload session; return (container_id, upload_uri)."""

        payload = build_resumable_container_payload(
            caption=caption,
            cover_url=cover_url,
            ai_generated=ai_generated,
        )
        user_id = urllib.parse.quote(self._require_user_id(), safe="")
        data = self._request("POST", f"{user_id}/media", form_data=payload)
        container_id = data.get("id")
        uri = data.get("uri")
        if not container_id or not uri:
            raise InstagramAPIError(
                "Instagram API 未回傳 resumable upload 的 container ID 或 uri"
            )
        return str(container_id), validate_upload_uri(str(uri))

    def upload_video_bytes(self, upload_uri: str, video_path: "str | Path") -> None:
        """POST the raw video bytes to Meta's rupload endpoint."""

        path = validate_video_file(video_path)
        uri = validate_upload_uri(upload_uri)
        data = path.read_bytes()
        headers = {
            "Authorization": f"OAuth {self.config.access_token}",
            "offset": "0",
            "file_size": str(len(data)),
            "Content-Type": "application/octet-stream",
        }
        try:
            response = self._transport(
                "POST",
                uri,
                headers,
                None,
                max(self.config.timeout_seconds, 300.0),
                body=data,
            )
        except InstagramAPIError as exc:
            raise InstagramAPIError(
                _redact_secret(str(exc), self.config.access_token),
                status_code=exc.status_code,
                error_code=exc.error_code,
                error_subcode=exc.error_subcode,
                error_type=exc.error_type,
            ) from None
        payload = response.data or {}
        error = payload.get("error") if isinstance(payload, Mapping) else None
        if response.status_code >= 400 or isinstance(error, Mapping):
            raise self._api_error(
                response, error if isinstance(error, Mapping) else None
            )

    def get_media_permalink(self, media_id: str) -> Optional[str]:
        """Best-effort permalink lookup; never blocks a completed publish."""

        try:
            data = self._request(
                "GET",
                urllib.parse.quote(str(media_id).strip(), safe=""),
                params={"fields": "permalink"},
            )
        except InstagramError:
            return None
        permalink = data.get("permalink")
        return str(permalink) if permalink else None

    def publish_reel_file(
        self,
        *,
        video_file: "str | Path",
        caption: str = "",
        cover_url: Optional[str] = None,
        ai_generated: bool = False,
        poll_interval_seconds: float = 10.0,
        timeout_seconds: float = 300.0,
    ) -> dict[str, str]:
        """Upload a local MP4/MOV directly and publish it as a Reel.

        The caller must already have completed human review.  Note that
        ``share_to_feed`` is not sent on resumable-upload containers because
        Meta does not list it as a supported parameter there.
        """

        path = validate_video_file(video_file)
        container_id, upload_uri = self.create_resumable_container(
            caption=caption,
            cover_url=cover_url,
            ai_generated=ai_generated,
        )
        self.upload_video_bytes(upload_uri, path)
        status_data = self.wait_for_container(
            container_id,
            poll_interval_seconds=poll_interval_seconds,
            timeout_seconds=timeout_seconds,
        )
        if str(status_data.get("status_code") or "").upper() == "PUBLISHED":
            media_id = container_id
        else:
            media_id = self.publish_container(container_id)
        result = {
            "container_id": container_id,
            "media_id": media_id,
            "status_code": "PUBLISHED",
        }
        permalink = self.get_media_permalink(media_id)
        if permalink:
            result["permalink"] = permalink
        return result


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="透過官方 Instagram API 發布已人工確認的 Reel"
    )
    parser.add_argument(
        "--check-account",
        action="store_true",
        help="只檢查設定帳號（unified 需 INSTAGRAM_USER_ID），不建立或發布內容",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="只驗證輸入並顯示 login mode/host 與 payload；不需 token、不連網",
    )
    source_group = parser.add_mutually_exclusive_group()
    source_group.add_argument(
        "--video-file",
        type=Path,
        help="本機 MP4/MOV 檔案路徑，以 resumable upload 直接上傳發布",
    )
    source_group.add_argument(
        "--video-url", help="Meta 可公開下載的 HTTPS 影片 URL"
    )
    caption_group = parser.add_mutually_exclusive_group()
    caption_group.add_argument("--caption", default="", help="Reel caption")
    caption_group.add_argument(
        "--caption-file",
        type=Path,
        help="以 UTF-8 讀取 caption 的文字檔",
    )
    parser.add_argument("--cover-url", help="選填的公開 HTTPS 封面圖片 URL")
    parser.add_argument(
        "--share-to-feed",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="是否同時顯示於個人檔案 feed（僅 --video-url 模式；直接上傳模式不送出此參數）",
    )
    parser.add_argument(
        "--ai-generated",
        action="store_true",
        help="明確標示 AI 生成內容，送出 is_ai_generated=true",
    )
    parser.add_argument(
        "--poll-interval",
        type=float,
        default=10.0,
        help="查詢 container 狀態的間隔秒數（預設：10）",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=300.0,
        help="等待 container 處理完成的逾時秒數（預設：300）",
    )
    return parser


def _read_caption(args: argparse.Namespace) -> str:
    if args.caption_file is not None:
        try:
            return args.caption_file.read_text(encoding="utf-8").rstrip("\r\n")
        except OSError as exc:
            raise InstagramValidationError(
                f"無法讀取 caption 檔案：{args.caption_file}"
            ) from exc
    return args.caption or ""


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    try:
        if args.check_account and args.dry_run:
            raise InstagramValidationError(
                "--check-account 與 --dry-run 不可同時使用"
            )

        if args.dry_run:
            if not args.video_url and not args.video_file:
                raise InstagramValidationError(
                    "--dry-run 需要 --video-file 或 --video-url"
                )
            extra: dict[str, Any] = {}
            if args.video_file:
                video_path = validate_video_file(args.video_file)
                payload = build_resumable_container_payload(
                    caption=_read_caption(args),
                    cover_url=args.cover_url,
                    ai_generated=args.ai_generated,
                )
                extra = {
                    "upload_mode": "resumable_file",
                    "video_file": str(video_path),
                    "file_size": video_path.stat().st_size,
                }
            else:
                payload = build_reel_container_payload(
                    video_url=args.video_url,
                    caption=_read_caption(args),
                    cover_url=args.cover_url,
                    share_to_feed=args.share_to_feed,
                    ai_generated=args.ai_generated,
                )
                extra = {"upload_mode": "video_url"}
            login_mode = _normalize_login_mode(
                os.environ.get("INSTAGRAM_LOGIN_MODE")
            )
            api_host_value = (os.environ.get("INSTAGRAM_API_HOST") or "").strip()
            api_host = (
                _normalize_api_host(api_host_value)
                if api_host_value
                else API_HOSTS_BY_LOGIN_MODE[login_mode]
            )
            print(
                json.dumps(
                    {
                        "dry_run": True,
                        "login_mode": login_mode,
                        "api_host": api_host,
                        "container_payload": payload,
                        **extra,
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 0

        if args.check_account:
            login_mode = _normalize_login_mode(
                os.environ.get("INSTAGRAM_LOGIN_MODE")
            )
            client = InstagramClient.from_env(
                require_user_id=login_mode == LOGIN_MODE_UNIFIED
            )
            account = client.check_account()
            print(json.dumps(dict(account), ensure_ascii=False, indent=2))
            return 0

        if not args.video_url and not args.video_file:
            raise InstagramValidationError(
                "發布 Reel 需要 --video-file 或 --video-url"
            )
        client = InstagramClient.from_env(require_user_id=True)
        if args.video_file:
            result = client.publish_reel_file(
                video_file=args.video_file,
                caption=_read_caption(args),
                cover_url=args.cover_url,
                ai_generated=args.ai_generated,
                poll_interval_seconds=args.poll_interval,
                timeout_seconds=args.timeout,
            )
        else:
            result = client.publish_reel(
                video_url=args.video_url,
                caption=_read_caption(args),
                cover_url=args.cover_url,
                share_to_feed=args.share_to_feed,
                ai_generated=args.ai_generated,
                poll_interval_seconds=args.poll_interval,
                timeout_seconds=args.timeout,
            )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (InstagramConfigError, InstagramValidationError) as exc:
        print(f"錯誤：{exc}", file=sys.stderr)
        return 2
    except InstagramError as exc:
        print(f"錯誤：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
