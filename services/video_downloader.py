import ipaddress
import os
import re
import shutil
import tempfile
import urllib.parse
from dataclasses import dataclass
from config import OUTPUT_DIR

MAX_TELEGRAM_VIDEO_BYTES = 49 * 1024 * 1024  # Telegram Bot API limiti ~50 MB

URL_REGEX = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)


@dataclass
class DownloadedVideo:
    file_path: str
    temp_dir: str
    title: str
    duration: int | None = None
    width: int | None = None
    height: int | None = None


def extract_valid_url(text: str) -> str | None:
    """Matndan xavfsiz HTTP/HTTPS video havolasini ajratib oladi."""
    if not text:
        return None
    match = URL_REGEX.search(text.strip())
    if not match:
        return None

    url = match.group(0).rstrip(".,);]")
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return None

    host = parsed.hostname.lower()
    if host in ("localhost", "127.0.0.1", "::1") or host.endswith(".local"):
        return None

    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            return None
    except ValueError:
        pass

    return url


def download_video_from_url(url: str) -> DownloadedVideo:
    """
    YouTube, Instagram, TikTok va boshqa platformalardan videoni (<= 49 MB MP4) yuklab oladi.
    Chaqrivchi tomon `temp_dir` ni ishlatib bo'lgach o'chirishi kerak.
    """
    import imageio_ffmpeg
    import yt_dlp

    temp_dir = tempfile.mkdtemp(prefix="dl_vid_", dir=str(OUTPUT_DIR))
    try:
        ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
        out_tmpl = os.path.join(temp_dir, "video.%(ext)s")

        ydl_opts = {
            "format": (
                "best[ext=mp4][filesize<=48M]/"
                "bestvideo[ext=mp4][height<=720][filesize<=40M]+bestaudio[ext=m4a][filesize<=8M]/"
                "best[ext=mp4][height<=720]/"
                "bestvideo[height<=720]+bestaudio/"
                "best[height<=720]/best"
            ),
            "merge_output_format": "mp4",
            "outtmpl": out_tmpl,
            "ffmpeg_location": ffmpeg_exe,
            "noplaylist": True,
            "quiet": True,
            "no_warnings": True,
            "geo_bypass": True,
            "socket_timeout": 20,
            "max_filesize": MAX_TELEGRAM_VIDEO_BYTES,
            "retries": 2,
            "http_headers": {
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/124.0.0.0 Safari/537.36"
                )
            },
        }

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            if info is None:
                raise ValueError("Video ma'lumotlarini olib bo'lmadi.")

            if "entries" in info and info["entries"]:
                info = next((e for e in info["entries"] if e), None)
                if info is None:
                    raise ValueError("Playlist ichidan video topilmadi.")

            downloaded_path = None
            requested = info.get("requested_downloads")
            if requested and isinstance(requested, list):
                for item in requested:
                    fp = item.get("filepath")
                    if fp and os.path.exists(fp):
                        downloaded_path = fp
                        break

            if not downloaded_path:
                prepared = ydl.prepare_filename(info)
                base, _ = os.path.splitext(prepared)
                for candidate in (f"{base}.mp4", prepared):
                    if os.path.exists(candidate):
                        downloaded_path = candidate
                        break

            if not downloaded_path:
                for fname in os.listdir(temp_dir):
                    fpath = os.path.join(temp_dir, fname)
                    if os.path.isfile(fpath) and not fname.endswith((".part", ".ytdl")):
                        downloaded_path = fpath
                        break

            if not downloaded_path or not os.path.exists(downloaded_path):
                raise FileNotFoundError("Yuklangan video fayli topilmadi.")

            size = os.path.getsize(downloaded_path)
            if size > MAX_TELEGRAM_VIDEO_BYTES:
                raise ValueError("FILE_TOO_LARGE")

            title = (info.get("title") or "Video").strip()[:120]
            duration = info.get("duration")
            duration_int = int(duration) if isinstance(duration, (int, float)) else None
            width = info.get("width") if isinstance(info.get("width"), int) else None
            height = info.get("height") if isinstance(info.get("height"), int) else None

            return DownloadedVideo(
                file_path=downloaded_path,
                temp_dir=temp_dir,
                title=title,
                duration=duration_int,
                width=width,
                height=height,
            )
    except Exception:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise
