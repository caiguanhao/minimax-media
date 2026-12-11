#!/usr/bin/env python3
"""Generate MiniMax H3 images and videos and save them locally.

Bundled CLI for the minimax-media Claude Code skill. Standard library only,
so it can run with `python3 -I` without site-packages or cwd imports.

Usage: run `python3 -I <this file> --help`.
"""

from __future__ import annotations

import argparse
import base64
import getpass
import hashlib
import json
import mimetypes
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

DEFAULT_BASE_URL = "https://api.minimax.cn"
BASE_URL_ALIASES = {
    "cn": "https://api.minimax.cn",
    "io": "https://api.minimax.io",
}
DEFAULT_CONFIG_PATH = Path.home() / ".claude" / "minimax" / ".env"
SCRIPT_PATH = Path(__file__).resolve()
USER_AGENT = "minimax-media-skill/1.0"
MINIMAX_HOSTS = {"minimax.cn", "minimax.io", "minimaxi.com", "minimax.chat"}
MINIMAX_HOST_SUFFIXES = (".minimax.cn", ".minimax.io", ".minimaxi.com", ".minimax.chat")

IMAGE_MODELS = ("MiniMax-H3-Image", "MiniMax-H3-Image-Highspeed")
VIDEO_MODELS = (
    "MiniMax-H3",
    "MiniMax-H3-Highspeed",
    "MiniMax-H3-Lite",
    "MiniMax-H3-Max",
)
OUTPUT_FORMATS = ("jpeg", "jpg", "png", "webp")
RESOLUTIONS = ("480P", "768P", "2K")
RATIOS = ("adaptive", "21:9", "16:9", "4:3", "1:1", "3:4", "9:16")
AREAS = ("1K", "2K", "4K")

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2
EXIT_AUTH = 3
EXIT_TASK_FAILED = 4
EXIT_TIMEOUT = 5

def setup_hint() -> str:
    return (
        "MiniMax API key is not configured.\n"
        "Run this once in your terminal:\n"
        f'  python3 -I "{SCRIPT_PATH}" set-key\n'
        "Or set the MINIMAX_API_KEY environment variable."
    )

MIME_BY_EXT = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".heic": "image/heic",
    ".heif": "image/heif",
    ".mp4": "video/mp4",
    ".mov": "video/quicktime",
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
}
KIND_LIMITS = {
    "image": 30 * 1024 * 1024,
    "video": 50 * 1024 * 1024,
    "audio": 15 * 1024 * 1024,
}
MAX_PAYLOAD_BYTES = 60 * 1024 * 1024

# Local video containers we will convert to MP4 for API compatibility.
CONVERTIBLE_VIDEO_SUFFIXES = {
    ".mov", ".m4v", ".avi", ".mkv", ".webm", ".wmv", ".asf", ".flv",
    ".ts", ".mts", ".m2ts", ".3gp", ".mpg", ".mpeg", ".ogv", ".gif",
    ".rmvb", ".rm", ".vob",
}
ALLOWED_VIDEO_CODECS = {"h264", "hevc", "h265"}
ALLOWED_AUDIO_CODECS = {"aac", "mp3"}


class MiniMaxError(Exception):
    def __init__(
        self,
        message: str,
        exit_code: int = EXIT_ERROR,
        http_status: Optional[int] = None,
    ):
        super().__init__(message)
        self.exit_code = exit_code
        self.http_status = http_status


@dataclass
class Config:
    api_key: Optional[str]
    key_source: str
    base_url: str
    config_path: Path
    anthropic_base_url: Optional[str] = None
    anthropic_is_minimax: bool = False
    anthropic_token_available: bool = False
    suggested_base_url: Optional[str] = None


def log(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------


def read_env_file(path: Path) -> dict:
    values = {}
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return values
    except (OSError, UnicodeDecodeError) as exc:
        log(f"Warning: could not read {path}: {exc}")
        return values
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].strip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key:
            values[key] = value
    return values


def normalize_base_url(value: str) -> str:
    value = value.strip().rstrip("/")
    alias = BASE_URL_ALIASES.get(value.lower())
    if alias:
        return alias
    if not re.match(r"^https?://", value, re.IGNORECASE):
        value = "https://" + value
    parsed = urllib.parse.urlparse(value)
    if not parsed.netloc:
        raise MiniMaxError(f"Invalid base URL: {value}", EXIT_USAGE)
    return value.rstrip("/")


def is_minimax_host(host: Optional[str]) -> bool:
    host = (host or "").lower().rstrip(".")
    return host in MINIMAX_HOSTS or any(
        host.endswith(suffix) for suffix in MINIMAX_HOST_SUFFIXES
    )


def detect_minimax_anthropic_base(raw: Optional[str]) -> tuple:
    """Return (is_minimax, suggested_api_base_url) for ANTHROPIC_BASE_URL."""
    raw = (raw or "").strip()
    if not raw:
        return False, None
    if not re.match(r"^https?://", raw, re.IGNORECASE):
        raw = "https://" + raw
    parsed = urllib.parse.urlparse(raw)
    if not is_minimax_host(parsed.hostname):
        return False, None
    host = (parsed.hostname or "").lower().rstrip(".")
    port = f":{parsed.port}" if parsed.port else ""
    return True, f"{parsed.scheme}://{host}{port}"


def anthropic_token_hint() -> str:
    return (
        "Detected a MiniMax ANTHROPIC_BASE_URL.\n"
        "If ANTHROPIC_AUTH_TOKEN belongs to the same MiniMax account, save it as the\n"
        "MiniMax API key (copied into the 600-permission config file) with:\n"
        f'  python3 -I "{SCRIPT_PATH}" set-key --use-anthropic-token'
    )


def warn_permissive_config(path: Path) -> None:
    try:
        mode = path.stat().st_mode
    except OSError:
        return
    if mode & (stat.S_IRWXG | stat.S_IRWXO):
        log(f"Warning: {path} is accessible by group/others; run chmod 600 {path}.")


def resolve_config(args: argparse.Namespace, require_key: bool = True) -> Config:
    raw_config = getattr(args, "config_file", None)
    config_path = Path(raw_config).expanduser() if raw_config else DEFAULT_CONFIG_PATH
    file_values = read_env_file(config_path) if config_path.exists() else {}

    anthropic_base_url = os.environ.get("ANTHROPIC_BASE_URL")
    anthropic_is_minimax, suggested_base_url = detect_minimax_anthropic_base(
        anthropic_base_url
    )
    anthropic_token = (os.environ.get("ANTHROPIC_AUTH_TOKEN") or "").strip()
    anthropic_token_available = bool(anthropic_token and anthropic_is_minimax)

    env_key = os.environ.get("MINIMAX_API_KEY")
    if env_key:
        api_key, key_source = env_key, "env"
    elif file_values.get("MINIMAX_API_KEY"):
        api_key, key_source = file_values["MINIMAX_API_KEY"], "file"
    else:
        api_key, key_source = None, "missing"

    if key_source == "file" and config_path.exists():
        warn_permissive_config(config_path)

    base_raw = (
        getattr(args, "base_url", None)
        or os.environ.get("MINIMAX_BASE_URL")
        or file_values.get("MINIMAX_BASE_URL")
        or (suggested_base_url if anthropic_is_minimax else None)
        or DEFAULT_BASE_URL
    )
    base_url = normalize_base_url(base_raw)

    if require_key and not api_key:
        hint = setup_hint()
        if anthropic_token_available:
            hint += "\n\n" + anthropic_token_hint()
        raise MiniMaxError(hint, EXIT_AUTH)

    return Config(
        api_key=api_key,
        key_source=key_source,
        base_url=base_url,
        config_path=config_path,
        anthropic_base_url=anthropic_base_url,
        anthropic_is_minimax=anthropic_is_minimax,
        anthropic_token_available=anthropic_token_available,
        suggested_base_url=suggested_base_url,
    )


def write_env_file(path: Path, values: dict) -> None:
    directory = path.parent
    directory.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(directory, 0o700)
    except OSError:
        pass

    order = ["MINIMAX_API_KEY", "MINIMAX_BASE_URL"]
    keys = [key for key in order if values.get(key) not in (None, "")]

    lines = []
    for key in keys:
        value = str(values[key])
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
            continue
        if "\n" in value or "\r" in value:
            raise MiniMaxError(f"Invalid newline in config value for {key}.", EXIT_USAGE)
        lines.append(f"{key}={value}\n")
    if not lines:
        lines = ["# MiniMax media configuration\n"]

    tmp = directory / f".env.tmp.{os.getpid()}"
    fd = None
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            fd = None
            handle.writelines(lines)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
        os.chmod(path, 0o600)
    finally:
        if fd is not None:
            os.close(fd)
        try:
            tmp.unlink()
        except FileNotFoundError:
            pass


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------


def parse_json_bytes(body: bytes) -> Optional[Any]:
    if not body:
        return None
    try:
        return json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None


def format_api_error(parsed: Any, body: bytes, status: int) -> str:
    message = None
    request_id = None
    if isinstance(parsed, dict):
        error = parsed.get("error")
        if isinstance(error, dict):
            message = error.get("message") or error.get("type")
            code = error.get("code") or error.get("http_code")
            if message and code:
                message = f"{message} (code {code})"
        elif isinstance(error, str):
            message = error
        if not message:
            base_resp = parsed.get("base_resp")
            if isinstance(base_resp, dict):
                message = base_resp.get("status_msg")
        if not message:
            message = parsed.get("message")
        request_id = parsed.get("request_id")
    if not message:
        message = body[:500].decode("utf-8", "replace").strip() or "Unknown error"

    text = f"HTTP {status}: {message}"
    if status == 402:
        text += "\nHint: insufficient balance or quota."
    elif status == 422:
        text += "\nHint: input or output was rejected (often content safety)."
    elif status == 429:
        text += "\nHint: rate limited; retry later."
    if request_id:
        text += f"\nrequest_id: {request_id}"
    return text


def raise_for_base_resp(parsed: Any) -> None:
    if not isinstance(parsed, dict):
        return
    base_resp = parsed.get("base_resp")
    if isinstance(base_resp, dict):
        code = base_resp.get("status_code")
        if code not in (None, 0, "0"):
            message = base_resp.get("status_msg") or "Unknown API error"
            raise MiniMaxError(f"API error: {message} (code {code})", EXIT_ERROR)


def api_request(
    method: str,
    url: str,
    api_key: Optional[str],
    payload: Optional[dict] = None,
    timeout: float = 60.0,
    retries: int = 0,
) -> tuple:
    if not api_key:
        raise MiniMaxError(setup_hint(), EXIT_AUTH)

    data = None
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Accept": "application/json",
        "User-Agent": USER_AGENT,
    }
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"

    last_error = None
    for attempt in range(retries + 1):
        request = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                body = response.read()
                parsed = parse_json_bytes(body)
                raise_for_base_resp(parsed)
                return parsed, dict(response.headers), response.status
        except urllib.error.HTTPError as exc:
            body = exc.read()
            parsed = parse_json_bytes(body)
            message = format_api_error(parsed, body, exc.code)
            if exc.code in (401, 403):
                raise MiniMaxError(
                    f"{message}\nHint: check that the key and region match (--base-url cn|io).",
                    EXIT_AUTH,
                    http_status=exc.code,
                ) from None
            if exc.code in (429, 500, 502, 503, 504) and attempt < retries:
                last_error = message
                time.sleep(2 ** attempt)
                continue
            raise MiniMaxError(message, EXIT_ERROR, http_status=exc.code) from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            reason = getattr(exc, "reason", exc)
            if attempt < retries:
                last_error = str(reason)
                time.sleep(2 ** attempt)
                continue
            raise MiniMaxError(f"Network error: {reason}", EXIT_ERROR) from None

    raise MiniMaxError(f"Request failed: {last_error}", EXIT_ERROR)


def download_file(url: str, path: Path, timeout: float = 180.0, retries: int = 2) -> int:
    last_error = None
    for attempt in range(retries + 1):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(request, timeout=timeout) as response:
                if response.status != 200:
                    raise MiniMaxError(f"HTTP {response.status}", EXIT_ERROR)
                with open(path, "wb") as handle:
                    shutil.copyfileobj(response, handle, length=256 * 1024)
            size = path.stat().st_size
            if size <= 0:
                last_error = "empty file"
                if attempt < retries:
                    time.sleep(2 ** attempt)
                    continue
                break
            return size
        except urllib.error.HTTPError as exc:
            last_error = f"HTTP {exc.code}"
            if attempt < retries and exc.code in (429, 500, 502, 503, 504):
                time.sleep(2 ** attempt)
                continue
            break
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_error = str(getattr(exc, "reason", exc))
            if attempt < retries:
                time.sleep(2 ** attempt)
                continue
            break

    try:
        path.unlink()
    except FileNotFoundError:
        pass
    hint = ""
    if last_error and ("403" in last_error or "404" in last_error):
        hint = " The URL may have expired; regenerate or query the task again."
    raise MiniMaxError(
        f"Download failed after {retries + 1} attempts ({last_error}).{hint}",
        EXIT_ERROR,
    )


# ---------------------------------------------------------------------------
# Validation and payloads
# ---------------------------------------------------------------------------


def validate_prompt(prompt: str, max_chars: int) -> str:
    prompt = (prompt or "").strip()
    if not prompt:
        raise MiniMaxError("Prompt must not be empty.", EXIT_USAGE)
    if len(prompt) > max_chars:
        raise MiniMaxError(
            f"Prompt is too long: {len(prompt)} chars (max {max_chars}).", EXIT_USAGE
        )
    return prompt


def validate_ratio(value: str) -> None:
    match = re.fullmatch(r"(\d+):(\d+)", value)
    if not match:
        raise MiniMaxError(f"Invalid ratio: {value}. Use X:Y, e.g. 16:9.", EXIT_USAGE)
    width, height = int(match.group(1)), int(match.group(2))
    if not (1 <= width <= 300 and 1 <= height <= 300):
        raise MiniMaxError(
            f"Invalid ratio {value}: both sides must be between 1 and 300.", EXIT_USAGE
        )
    ratio = width / height
    if ratio < 1 / 3 or ratio > 3:
        raise MiniMaxError(f"Invalid ratio {value}: must be between 1:3 and 3:1.", EXIT_USAGE)


def validate_size(value: str) -> str:
    match = re.fullmatch(r"(\d+)[xX](\d+)", value.strip())
    if not match:
        raise MiniMaxError(f"Invalid size: {value}. Use WIDTHxHEIGHT, e.g. 1536x1024.", EXIT_USAGE)
    width, height = int(match.group(1)), int(match.group(2))
    pixels = width * height
    if not (655_360 <= pixels <= 20_000_000):
        raise MiniMaxError(
            f"Invalid size {value}: area must be 655,360–20,000,000 px.", EXIT_USAGE
        )
    ratio = width / height
    if ratio < 1 / 3 or ratio > 3:
        raise MiniMaxError(f"Invalid size {value}: ratio must be between 1:3 and 3:1.", EXIT_USAGE)
    return f"{width}x{height}"


def probe_video_codecs(path: Path) -> tuple:
    """Return (video_codec, audio_codec) or (None, None) if probing failed."""
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return None, None
    command = [
        ffprobe,
        "-v",
        "error",
        "-show_entries",
        "stream=codec_type,codec_name",
        "-of",
        "json",
        str(path),
    ]
    try:
        result = subprocess.run(
            command,
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=30,
        )
        data = json.loads(result.stdout.decode("utf-8", "replace"))
    except (
        subprocess.CalledProcessError,
        subprocess.TimeoutExpired,
        OSError,
        json.JSONDecodeError,
    ):
        return None, None

    video_codec = None
    audio_codec = None
    for stream in data.get("streams", []):
        codec = (stream.get("codec_name") or "").lower()
        if stream.get("codec_type") == "video" and video_codec is None:
            video_codec = codec
        elif stream.get("codec_type") == "audio" and audio_codec is None:
            audio_codec = codec
    return video_codec, audio_codec


def run_ffmpeg_to_mp4(
    ffmpeg: str, source: Path, output: Path, codec_args: list, description: str
) -> bool:
    command = [
        ffmpeg,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(source),
        "-map",
        "0:v:0",
        "-map",
        "0:a?",
        *codec_args,
        "-movflags",
        "+faststart",
        str(output),
    ]
    try:
        subprocess.run(
            command,
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
    except subprocess.CalledProcessError as exc:
        detail = exc.stderr.decode("utf-8", "replace").strip()[:500]
        log(f"ffmpeg {description} failed: {detail}")
        return False
    return output.is_file() and output.stat().st_size > 0


def convert_video_to_mp4(path: Path) -> bytes:
    """Convert local video to MP4, preferring stream copy over re-encoding."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise MiniMaxError(
            f"{path.name} must be converted to MP4 for the MiniMax API, but "
            "ffmpeg was not found. Convert it to MP4 (H.264/H.265 + AAC/MP3) "
            "first, then retry.",
            EXIT_USAGE,
        )

    video_codec, audio_codec = probe_video_codecs(path)
    video_ok = video_codec is None or video_codec in ALLOWED_VIDEO_CODECS
    audio_ok = audio_codec is None or audio_codec in ALLOWED_AUDIO_CODECS

    attempts = []
    if video_ok and audio_ok:
        attempts.append((["-c", "copy"], "stream copy; no re-encode", False))
    if video_ok and not audio_ok:
        attempts.append(
            (
                ["-c:v", "copy", "-c:a", "aac", "-b:a", "128k"],
                "copy video, transcode audio to AAC",
                True,
            )
        )
    attempts.append(
        (
            [
                "-c:v",
                "libx264",
                "-preset",
                "medium",
                "-crf",
                "20",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
            ],
            "H.264/AAC transcode; re-encodes the video",
            True,
        )
    )

    with tempfile.TemporaryDirectory(prefix="minimax-media-") as tmpdir:
        output = Path(tmpdir) / "input.mp4"
        for codec_args, description, _reencodes in attempts:
            log(f"Converting {path.name} to MP4 ({description})...")
            if run_ffmpeg_to_mp4(ffmpeg, path, output, codec_args, description):
                return output.read_bytes()

    raise MiniMaxError(
        f"ffmpeg could not convert {path.name} to MP4. Convert it manually to "
        "MP4 (H.264/H.265 + AAC/MP3) and retry.",
        EXIT_USAGE,
    )


def encode_media(value: str, kind: str) -> str:
    value = value.strip()
    if not value:
        raise MiniMaxError(f"Empty {kind} input.", EXIT_USAGE)
    if re.match(r"^(https?://|data:|mm_file://)", value, re.IGNORECASE):
        return value

    path = Path(value).expanduser()
    if not path.is_file():
        raise MiniMaxError(f"{kind.capitalize()} file not found: {value}", EXIT_USAGE)

    size = path.stat().st_size
    limit = KIND_LIMITS[kind]
    if size > limit:
        raise MiniMaxError(
            f"{kind.capitalize()} file is too large: {size} bytes (max {limit}).",
            EXIT_USAGE,
        )

    suffix = path.suffix.lower()

    if kind == "video":
        if suffix == ".mp4":
            video_codec, audio_codec = probe_video_codecs(path)
            codecs_ok = (
                (video_codec is None or video_codec in ALLOWED_VIDEO_CODECS)
                and (audio_codec is None or audio_codec in ALLOWED_AUDIO_CODECS)
            )
            raw = path.read_bytes() if codecs_ok else convert_video_to_mp4(path)
        elif suffix in CONVERTIBLE_VIDEO_SUFFIXES:
            raw = convert_video_to_mp4(path)
        else:
            raise MiniMaxError(
                f"Unsupported video format: {path.suffix or '(none)'}. "
                "Convert it to MP4 first (common formats such as .mov, .m4v, "
                ".avi, .mkv, .webm, .wmv, .flv, .ts, .3gp are converted "
                "automatically).",
                EXIT_USAGE,
            )
        if len(raw) > limit:
            raise MiniMaxError(
                f"Converted video is too large: {len(raw)} bytes (max {limit}).",
                EXIT_USAGE,
            )
        mime = "video/mp4"
    else:
        mime = MIME_BY_EXT.get(suffix)
        if not mime or not mime.startswith(kind + "/"):
            guessed, _ = mimetypes.guess_type(path.name)
            if guessed and guessed.startswith(kind + "/"):
                mime = guessed
            else:
                raise MiniMaxError(
                    f"Unsupported {kind} file type: {path.suffix or '(none)'}.",
                    EXIT_USAGE,
                )
        raw = path.read_bytes()

    encoded = base64.b64encode(raw).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def check_payload_size(payload: dict) -> None:
    encoded = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    if len(encoded) > MAX_PAYLOAD_BYTES:
        raise MiniMaxError(
            f"Request payload is too large: {len(encoded)} bytes "
            f"(max {MAX_PAYLOAD_BYTES}). Use public URLs or fewer/smaller references.",
            EXIT_USAGE,
        )


def build_image_payload(args: argparse.Namespace, editing: bool = False) -> dict:
    if args.model not in IMAGE_MODELS:
        raise MiniMaxError(
            f"Unknown image model: {args.model}. Choose one of: {', '.join(IMAGE_MODELS)}.",
            EXIT_USAGE,
        )
    prompt = validate_prompt(args.prompt, 32_000)
    if not (1 <= args.n <= 10):
        raise MiniMaxError("--n must be between 1 and 10.", EXIT_USAGE)

    output_format = args.output_format.lower()
    if output_format not in OUTPUT_FORMATS:
        raise MiniMaxError(f"Unsupported output format: {output_format}.", EXIT_USAGE)

    payload = {
        "model": args.model,
        "prompt": prompt,
        "n": args.n,
        "output_format": output_format,
        "response_format": args.response_format,
    }

    if args.size and args.size.strip().lower() != "auto":
        if args.aspect_ratio or args.area:
            raise MiniMaxError(
                "--size cannot be combined with --aspect-ratio or --area.",
                EXIT_USAGE,
            )
        payload["size"] = validate_size(args.size)
    else:
        area = args.area or "2K"
        if area not in AREAS:
            raise MiniMaxError(f"Unsupported --area: {area}.", EXIT_USAGE)
        payload["area"] = area
        if args.aspect_ratio:
            if args.aspect_ratio != "auto":
                validate_ratio(args.aspect_ratio)
            payload["aspect_ratio"] = args.aspect_ratio
        if args.no_prompt_enhance and (
            not args.aspect_ratio or args.aspect_ratio == "auto"
        ):
            raise MiniMaxError(
                "--no-prompt-enhance requires --size or a fixed --aspect-ratio.",
                EXIT_USAGE,
            )

    if args.no_prompt_enhance:
        payload["disable_prompt_enhanced"] = True
    if args.compression is not None:
        if not (0 <= args.compression <= 100):
            raise MiniMaxError("--compression must be between 0 and 100.", EXIT_USAGE)
        if output_format in ("jpeg", "jpg", "webp"):
            payload["output_compression"] = args.compression
        else:
            log("Note: --compression only applies to jpeg/jpg/webp; ignoring it.")
    if args.watermark:
        payload["aigc_watermark"] = True

    if editing:
        images = args.image or []
        if not (1 <= len(images) <= 16):
            raise MiniMaxError("--image must be supplied 1 to 16 times.", EXIT_USAGE)
        payload["images"] = [{"image_url": encode_media(value, "image")} for value in images]

    check_payload_size(payload)
    return payload


def is_china_base(base_url: str) -> bool:
    host = urllib.parse.urlparse(base_url).hostname or ""
    return host == "minimax.cn" or host.endswith(".minimax.cn")


def build_video_payload(args: argparse.Namespace, base_url: str) -> dict:
    if args.model not in VIDEO_MODELS:
        raise MiniMaxError(
            f"Unknown video model: {args.model}. Choose one of: {', '.join(VIDEO_MODELS)}.",
            EXIT_USAGE,
        )
    prompt = validate_prompt(args.prompt, 7_000)

    resolution = args.resolution
    if resolution not in RESOLUTIONS:
        raise MiniMaxError(f"Unsupported --resolution: {resolution}.", EXIT_USAGE)
    if resolution == "2K" and args.model != "MiniMax-H3":
        raise MiniMaxError("2K is only supported by MiniMax-H3.", EXIT_USAGE)
    if resolution == "480P" and args.model == "MiniMax-H3" and is_china_base(base_url):
        raise MiniMaxError(
            "MiniMax-H3 does not support 480P on the China endpoint. "
            "Use 768P/2K, or switch to --base-url io.",
            EXIT_USAGE,
        )

    duration = args.duration
    if not (4 <= duration <= 15):
        raise MiniMaxError("--duration must be between 4 and 15 seconds.", EXIT_USAGE)
    if args.model == "MiniMax-H3-Max" and duration < 5:
        raise MiniMaxError("MiniMax-H3-Max requires --duration between 5 and 15 seconds.", EXIT_USAGE)

    reference_images = args.reference_image or []
    reference_videos = args.reference_video or []
    reference_audios = args.reference_audio or []
    if len(reference_images) > 9:
        raise MiniMaxError("At most 9 --reference-image inputs are allowed.", EXIT_USAGE)
    if len(reference_videos) > 3:
        raise MiniMaxError("At most 3 --reference-video inputs are allowed.", EXIT_USAGE)
    if len(reference_audios) > 3:
        raise MiniMaxError("At most 3 --reference-audio inputs are allowed.", EXIT_USAGE)

    has_frames = bool(args.first_frame or args.last_frame)
    has_references = bool(reference_images or reference_videos or reference_audios)
    if has_frames and has_references:
        raise MiniMaxError(
            "First/last-frame inputs cannot be combined with reference inputs.",
            EXIT_USAGE,
        )

    content = [{"type": "text", "text": prompt}]

    if has_frames:
        if args.ratio not in (None, "adaptive"):
            log("Note: image-to-video always uses ratio=adaptive; ignoring --ratio.")
        ratio = "adaptive"
        if args.first_frame:
            content.append(
                {
                    "type": "image_url",
                    "image_url": {"url": encode_media(args.first_frame, "image")},
                    "role": "first_frame",
                }
            )
        if args.last_frame:
            content.append(
                {
                    "type": "image_url",
                    "image_url": {"url": encode_media(args.last_frame, "image")},
                    "role": "last_frame",
                }
            )
    elif has_references:
        if args.model == "MiniMax-H3-Lite":
            if args.ratio is None:
                ratio = "16:9"
            elif args.ratio == "adaptive":
                raise MiniMaxError(
                    "MiniMax-H3-Lite requires a concrete --ratio in reference mode.",
                    EXIT_USAGE,
                )
            else:
                ratio = args.ratio
        else:
            ratio = args.ratio or "adaptive"
        for value in reference_images:
            content.append(
                {
                    "type": "image_url",
                    "image_url": {"url": encode_media(value, "image")},
                    "role": "reference_image",
                }
            )
        for value in reference_videos:
            content.append(
                {
                    "type": "video_url",
                    "video_url": {"url": encode_media(value, "video")},
                    "role": "reference_video",
                }
            )
        for value in reference_audios:
            content.append(
                {
                    "type": "audio_url",
                    "audio_url": {"url": encode_media(value, "audio")},
                    "role": "reference_audio",
                }
            )
    else:
        ratio = args.ratio or "16:9"
        if ratio == "adaptive":
            raise MiniMaxError("Text-to-video requires a concrete --ratio (e.g. 16:9).", EXIT_USAGE)

    if ratio not in RATIOS:
        raise MiniMaxError(f"Unsupported --ratio: {ratio}.", EXIT_USAGE)
    if ratio != "adaptive":
        validate_ratio(ratio)

    payload = {
        "model": args.model,
        "content": content,
        "resolution": resolution,
        "duration": duration,
        "ratio": ratio,
        "generate_audio": not args.no_audio,
        "aigc_watermark": bool(args.watermark),
    }
    if args.prompt_expansion:
        if args.model != "MiniMax-H3-Max":
            raise MiniMaxError("--prompt-expansion is only supported by MiniMax-H3-Max.", EXIT_USAGE)
        payload["extra"] = {"prompt_expansion_mode": args.prompt_expansion}

    check_payload_size(payload)
    return payload


# ---------------------------------------------------------------------------
# Output helpers
# ---------------------------------------------------------------------------


def slugify(text: str, explicit: Optional[str] = None) -> str:
    source = explicit if explicit else text
    slug = re.sub(r"[^A-Za-z0-9]+", "-", source.lower()).strip("-")[:40].strip("-")
    if not slug:
        slug = "media-" + hashlib.sha1(text.encode("utf-8")).hexdigest()[:8]
    return slug


def timestamp() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def resolve_out_dir(args: argparse.Namespace) -> Path:
    raw = getattr(args, "out_dir", None) or os.getcwd()
    path = Path(raw).expanduser()
    if path.exists() and not path.is_dir():
        raise MiniMaxError(f"Output path is not a directory: {path}", EXIT_USAGE)
    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise MiniMaxError(f"Cannot create output directory {path}: {exc}", EXIT_USAGE) from None
    return path.resolve()


def reserve_path(out_dir: Path, stem: str, ext: str) -> Path:
    counter = 0
    while True:
        suffix = "" if counter == 0 else f"-{counter + 1}"
        candidate = out_dir / f"{stem}{suffix}.{ext}"
        try:
            fd = os.open(candidate, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
            os.close(fd)
            return candidate
        except FileExistsError:
            counter += 1
            if counter > 999:
                raise MiniMaxError("Could not find a free output filename.", EXIT_USAGE)


def save_b64_file(path: Path, encoded: str) -> int:
    try:
        raw = base64.b64decode(encoded, validate=True)
    except Exception as exc:
        path.unlink(missing_ok=True)
        raise MiniMaxError(f"Invalid b64_json payload: {exc}", EXIT_ERROR) from None
    if not raw:
        path.unlink(missing_ok=True)
        raise MiniMaxError("Decoded b64_json payload is empty.", EXIT_ERROR)
    try:
        path.write_bytes(raw)
    except OSError:
        path.unlink(missing_ok=True)
        raise
    return len(raw)


def image_extension(item: dict, requested_format: str) -> str:
    fmt = (item.get("output_format") or requested_format or "jpeg").lower()
    if fmt in ("jpeg", "jpg"):
        return "jpg"
    if fmt in ("png", "webp"):
        return fmt
    return "jpg"


def video_extension(url: str) -> str:
    suffix = Path(urllib.parse.urlparse(url).path).suffix.lower()
    if suffix in (".mp4", ".mov", ".webm", ".m4v"):
        return suffix[1:]
    return "mp4"


def emit_json(value: Any) -> None:
    json.dump(value, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")


def redact_json(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: redact_json(item) for key, item in value.items()}
    if isinstance(value, list):
        return [redact_json(item) for item in value]
    if isinstance(value, str) and value.startswith("data:") and ";base64," in value:
        mime, encoded = value[5:].split(";base64,", 1)
        return f"data:{mime};base64,<redacted {len(encoded)} chars>"
    return value


def emit_dry_run(kind: str, config: Config, url: str, payload: dict) -> None:
    emit_json(
        {
            "dry_run": True,
            "kind": kind,
            "method": "POST",
            "url": url,
            "base_url": config.base_url,
            "payload": redact_json(payload),
        }
    )


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------


def save_image_response(
    parsed: Any, args: argparse.Namespace, config: Config, payload: dict
) -> int:
    if not isinstance(parsed, dict):
        raise MiniMaxError("Unexpected response from the image API.", EXIT_ERROR)
    data = parsed.get("data")
    if not isinstance(data, list) or not data:
        raise MiniMaxError("The image API returned no data.", EXIT_ERROR)

    out_dir = resolve_out_dir(args)
    slug = slugify(payload.get("prompt", ""), getattr(args, "slug", None))
    stamp = timestamp()
    requested_format = payload.get("output_format", "jpeg")
    saved = []
    errors = []

    for index, item in enumerate(data):
        if not isinstance(item, dict):
            errors.append({"index": index, "code": None, "message": "invalid response item"})
            continue
        if item.get("error"):
            error = item["error"] if isinstance(item["error"], dict) else {"message": str(item["error"])}
            errors.append(
                {
                    "index": index,
                    "code": error.get("code"),
                    "message": error.get("message"),
                }
            )
            log(
                f"[image {index}] failed: "
                f"{error.get('code') or ''} {error.get('message') or ''}".strip()
            )
            continue

        ext = image_extension(item, requested_format)
        suffix = f"-{index + 1:02d}" if len(data) > 1 else ""
        stem = f"minimax-{stamp}-{slug}{suffix}"
        path = reserve_path(out_dir, stem, ext)
        try:
            if item.get("url"):
                size = download_file(item["url"], path)
            elif item.get("b64_json"):
                size = save_b64_file(path, item["b64_json"])
            else:
                path.unlink(missing_ok=True)
                errors.append({"index": index, "code": None, "message": "no url or b64_json"})
                log(f"[image {index}] failed: response has neither url nor b64_json")
                continue
        except MiniMaxError as exc:
            path.unlink(missing_ok=True)
            errors.append({"index": index, "code": None, "message": str(exc)})
            log(f"[image {index}] save failed: {exc}")
            continue

        saved.append(
            {
                "path": str(path.resolve()),
                "bytes": size,
                "index": index,
                "url": item.get("url"),
            }
        )

    result = {
        "ok": bool(saved),
        "kind": "image",
        "model": payload.get("model"),
        "base_url": config.base_url,
        "request_id": parsed.get("request_id"),
        "saved": saved,
        "errors": errors,
        "usage": parsed.get("usage") or {},
    }
    if getattr(args, "json", False):
        emit_json(result)
    else:
        for entry in saved:
            print(entry["path"])

    if not saved:
        raise MiniMaxError("All images failed; see the errors above.", EXIT_ERROR)
    return EXIT_OK


def run_image(args: argparse.Namespace) -> int:
    config = resolve_config(args, require_key=not args.dry_run)
    payload = build_image_payload(args, editing=False)
    url = f"{config.base_url}/v1/images/generations"
    if args.dry_run:
        emit_dry_run("image", config, url, payload)
        return EXIT_OK
    resolve_out_dir(args)
    parsed, _, _ = api_request("POST", url, config.api_key, payload, timeout=620.0)
    return save_image_response(parsed, args, config, payload)


def run_edit(args: argparse.Namespace) -> int:
    config = resolve_config(args, require_key=not args.dry_run)
    payload = build_image_payload(args, editing=True)
    url = f"{config.base_url}/v1/images/edits"
    if args.dry_run:
        emit_dry_run("edit", config, url, payload)
        return EXIT_OK
    resolve_out_dir(args)
    parsed, _, _ = api_request("POST", url, config.api_key, payload, timeout=620.0)
    return save_image_response(parsed, args, config, payload)


def validate_poll_options(interval: float, timeout: float) -> None:
    if interval <= 0:
        raise MiniMaxError("--poll-interval must be greater than 0.", EXIT_USAGE)
    if timeout <= 0:
        raise MiniMaxError("--timeout must be greater than 0.", EXIT_USAGE)


def poll_video(
    config: Config, task_id: str, interval: float, timeout: float
) -> dict:
    validate_poll_options(interval, timeout)
    deadline = time.monotonic() + timeout
    started = time.monotonic()
    last_status = None
    quoted_id = urllib.parse.quote(task_id, safe="")
    url = f"{config.base_url}/v2/query/video_generation/{quoted_id}"

    while True:
        try:
            parsed, _, _ = api_request(
                "GET", url, config.api_key, timeout=60.0, retries=2
            )
            task = parsed.get("task", parsed) if isinstance(parsed, dict) else None
            if not isinstance(task, dict):
                raise MiniMaxError("Invalid response from the video query API.", EXIT_ERROR)
            status = task.get("status")
            if status != last_status:
                elapsed = int(time.monotonic() - started)
                log(f"[video] task {task_id}: {status or 'unknown'} ({elapsed}s)")
                last_status = status
            if status == "succeeded":
                return task
            if status in ("failed", "cancelled"):
                error = task.get("error") or {}
                code = error.get("code") if isinstance(error, dict) else None
                message = error.get("message") if isinstance(error, dict) else str(error)
                detail = " ".join(part for part in (str(code) if code else "", message or "") if part)
                raise MiniMaxError(
                    f"Video task {task_id} {status}: {detail or 'no error detail'}",
                    EXIT_TASK_FAILED,
                )
        except MiniMaxError as exc:
            if exc.exit_code in (EXIT_AUTH, EXIT_TASK_FAILED):
                raise
            if exc.http_status and exc.http_status < 500 and exc.http_status != 429:
                raise
            log(f"[video] query failed: {exc}")

        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise MiniMaxError(
                f"Timed out waiting for video task {task_id}.\n"
                "Resume with:\n"
                f'  python3 -I "{SCRIPT_PATH}" status {task_id} --wait --download',
                EXIT_TIMEOUT,
            )
        time.sleep(min(interval, remaining))


def save_video_result(
    task: dict,
    args: argparse.Namespace,
    config: Config,
    payload: Optional[dict],
    task_id: str,
) -> int:
    content = task.get("content") or {}
    url = content.get("url") if isinstance(content, dict) else None
    if not url:
        raise MiniMaxError(
            f"Video task {task_id} succeeded but returned no content.url.", EXIT_ERROR
        )

    out_dir = resolve_out_dir(args)
    prompt = payload.get("prompt", "") if payload else ""
    slug = slugify(prompt or "video", getattr(args, "slug", None))
    stem = f"minimax-{timestamp()}-{slug}"
    path = reserve_path(out_dir, stem, video_extension(url))
    try:
        size = download_file(url, path)
    except MiniMaxError:
        path.unlink(missing_ok=True)
        raise

    saved = [{"path": str(path.resolve()), "bytes": size, "url": url}]
    result = {
        "ok": True,
        "kind": "video",
        "task_id": task_id,
        "status": task.get("status", "succeeded"),
        "model": task.get("model") or (payload or {}).get("model"),
        "base_url": config.base_url,
        "saved": saved,
        "task": {
            key: task.get(key)
            for key in ("resolution", "duration", "ratio", "usage")
            if task.get(key) is not None
        },
    }
    if getattr(args, "json", False):
        emit_json(result)
    else:
        print(saved[0]["path"])
    return EXIT_OK


def run_video(args: argparse.Namespace) -> int:
    config = resolve_config(args, require_key=not args.dry_run)
    payload = build_video_payload(args, config.base_url)
    url = f"{config.base_url}/v2/video_generation"
    if args.dry_run:
        emit_dry_run("video", config, url, payload)
        return EXIT_OK
    if not args.no_wait:
        validate_poll_options(args.poll_interval, args.timeout)
        resolve_out_dir(args)

    parsed, _, _ = api_request("POST", url, config.api_key, payload, timeout=60.0)
    task_id = parsed.get("task_id") if isinstance(parsed, dict) else None
    if not task_id:
        raise MiniMaxError("The video API did not return a task_id.", EXIT_ERROR)
    log(f"[video] created task {task_id}")

    if args.no_wait:
        result = {
            "ok": True,
            "kind": "video",
            "task_id": task_id,
            "status": "queued",
            "model": payload.get("model"),
            "base_url": config.base_url,
        }
        if args.json:
            emit_json(result)
        else:
            print(task_id)
        return EXIT_OK

    task = poll_video(config, task_id, args.poll_interval, args.timeout)
    return save_video_result(task, args, config, payload, task_id)


def run_status(args: argparse.Namespace) -> int:
    config = resolve_config(args, require_key=True)
    task_id = args.task_id
    quoted_id = urllib.parse.quote(task_id, safe="")
    url = f"{config.base_url}/v2/query/video_generation/{quoted_id}"

    if args.download:
        resolve_out_dir(args)
    if args.wait or args.download:
        task = poll_video(config, task_id, args.poll_interval, args.timeout)
    else:
        parsed, _, _ = api_request("GET", url, config.api_key, timeout=60.0, retries=2)
        task = parsed.get("task", parsed) if isinstance(parsed, dict) else None
        if not isinstance(task, dict):
            raise MiniMaxError("Invalid response from the video query API.", EXIT_ERROR)

    status = task.get("status")
    if status in ("failed", "cancelled"):
        error = task.get("error") or {}
        code = error.get("code") if isinstance(error, dict) else None
        message = error.get("message") if isinstance(error, dict) else str(error)
        detail = " ".join(part for part in (str(code) if code else "", message or "") if part)
        raise MiniMaxError(
            f"Video task {task_id} {status}: {detail or 'no error detail'}",
            EXIT_TASK_FAILED,
        )

    content = task.get("content") or {}
    content_url = content.get("url") if isinstance(content, dict) else None

    if args.download and status == "succeeded":
        return save_video_result(task, args, config, None, task_id)

    result = {
        "ok": status == "succeeded",
        "kind": "video",
        "task_id": task_id,
        "status": status,
        "model": task.get("model"),
        "base_url": config.base_url,
        "url": content_url,
        "task": {
            key: task.get(key)
            for key in ("resolution", "duration", "ratio", "usage")
            if task.get(key) is not None
        },
    }
    if args.json:
        emit_json(result)
    else:
        print(f"status={status}")
        if content_url:
            print(f"url={content_url}")
    return EXIT_OK


def run_set_key(args: argparse.Namespace) -> int:
    raw_config = getattr(args, "config_file", None)
    config_path = Path(raw_config).expanduser() if raw_config else DEFAULT_CONFIG_PATH
    existing = read_env_file(config_path)

    if getattr(args, "use_anthropic_token", False):
        anthropic_base = os.environ.get("ANTHROPIC_BASE_URL")
        is_minimax, suggested_base = detect_minimax_anthropic_base(anthropic_base)
        token = (os.environ.get("ANTHROPIC_AUTH_TOKEN") or "").strip()
        if not is_minimax:
            raise MiniMaxError(
                "ANTHROPIC_BASE_URL is not a MiniMax endpoint; "
                "ANTHROPIC_AUTH_TOKEN cannot be used as the MiniMax key.",
                EXIT_USAGE,
            )
        if not token or re.search(r"\s", token):
            raise MiniMaxError(
                "ANTHROPIC_AUTH_TOKEN is not set or contains whitespace.",
                EXIT_USAGE,
            )
        if existing.get("MINIMAX_API_KEY") and existing["MINIMAX_API_KEY"] != token:
            log("Replacing the existing MINIMAX_API_KEY with ANTHROPIC_AUTH_TOKEN.")
        values = dict(existing)
        values["MINIMAX_API_KEY"] = token
        if getattr(args, "base_url", None):
            values["MINIMAX_BASE_URL"] = normalize_base_url(args.base_url)
        elif suggested_base:
            values["MINIMAX_BASE_URL"] = suggested_base
        write_env_file(config_path, values)
        result = {
            "ok": True,
            "key_source": "file",
            "base_url": values.get("MINIMAX_BASE_URL") or DEFAULT_BASE_URL,
            "config_path": str(config_path),
        }
        if getattr(args, "json", False):
            emit_json(result)
        else:
            print(
                "Saved ANTHROPIC_AUTH_TOKEN as MINIMAX_API_KEY in "
                f"{config_path} (mode 600)."
            )
            print(f"Base URL: {result['base_url']}")
            print("Remove it later with: set-key --remove-anthropic-token")
        return EXIT_OK

    if getattr(args, "remove_anthropic_token", False):
        current_token = (os.environ.get("ANTHROPIC_AUTH_TOKEN") or "").strip()
        existing_key = existing.get("MINIMAX_API_KEY")
        if not existing_key:
            if getattr(args, "json", False):
                emit_json(
                    {
                        "ok": True,
                        "removed": False,
                        "key_source": "missing",
                        "config_path": str(config_path),
                    }
                )
            else:
                print("No MiniMax API key is configured.")
            return EXIT_OK
        if not current_token or existing_key != current_token:
            raise MiniMaxError(
                "The configured MINIMAX_API_KEY does not match the current "
                "ANTHROPIC_AUTH_TOKEN; refusing to remove it. Use set-key to replace "
                "it, or edit the config file.",
                EXIT_USAGE,
            )
        values = dict(existing)
        values.pop("MINIMAX_API_KEY", None)
        write_env_file(config_path, values)
        if getattr(args, "json", False):
            emit_json(
                {
                    "ok": True,
                    "removed": True,
                    "key_source": "missing",
                    "config_path": str(config_path),
                }
            )
        else:
            print(f"Removed the ANTHROPIC_AUTH_TOKEN-derived key from {config_path}.")
            print("No MiniMax API key is configured now.")
        return EXIT_OK

    if sys.stdin.isatty():
        api_key = getpass.getpass("MiniMax API key: ")
    else:
        api_key = sys.stdin.readline()
    api_key = api_key.strip()
    if len(api_key) >= 2 and api_key[0] == api_key[-1] and api_key[0] in ("'", '"'):
        api_key = api_key[1:-1]

    if not api_key:
        raise MiniMaxError("No API key provided.", EXIT_USAGE)
    if len(api_key) < 8 or len(api_key) > 4096 or re.search(r"\s", api_key):
        raise MiniMaxError("That does not look like a valid MiniMax API key.", EXIT_USAGE)

    values = dict(existing)
    values["MINIMAX_API_KEY"] = api_key
    if getattr(args, "base_url", None):
        values["MINIMAX_BASE_URL"] = normalize_base_url(args.base_url)
    elif existing.get("MINIMAX_BASE_URL"):
        values["MINIMAX_BASE_URL"] = normalize_base_url(existing["MINIMAX_BASE_URL"])
    write_env_file(config_path, values)

    if getattr(args, "json", False):
        emit_json(
            {
                "ok": True,
                "key_source": "file",
                "config_path": str(config_path),
                "base_url": values.get("MINIMAX_BASE_URL") or DEFAULT_BASE_URL,
            }
        )
    else:
        print(f"Saved MiniMax API key to {config_path} (mode 600).")
        if values.get("MINIMAX_BASE_URL"):
            print(f"Base URL: {values['MINIMAX_BASE_URL']}")
    return EXIT_OK


def run_config(args: argparse.Namespace) -> int:
    config = resolve_config(args, require_key=False)
    info = {
        "has_key": config.api_key is not None,
        "key_source": config.key_source,
        "base_url": config.base_url,
        "config_path": str(config.config_path),
        "anthropic_base_url": config.anthropic_base_url,
        "anthropic_is_minimax": config.anthropic_is_minimax,
        "anthropic_token_available": config.anthropic_token_available,
        "suggested_base_url": config.suggested_base_url,
    }
    if getattr(args, "json", False):
        emit_json(info)
    else:
        print(f"config file: {info['config_path']}")
        if info["has_key"]:
            print(f"api key: configured ({info['key_source']})")
        else:
            print("api key: missing")
        print(f"base url: {info['base_url']}")
        if info["anthropic_base_url"]:
            print(f"anthropic base url: {info['anthropic_base_url']}")
            print(
                "anthropic endpoint is minimax: "
                + ("yes" if info["anthropic_is_minimax"] else "no")
            )
            print(
                "anthropic auth token available: "
                + ("yes" if info["anthropic_token_available"] else "no")
            )

    if not info["has_key"]:
        log(setup_hint())
        if config.anthropic_token_available:
            log(anthropic_token_hint())
        return EXIT_AUTH
    return EXIT_OK


# ---------------------------------------------------------------------------
# Argument parsing
# ---------------------------------------------------------------------------


def add_common_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--json", action="store_true", help="Print machine-readable JSON.")
    parser.add_argument(
        "--base-url",
        help="API base URL or region alias: cn (default) / io / full URL.",
    )
    parser.add_argument(
        "--config-file",
        help="Override the config file path (default ~/.claude/minimax/.env).",
    )


def add_image_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--prompt", required=True, help="Text prompt / edit instruction.")
    parser.add_argument(
        "--model",
        default="MiniMax-H3-Image",
        choices=IMAGE_MODELS,
        help="Image model (default MiniMax-H3-Image).",
    )
    parser.add_argument("--n", type=int, default=1, help="Number of images, 1-10 (default 1).")
    parser.add_argument("--size", help="Explicit WIDTHxHEIGHT (cannot combine with --area/--aspect-ratio).")
    parser.add_argument("--aspect-ratio", help="Aspect ratio such as 16:9, or auto.")
    parser.add_argument("--area", choices=AREAS, help="Output area tier (default 2K).")
    parser.add_argument(
        "--output-format",
        default="jpeg",
        choices=OUTPUT_FORMATS,
        help="Output image format (default jpeg).",
    )
    parser.add_argument("--compression", type=int, help="jpeg/webp compression 0-100.")
    parser.add_argument(
        "--no-prompt-enhance",
        action="store_true",
        help="Disable prompt enhancement (requires --size or a fixed --aspect-ratio).",
    )
    parser.add_argument(
        "--response-format",
        default="url",
        choices=("url", "b64_json"),
        help="Download URLs or base64 payloads (default url).",
    )
    parser.add_argument("--watermark", action="store_true", help="Add an AIGC watermark.")
    parser.add_argument("--out-dir", help="Output directory (default: current working directory).")
    parser.add_argument("--slug", help="Filename slug (default: derived from the prompt).")
    parser.add_argument("--dry-run", action="store_true", help="Validate and print the request only.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="minimax_media.py",
        description="Generate MiniMax H3 images and videos, saving results locally.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    image = subparsers.add_parser("image", help="Text-to-image generation.")
    add_common_arguments(image)
    add_image_arguments(image)

    edit = subparsers.add_parser("edit", help="Edit an image with 1-16 references.")
    add_common_arguments(edit)
    add_image_arguments(edit)
    edit.add_argument(
        "--image",
        action="append",
        required=True,
        metavar="PATH_OR_URL",
        help="Reference image path/URL (repeat 1-16 times).",
    )

    video = subparsers.add_parser("video", help="Text/image/reference-to-video generation.")
    add_common_arguments(video)
    video.add_argument("--prompt", required=True, help="Video prompt.")
    video.add_argument(
        "--model",
        default="MiniMax-H3",
        choices=VIDEO_MODELS,
        help="Video model (default MiniMax-H3).",
    )
    video.add_argument(
        "--resolution",
        default="768P",
        choices=RESOLUTIONS,
        help="Output resolution (default 768P).",
    )
    video.add_argument("--duration", type=int, default=5, help="Duration in seconds (default 5).")
    video.add_argument("--ratio", choices=RATIOS, help="Aspect ratio (default 16:9 for text-to-video).")
    video.add_argument("--first-frame", help="Local image/URL used as the first frame.")
    video.add_argument("--last-frame", help="Local image/URL used as the last frame.")
    video.add_argument(
        "--reference-image",
        action="append",
        default=[],
        metavar="PATH_OR_URL",
        help="Reference image (repeat up to 9 times).",
    )
    video.add_argument(
        "--reference-video",
        action="append",
        default=[],
        metavar="PATH_OR_URL",
        help="Reference video (repeat up to 3 times).",
    )
    video.add_argument(
        "--reference-audio",
        action="append",
        default=[],
        metavar="PATH_OR_URL",
        help="Reference audio (repeat up to 3 times).",
    )
    video.add_argument("--no-audio", action="store_true", help="Generate a silent video.")
    video.add_argument("--watermark", action="store_true", help="Add an AIGC watermark.")
    video.add_argument(
        "--prompt-expansion",
        choices=("disabled", "balanced", "quality"),
        help="Prompt expansion mode (MiniMax-H3-Max only).",
    )
    video.add_argument("--no-wait", action="store_true", help="Only create the task; print its task_id.")
    video.add_argument("--poll-interval", type=float, default=5.0, help="Polling interval seconds (default 5).")
    video.add_argument("--timeout", type=float, default=1800.0, help="Total wait seconds (default 1800).")
    video.add_argument("--out-dir", help="Output directory (default: current working directory).")
    video.add_argument("--slug", help="Filename slug (default: derived from the prompt).")
    video.add_argument("--dry-run", action="store_true", help="Validate and print the request only.")

    status = subparsers.add_parser("status", help="Query or resume a video task.")
    add_common_arguments(status)
    status.add_argument("task_id", help="Video task_id returned by `video`.")
    status.add_argument("--wait", action="store_true", help="Poll until the task finishes.")
    status.add_argument("--download", action="store_true", help="Wait and download the finished video.")
    status.add_argument("--poll-interval", type=float, default=5.0, help="Polling interval seconds (default 5).")
    status.add_argument("--timeout", type=float, default=1800.0, help="Total wait seconds (default 1800).")
    status.add_argument("--out-dir", help="Output directory (default: current working directory).")
    status.add_argument("--slug", help="Filename slug when downloading.")

    set_key = subparsers.add_parser(
        "set-key",
        help="Save the API key to the config file, or copy ANTHROPIC_AUTH_TOKEN.",
    )
    add_common_arguments(set_key)
    key_mode = set_key.add_mutually_exclusive_group()
    key_mode.add_argument(
        "--use-anthropic-token",
        action="store_true",
        help=(
            "Copy ANTHROPIC_AUTH_TOKEN into the config as MINIMAX_API_KEY "
            "when ANTHROPIC_BASE_URL is a MiniMax endpoint."
        ),
    )
    key_mode.add_argument(
        "--remove-anthropic-token",
        action="store_true",
        help=(
            "Remove the configured MINIMAX_API_KEY if it matches the current "
            "ANTHROPIC_AUTH_TOKEN."
        ),
    )

    config = subparsers.add_parser("config", help="Show the resolved config (never the key).")
    add_common_arguments(config)

    return parser


def main(argv: Optional[list] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "image":
            return run_image(args)
        if args.command == "edit":
            return run_edit(args)
        if args.command == "video":
            return run_video(args)
        if args.command == "status":
            return run_status(args)
        if args.command == "set-key":
            return run_set_key(args)
        if args.command == "config":
            return run_config(args)
        parser.error("Unknown command.")
    except MiniMaxError as exc:
        log(f"Error: {exc}")
        return exc.exit_code
    except KeyboardInterrupt:
        log("Interrupted.")
        return 130
    except BrokenPipeError:
        return EXIT_ERROR
    except OSError as exc:
        log(f"Error: {exc}")
        return EXIT_ERROR
    return EXIT_USAGE


if __name__ == "__main__":
    sys.exit(main())
