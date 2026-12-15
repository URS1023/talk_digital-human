"""Owner-scoped local media. Network work is explicit and only performed on sync or inference."""

from __future__ import annotations

import hashlib
import json
import mimetypes
import os
import subprocess
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from threading import Lock, RLock

from PIL import Image
from sqlalchemy import or_, select, update
from sqlalchemy.exc import IntegrityError

from ..database.database import SessionLocal
from .client import SAFE_ID, DigitalHumanError, filter_library_items
from .models import DigitalHumanAsset, DigitalHumanAvatarSetting, LocalAvatar, LocalVoice
from .speech import EDGE_VOICES

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
_MODELS = {"avatars": LocalAvatar, "voices": LocalVoice}
_IMAGES = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".webp": "WEBP"}
_VIDEOS = {".mp4", ".mov"}
_AUDIO = {".wav", ".mp3", ".m4a", ".flac"}
_MIME_SUFFIX = {
    "image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp", "video/mp4": ".mp4",
    "video/quicktime": ".mov", "audio/wav": ".wav", "audio/x-wav": ".wav", "audio/mpeg": ".mp3",
    "audio/mp3": ".mp3", "audio/mp4": ".m4a", "audio/flac": ".flac",
}
# Prevent concurrent synthesis requests within this worker from pushing the same sample twice.
_SYNC_LOCK = RLock()
# Bound the lock pool even when a node advertises a large or ever-changing catalogue.
_PULL_LOCKS = tuple(Lock() for _ in range(32))


def library_root() -> Path:
    override = os.getenv("LANDPPT_DIGITAL_HUMAN_LIBRARY_DIR", "").strip()
    if override:
        return Path(override).resolve()
    return Path("data/digital_human/library").resolve()


def _path(relative: str) -> Path:
    root = library_root()
    path = (root / relative).resolve()
    if not path.is_relative_to(root):
        raise DigitalHumanError(404, "invalid_path", "素材文件不可用。")
    return path


def _missing():
    return DigitalHumanError(404, "avatar_item_missing", "找不到此工作区可用的形象或音色。")


def _name(value):
    name = str(value or "").strip()[:80]
    if not name:
        raise DigitalHumanError(422, "invalid_avatar_asset", "请输入素材名称。")
    return name


def _visible(db, kind, user_id, item_id=None, *, public_only=False):
    model = _MODELS[kind]
    scope = model.owner_user_id.is_(None)
    if not public_only:
        scope = or_(scope, model.owner_user_id == user_id)
    stmt = select(model).where(scope, model.deleted_at.is_(None))
    if item_id is not None:
        stmt = stmt.where(model.id == item_id)
    if kind == "avatars" and not public_only:
        hidden = select(DigitalHumanAvatarSetting.asset_id).where(
            DigitalHumanAvatarSetting.user_id == user_id, DigitalHumanAvatarSetting.deleted_at.is_not(None)
        )
        stmt = stmt.where(~model.id.in_(hidden))
    return db.scalars(stmt.order_by(model.created_at, model.id))


def _get(db, user_id, kind, item_id, *, public_only=False):
    row = _visible(db, kind, user_id, item_id, public_only=public_only).first()
    if row is None:
        raise _missing()
    return row


def _item(row, kind, prefs=None, *, public_only=False):
    api = "/api/digital-human/admin/library" if public_only else "/api/digital-human"
    result = {
        "id": row.id, "name": row.name, "media_type": row.media_type,
        "public": row.owner_user_id is None, "owned": row.owner_user_id is not None,
        "gender": row.gender, "description": row.description,
        "preview_url": f"{api}/{kind}/{row.id}/preview",
    }
    if kind == "avatars":
        result.update(default_voice_id=row.default_voice_id, green_screen=row.green_screen)
        if row.media_type == "video":
            result["video_url"] = f"{api}/{kind}/{row.id}/video"
        if prefs:
            result.update({k: v for k, v in prefs.items() if k in _AVATAR_FIELDS})
    else:
        result.update(tts_provider=row.tts_provider, duration_sec=row.duration_sec, language=row.language)
    return result


def list_items(user_id, kind, *, public_only=False):
    with SessionLocal() as db:
        prefs = {}
        if kind == "avatars" and not public_only:
            prefs = {p.asset_id: p.get_config() for p in db.scalars(
                select(DigitalHumanAvatarSetting).where(DigitalHumanAvatarSetting.user_id == user_id)
            )}
        items = [_item(row, kind, prefs.get(row.id), public_only=public_only)
                 for row in _visible(db, kind, user_id, public_only=public_only)]
        if kind == "avatars":
            visible = {v.id for v in _visible(db, "voices", user_id, public_only=public_only)} | set(EDGE_VOICES)
            for item in items:
                if item["default_voice_id"] not in visible:
                    item["default_voice_id"] = ""
        return items


def media_path(user_id, kind, item_id, media="preview", *, public_only=False):
    with SessionLocal() as db:
        row = _get(db, user_id, kind, item_id, public_only=public_only)
        if media == "video" and row.media_type != "video":
            raise DigitalHumanError(404, "avatar_video_missing", "这个数字人形象使用照片素材。")
        path = _path(row.file_path if media == "video" else row.preview_path)
    if not path.is_file():
        raise _missing()
    return path, mimetypes.guess_type(path.name)[0] or "application/octet-stream"


def _inspect(path: Path) -> tuple[str, Path, float]:
    """Validate the actual format. Capture a local poster frame for HTML image previews."""
    try:
        if path.suffix in _IMAGES:
            with Image.open(path) as image:
                if image.format != _IMAGES[path.suffix] or image.width * image.height > 40_000_000:
                    raise ValueError("unexpected format or dimensions")
                image.verify()
            return "image", path, 0.0
        video = path.suffix in _VIDEOS
        info = subprocess.run(
            ["ffprobe", "-v", "error", "-protocol_whitelist", "file,pipe", "-select_streams",
             "v:0" if video else "a:0", "-show_entries", "stream=codec_type:format=duration,format_name",
             "-of", "json", str(path)], check=True, timeout=15, capture_output=True,
        )
        probe = json.loads(info.stdout)
        fmt = probe["format"]
        expected = "mov" if video or path.suffix == ".m4a" else path.suffix[1:]
        if not probe.get("streams") or expected not in fmt.get("format_name", "").split(","):
            raise ValueError("unexpected container")
        duration = float(fmt["duration"])
        if not 0 < duration < 86400:
            raise ValueError("invalid duration")
        if not video:
            return "audio", path, duration
        poster = path.with_suffix(".jpg")
        subprocess.run(
            ["ffmpeg", "-nostdin", "-v", "error", "-protocol_whitelist", "file,pipe", "-i", str(path),
             "-frames:v", "1", "-vf", "scale='min(960,iw)':-2", str(poster)],
            check=True, timeout=25, capture_output=True,
        )
        if not poster.is_file():
            raise ValueError("empty video")
        return "video", poster, duration
    except FileNotFoundError as exc:
        raise DigitalHumanError(503, "media_tools_missing", "本机需要 FFmpeg 和 ffprobe 才能导入音视频。") from exc
    except (OSError, KeyError, ValueError, TypeError, Image.DecompressionBombError, subprocess.SubprocessError) as exc:
        raise DigitalHumanError(422, "invalid_media", "素材无法解码，请核对文件格式和内容。") from exc


def _node_hash(studio):
    return hashlib.sha256(studio.base_url.rstrip("/").encode()).hexdigest()


def store(*, user_id, kind, filename, raw, name, authorized, ref_text="", description="", gender="",
          default_voice_id="", green_screen=None, remote=None, node_hash=None):
    if not authorized:
        raise DigitalHumanError(422, "asset_permission_required", "请确认你有权使用该形象或声音。")
    clean = _name(name)
    suffix = Path(filename).suffix.lower()
    allowed = set(_IMAGES) | _VIDEOS if kind == "avatars" else _AUDIO
    if suffix not in allowed or (kind == "voices" and not remote and not ref_text.strip()):
        raise DigitalHumanError(422, "invalid_avatar_asset", "请选择受支持的素材格式，音色样本需填写录音原文。")
    if not raw or len(raw) > MAX_UPLOAD_BYTES:
        raise DigitalHumanError(413, "file_too_large", "素材不能为空且不得超过 20 MiB。")
    # Opaque storage names are independent of user input and original remote identifiers.
    path = _path(f"{kind}/{uuid.uuid4().hex}{suffix}")
    path.parent.mkdir(parents=True, exist_ok=True)
    metadata = remote or {}
    try:
        path.write_bytes(raw)
        media_type, preview, duration = _inspect(path)
        relative = path.relative_to(library_root()).as_posix()
        row = _MODELS[kind](
            id=metadata.get("id") or uuid.uuid4().hex, owner_user_id=user_id, name=clean,
            media_type=media_type, file_path=relative, preview_path=preview.relative_to(library_root()).as_posix(),
            gender=(gender or "").strip()[:10], description=(description or "").strip()[:240],
            remote_asset_id=metadata.get("id"), remote_node_hash=node_hash,
            remote_synced_hash=hashlib.sha256(raw).hexdigest() if remote else None,
        )
        with SessionLocal() as db:
            if kind == "avatars":
                if default_voice_id and default_voice_id not in EDGE_VOICES:
                    _get(db, user_id, "voices", default_voice_id, public_only=user_id is None)
                row.default_voice_id = default_voice_id
                row.green_screen = bool(green_screen) if green_screen is not None else "绿幕" in clean
            else:
                row.tts_provider = metadata.get("tts_provider") or "qwen3_tts_local"
                row.sample_audio_path = relative
                row.reference_text = ref_text.strip()[:1000]
                row.language = metadata.get("language") or ""
                row.duration_sec = duration
            db.add(row)
            db.flush()
            result = _item(row, kind, public_only=user_id is None)
            db.commit()
        return result
    except Exception:
        path.unlink(missing_ok=True)
        if suffix in _VIDEOS:
            path.with_suffix(".jpg").unlink(missing_ok=True)
        raise


_AVATAR_FIELDS = {"name", "green_screen", "gender", "description", "default_voice_id"}


def _preference(db, user_id, item_id):
    row = db.scalar(select(DigitalHumanAvatarSetting).filter_by(user_id=user_id, asset_id=item_id))
    if row is None:
        row = DigitalHumanAvatarSetting(user_id=user_id, asset_id=item_id)
        db.add(row)
    return row


def configure(user_id, kind, item_id, config, *, public_only=False):
    with SessionLocal() as db:
        row = _get(db, user_id, kind, item_id, public_only=public_only)
        fields = _AVATAR_FIELDS if kind == "avatars" else {"name", "description", "gender"}
        values = {k: v for k, v in config.items() if k in fields}
        if not values:
            raise DigitalHumanError(422, "empty_asset_patch", "请指定要修改的素材信息。")
        if "name" in values:
            values["name"] = _name(values["name"])
        if values.get("default_voice_id") and values["default_voice_id"] not in EDGE_VOICES:
            _get(db, user_id, "voices", values["default_voice_id"], public_only=public_only)
        if kind == "avatars" and row.owner_user_id is None and not public_only:
            # Users can customize shared presets without touching the site-wide originals.
            pref = _preference(db, user_id, item_id)
            values = {**pref.get_config(), **values}
            pref.config_json = json.dumps(values, ensure_ascii=False)
        elif row.owner_user_id is None and not public_only:
            raise _missing()
        else:
            if kind == "avatars" and not public_only:
                # Merge settings from an upload created before the local library migration.
                legacy = db.scalar(select(DigitalHumanAvatarSetting).filter_by(user_id=user_id, asset_id=item_id))
                if legacy:
                    values = {**{k: v for k, v in legacy.get_config().items() if k in fields}, **values}
                    db.delete(legacy)
            for key, value in values.items():
                setattr(row, key, value)
        result = _item(row, kind, values, public_only=public_only)
        db.commit()
        return result


def remove(user_id, kind, ids, *, public_only=False):
    unique = set(ids)
    with SessionLocal() as db:
        for key in unique:
            row = _get(db, user_id, kind, key, public_only=public_only)
            if row.owner_user_id is None and not public_only:
                if kind != "avatars":
                    raise _missing()
                _preference(db, user_id, key).deleted_at = time.time()
            else:
                row.deleted_at = time.time()
                if kind == "voices":
                    db.execute(update(LocalAvatar).where(LocalAvatar.default_voice_id == key).values(default_voice_id=""))
        db.commit()
    return len(unique)


@contextmanager
def online(client_type):
    """Fail quickly without probing the node on any local library operations."""
    try:
        with client_type() as studio:
            health = studio.get_json("health")
            if not isinstance(health, dict) or health.get("status") != "ok":
                raise DigitalHumanError(503, "avatar_unavailable", "算力节点离线")
            yield studio
    except DigitalHumanError as exc:
        if exc.status_code != 503:
            raise
        raise DigitalHumanError(
            503, "avatar_unavailable",
            "算力节点离线，不影响本地管理和样本试听。请稍后重试，或改用「轻量 2D 讲师 + 本地/在线音色」。",
        ) from None


def push(studio, user_id, kind, item_id):
    """Map a local ID to a node-specific ID without exposing other users' sample audio."""
    with _SYNC_LOCK, SessionLocal() as db:
        row = _get(db, user_id, kind, item_id)
        path = _path(row.file_path)
        if not path.is_file():
            raise _missing()
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        node = _node_hash(studio)
        if not (row.remote_asset_id and row.remote_synced_hash == digest and row.remote_node_hash == node):
            model = _MODELS[kind]
            reusable = select(model.remote_asset_id).where(
                model.owner_user_id == row.owner_user_id, model.media_type == row.media_type,
                model.deleted_at.is_(None), model.remote_node_hash == node, model.remote_synced_hash == digest,
                model.remote_asset_id.is_not(None),
            )
            if kind == "voices":
                reusable = reusable.where(
                    LocalVoice.reference_text == row.reference_text, LocalVoice.tts_provider == row.tts_provider
                )
            shared_id = db.scalar(reusable.limit(1))
            if shared_id:
                row.remote_asset_id = shared_id
                row.remote_synced_hash = digest
                row.remote_node_hash = node
                db.commit()
                return {**_item(row, kind), "id": shared_id}
            fields = {"name": row.name}
            if kind == "avatars":
                fields["animate_image"] = "false"
            else:
                if not row.reference_text:
                    raise DigitalHumanError(409, "voice_node_changed", "当前节点没有这个预置音色，请重新同步或选择其他音色。")
                fields.update(source_type="cloned", ref_text=row.reference_text)
            result = studio.request(
                f"{kind}/upload", "POST", data=fields, files={"file": (f"source{path.suffix}", raw)}
            ).json()
            remote_id = result.get("id") if isinstance(result, dict) else None
            if not isinstance(remote_id, str) or not SAFE_ID.fullmatch(remote_id):
                raise DigitalHumanError(502, "invalid_remote_asset", "算力节点未返回有效的素材编号。")
            row.remote_asset_id = remote_id
            row.remote_synced_hash = digest
            row.remote_node_hash = node
            db.commit()
        return {**_item(row, kind), "id": row.remote_asset_id}


def _download_one(studio, kind, meta, owner):
    remote_id = meta["id"]
    for key in ("name", "gender", "description", "ref_text", "default_voice_id", "language", "media_type"):
        if meta.get(key) is not None and not isinstance(meta[key], str):
            raise ValueError("invalid media metadata")
    endpoint = "audio" if kind == "voices" else ("video" if meta.get("media_type") == "video" else "preview")
    response = studio.request(f"{kind}/{remote_id}/{endpoint}")
    mime = response.headers.get("content-type", "").split(";")[0].strip().lower()
    suffix = _MIME_SUFFIX.get(mime)
    if not suffix:
        suffix = {"audio": ".wav", "video": ".mp4", "preview": ".png"}[endpoint]
    default_voice = meta.get("default_voice_id") or ""
    if default_voice and default_voice not in EDGE_VOICES:
        with SessionLocal() as db:
            if _visible(db, "voices", owner, default_voice, public_only=owner is None).first() is None:
                default_voice = ""
    store(user_id=owner, kind=kind, filename=f"source{suffix}", raw=response.content,
          name=meta.get("name") or remote_id, authorized=True, gender=meta.get("gender") or "",
          description=meta.get("description") or "", ref_text=meta.get("ref_text") or "",
          default_voice_id=default_voice, green_screen=meta.get("green_screen"),
          remote=meta, node_hash=_node_hash(studio))


def _pull_one(studio, kind, meta, owner):
    """Serialize imports of the same local ID without blocking local edits or inference."""
    remote_id = meta["id"]
    model = _MODELS[kind]
    with _PULL_LOCKS[hash((kind, remote_id)) % len(_PULL_LOCKS)]:
        with SessionLocal() as db:
            if db.get(model, remote_id) is not None:
                # Keep local edits and tombstones, even when the source node changes.
                return "skipped"
            if owner is None:
                legacy = select(DigitalHumanAsset.id).filter_by(kind=kind, asset_id=remote_id)
                private = select(model.id).where(
                    model.owner_user_id.is_not(None), model.remote_asset_id == remote_id,
                    model.remote_node_hash == _node_hash(studio),
                )
                if db.scalar(legacy.limit(1)) is not None or db.scalar(private.limit(1)) is not None:
                    return "skipped"
        try:
            _download_one(studio, kind, meta, owner)
        except IntegrityError:
            # Another application worker may have committed while we were downloading.
            # store() has already removed only this attempt's temporary media files.
            with SessionLocal() as db:
                if db.get(model, remote_id) is not None:
                    return "skipped"
            raise
        except (DigitalHumanError, OSError, ValueError):
            return "failed"
        return "imported"


def pull(studio, user_id, *, include_public):
    """Cache remote presets and legacy personal uploads, never another user's private media."""
    counts = {"imported": 0, "skipped": 0, "failed": 0}
    for kind in ("voices", "avatars"):
        with SessionLocal() as db:
            owned = set(db.scalars(select(DigitalHumanAsset.asset_id).filter_by(user_id=user_id, kind=kind)))
        for meta in filter_library_items(studio, kind, owned):
            remote_id = meta.get("id")
            if not isinstance(remote_id, str) or not SAFE_ID.fullmatch(remote_id) or remote_id in EDGE_VOICES:
                counts["failed"] += 1
                continue
            owner = user_id if remote_id in owned else None
            if owner is None and not include_public:
                counts["skipped"] += 1
                continue
            counts[_pull_one(studio, kind, meta, owner)] += 1
    return counts
