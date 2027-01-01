"""Bound comment embed images without changing the source feed."""
import io
from urllib.parse import urlsplit

import requests
from PIL import Image, ImageSequence

MAX_SIZE = (180, 180)
MAX_BYTES = 10 * 1024 * 1024


def prepare_comment_image(payload):
    """Return attachment bytes, or None to retain the original image URL."""
    for embed in payload.get("embeds", []):
        image = embed.get("image", {})
        url = image.get("url", "")
        if urlsplit(url).scheme not in ("http", "https"):
            continue
        try:
            with requests.get(url, stream=True, timeout=(5, 15)) as response:
                response.raise_for_status()
                raw = bytearray()
                for chunk in response.iter_content(65536):
                    raw.extend(chunk)
                    if len(raw) > MAX_BYTES:
                        raise ValueError("comment image exceeds download limit")
            with Image.open(io.BytesIO(raw)) as source:
                if source.width <= MAX_SIZE[0] and source.height <= MAX_SIZE[1]:
                    return None
                frames, durations = [], []
                for frame in ImageSequence.Iterator(source):
                    if len(frames) >= 300:
                        raise ValueError("too many animation frames")
                    resized = frame.convert("RGBA")
                    resized.thumbnail(MAX_SIZE, Image.Resampling.LANCZOS)
                    frames.append(resized)
                    durations.append(frame.info.get("duration", 100))
                output = io.BytesIO()
                options = {}
                if len(frames) > 1:
                    options = dict(save_all=True, append_images=frames[1:],
                                   duration=durations, loop=source.info.get("loop", 0))
                frames[0].save(output, format="WEBP", lossless=True, **options)
            data = output.getvalue()
            if len(data) > MAX_BYTES:
                raise ValueError("resized attachment exceeds size limit")
            image["url"] = "attachment://comment-image.webp"
            payload["attachments"] = [{"id": 0, "filename": "comment-image.webp"}]
            return data
        except Exception as exc:
            print(f"Comment image resize skipped: {type(exc).__name__}")
            return None
    return None
