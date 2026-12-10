"""Build and verify the mandatory external video pack (client-videos-24.zip).

Uses 7.x PC StreamingAssets/Video (*.usm) for 91 CGs + BH2018-Supplements.zip
(videos/*.mp4) for the 14 older CGs absent from 7.x PC, transcoded with Base ffmpeg.
"""
import json
import subprocess
from pathlib import Path
from zipfile import ZipFile, ZIP_STORED

import hashlib
from .validation import OBB, OBB_PACK, VIDEO, hash_file, verify_video

SRC_ROOT = Path(__file__).resolve().parents[1]


def inventory():
    data = json.loads((SRC_ROOT / "rules/video-inventory.json").read_text(encoding="utf-8"))
    return data["videos"], set(data["required_audio"])


def _verify_mp4_with_ffmpeg(ffmpeg_exe: Path, mp4_path: Path, *, require_audio: bool = False) -> bool:
    size = mp4_path.stat().st_size
    if size < 1024:
        raise ValueError(f"视频文件过小或为空：{mp4_path.name} ({size} bytes)")
    seen = set()
    moov_bytes = b""
    with mp4_path.open("rb") as f:
        pos = 0
        while pos + 8 <= size:
            f.seek(pos)
            hdr = f.read(8)
            if len(hdr) < 8:
                break
            box_size = int.from_bytes(hdr[:4], "big")
            box_type = hdr[4:8]
            seen.add(box_type)
            if box_size == 1:
                ext = f.read(8)
                if len(ext) < 8:
                    break
                box_size = int.from_bytes(ext, "big")
            elif box_size == 0:
                box_size = size - pos
            if box_size < 8:
                raise ValueError(f"视频 MP4 结构损坏：{mp4_path.name}")
            if box_type == b"moov" and box_size <= 8 * 1024 * 1024:
                f.seek(pos)
                moov_bytes = f.read(box_size)
            pos += box_size
    if not {b"ftyp", b"moov", b"mdat"}.issubset(seen):
        raise ValueError(f"视频 MP4 缺少关键容器头：{mp4_path.name} (found={sorted(seen)})")
    has_video = b"vide" in moov_bytes
    has_audio = b"soun" in moov_bytes
    if not has_video:
        raise ValueError(f"视频 MP4 缺少视频轨 (vide)：{mp4_path.name}")
    if require_audio and not has_audio:
        raise ValueError(f"必需有声 CG 缺少音轨 (soun)：{mp4_path.name}")
    return has_audio


def build_media(out: Path, resources7x: Path, supplements_bundle, ffmpeg_exe: Path, sea_xapk: Path = None, progress=None):
    names, required_audio = inventory()
    video_dir = Path(resources7x) / "Video"
    if not video_dir.is_dir():
        raise FileNotFoundError(f"7.x PC 资源目录缺少 Video 文件夹：{video_dir}")
    staging = out / "_intermediate" / "media"
    staging.mkdir(parents=True, exist_ok=True)
    refs = []
    total = len(names)
    for idx, name in enumerate(names, 1):
        target = staging / (name + ".mp4")
        supp_rel = f"videos/{name}.mp4"
        mode = None
        src_desc = None
        if supplements_bundle.exists(supp_rel):
            target.write_bytes(supplements_bundle.read_bytes(supp_rel))
            mode = "supplements"
            src_desc = supp_rel
        else:
            candidates = [video_dir / (name + ".usm")]
            if not candidates[0].is_file():
                candidates = [video_dir / f"{name}_{i}.usm" for i in (1, 2, 3)]
                if name[-2:] in ("_1", "_2", "_3"):
                    candidates.append(video_dir / (name[:-2] + ".usm"))
            candidates = [p for p in candidates if p.is_file()]
            if len(candidates) > 1:
                raise ValueError(f"7.x Video 目录存在多个同名候选：{name}")
            if not candidates:
                raise FileNotFoundError(f"缺少视频源（7.x PC 与补充包均未找到）：{name}")
            source = candidates[0]
            cmd = [
                str(ffmpeg_exe), "-nostdin", "-v", "error", "-xerror", "-y",
                "-i", str(source),
                "-map", "0:v:0", "-map", "0:a:0?",
                "-c:v", "copy",
                "-c:a", "aac", "-b:a", "192k",
                "-sn", "-dn", "-movflags", "+faststart",
                str(target),
            ]
            subprocess.run(cmd, check=True)
            mode = "usm"
            src_desc = str(source)
        need_audio = name in required_audio
        has_audio = _verify_mp4_with_ffmpeg(ffmpeg_exe, target, require_audio=need_audio)
        refs.append({"name": name, "mode": mode, "source": src_desc, "bytes": target.stat().st_size, "sha256": hash_file(target), "audio_required": need_audio, "has_audio_track": has_audio})
        if progress and (idx == 1 or idx % 10 == 0 or idx == total):
            progress(f"视频资源处理中 ({idx}/{total})：{name}")
    (staging / "Version.txt").write_text(
        "".join("Video/" + n + ".mp4\t1\n" for n in names),
        encoding="utf-8",
        newline="\n",
    )
    entries = []
    video_zip = out / "client-videos-24.zip"
    with ZipFile(video_zip, "w", ZIP_STORED, allowZip64=True) as z:
        for p in sorted(staging.iterdir()):
            member = VIDEO + p.name
            z.write(p, member)
            entries.append({"path": member, "size": p.stat().st_size, "sha256": hash_file(p), "pack": "video"})
        if sea_xapk is not None:
            if progress:
                progress("正在写入主游戏数据包（OBB，约 1.3 GB）……")
            with ZipFile(sea_xapk) as outer, outer.open(OBB) as src, z.open(OBB_PACK, "w") as dst:
                h = hashlib.sha256()
                obb_size = 0
                while True:
                    chunk = src.read(4 * 1024 * 1024)
                    if not chunk:
                        break
                    dst.write(chunk)
                    h.update(chunk)
                    obb_size += len(chunk)
            entries.append({"path": OBB_PACK, "size": obb_size, "sha256": h.hexdigest(), "pack": "video"})
    manifest = out / "client-resources.json"
    manifest.write_text(json.dumps({"version": "bh2018-open-1", "entries": entries}, indent=2) + "\n", encoding="utf-8")
    verify_video(video_zip, manifest)
    return refs
