#!/usr/bin/env python3
"""
agent-glasses: Single-shot motion contact sheets + full-resolution frame zoom for AI agents.
Zero third-party Python dependencies (Python 3.9+ stdlib + FFmpeg/ffprobe).
"""

from __future__ import annotations

import argparse
import json
import math
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
DEFAULT_OUT_DIRNAME = "_agent_glasses"


def _win_registry_path() -> str:
    if platform.system() != "Windows":
        return ""
    try:
        import winreg

        parts: list[str] = []
        for root, subkey in (
            (winreg.HKEY_CURRENT_USER, r"Environment"),
            (
                winreg.HKEY_LOCAL_MACHINE,
                r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment",
            ),
        ):
            try:
                with winreg.OpenKey(root, subkey) as key:
                    val, _ = winreg.QueryValueEx(key, "Path")
                    if val:
                        parts.append(os.path.expandvars(str(val)))
            except OSError:
                continue
        return os.pathsep.join(parts)
    except Exception:
        return ""


def find_executable(name: str, extra_candidates: list[str] | None = None) -> str | None:
    found = shutil.which(name)
    if found:
        return found

    reg_path = _win_registry_path()
    if reg_path:
        found = shutil.which(name, path=reg_path + os.pathsep + os.environ.get("PATH", ""))
        if found:
            return found

    if extra_candidates:
        for cand in extra_candidates:
            if Path(cand).is_file():
                return cand
    return None


def require_ffmpeg() -> tuple[str, str]:
    ffmpeg = find_executable("ffmpeg")
    ffprobe = find_executable("ffprobe")
    if not ffmpeg or not ffprobe:
        raise SystemExit(
            "Error: ffmpeg and ffprobe are required in PATH. "
            "Install FFmpeg (e.g. 'winget install Gyan.FFmpeg', 'brew install ffmpeg', or 'apt install ffmpeg')."
        )
    return ffmpeg, ffprobe


def find_blender(explicit: str | None = None) -> str:
    if explicit:
        if Path(explicit).is_file():
            return explicit
        raise SystemExit(f"Error: Blender executable not found at: {explicit}")

    candidates: list[str] = []
    if platform.system() == "Windows":
        candidates.extend(
            [
                r"C:\Program Files (x86)\Steam\steamapps\common\Blender\blender.exe",
                r"C:\Program Files\Blender Foundation\Blender 5.3\blender.exe",
                r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe",
                r"C:\Program Files\Blender Foundation\Blender 5.0\blender.exe",
                r"C:\Program Files\Blender Foundation\Blender 4.5\blender.exe",
                r"C:\Program Files\Blender Foundation\Blender 4.3\blender.exe",
            ]
        )
    elif platform.system() == "Darwin":
        candidates.append("/Applications/Blender.app/Contents/MacOS/Blender")

    exe = find_executable("blender", candidates)
    if not exe:
        raise SystemExit(
            "Error: Blender not found in PATH or standard install locations. "
            "Pass --blender /path/to/blender."
        )
    return exe


def find_font_for_drawtext() -> str | None:
    system = platform.system()
    if system == "Windows":
        candidates = [
            "C:/Windows/Fonts/consola.ttf",
            "C:/Windows/Fonts/arial.ttf",
            "C:/Windows/Fonts/segoeui.ttf",
        ]
    elif system == "Darwin":
        candidates = [
            "/System/Library/Fonts/Menlo.ttc",
            "/System/Library/Fonts/Helvetica.ttc",
        ]
    else:
        candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
            "/usr/share/fonts/truetype/freefont/FreeMono.ttf",
        ]
    for path in candidates:
        if Path(path).is_file():
            return path
    return None


def escape_ff_path(path: str) -> str:
    return path.replace("\\", "/").replace(":", r"\:").replace("'", r"\'")


def natural_sort_key(p: Path) -> list[Any]:
    return [int(tok) if tok.isdigit() else tok.lower() for tok in re.split(r"(\d+)", p.name)]


def probe_media(ffprobe: str, path: Path) -> dict[str, Any]:
    cmd = [
        ffprobe,
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
        "stream=width,height,r_frame_rate,avg_frame_rate,nb_frames,duration:format=duration",
        "-of",
        "json",
        str(path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        raise SystemExit(f"Error: ffprobe failed on '{path}':\n{res.stderr.strip()}")

    data = json.loads(res.stdout)
    streams = data.get("streams") or []
    if not streams:
        raise SystemExit(f"Error: no video stream found in '{path}'.")

    st = streams[0]
    width = int(st.get("width") or 0)
    height = int(st.get("height") or 0)
    if width <= 0 or height <= 0:
        raise SystemExit(f"Error: could not determine dimensions for '{path}'.")

    def parse_rate(rate_str: str | None) -> float:
        if not rate_str or rate_str == "0/0":
            return 0.0
        if "/" in rate_str:
            num, den = rate_str.split("/", 1)
            d = float(den)
            return float(num) / d if d > 0 else 0.0
        return float(rate_str)

    fps = parse_rate(st.get("avg_frame_rate")) or parse_rate(st.get("r_frame_rate")) or 30.0
    duration_raw = st.get("duration") or (data.get("format") or {}).get("duration")
    duration = float(duration_raw) if duration_raw not in (None, "N/A", "") else 0.0

    return {
        "width": width,
        "height": height,
        "fps": fps,
        "duration": duration,
    }


def choose_grid(
    width: int,
    height: int,
    max_tiles: int = 30,
    cols: int | None = None,
    rows: int | None = None,
    tile_width: int | None = None,
) -> dict[str, int]:
    ar = width / float(height)
    if cols is None and rows is None:
        if ar < 0.8:
            # Portrait (e.g. 9:16 Reels): 10x3 gives crisp landscape sheet (~2400x1278)
            cols = min(10, max(1, max_tiles))
            rows = max(1, math.ceil(max_tiles / cols))
            default_tw = 240
        elif ar > 1.25:
            # Landscape (e.g. 16:9): 6x5 gives crisp sheet (~1920x900)
            cols = min(6, max(1, max_tiles))
            rows = max(1, math.ceil(max_tiles / cols))
            default_tw = 320
        else:
            # Square-ish (1:1): 6x5 (~1800x1500)
            cols = min(6, max(1, max_tiles))
            rows = max(1, math.ceil(max_tiles / cols))
            default_tw = 300
    else:
        if cols is not None and rows is None:
            rows = max(1, math.ceil(max_tiles / cols))
        elif rows is not None and cols is None:
            cols = max(1, math.ceil(max_tiles / rows))
        default_tw = 240 if ar < 0.8 else (320 if ar > 1.25 else 300)

    assert cols is not None and rows is not None
    tw = tile_width if tile_width is not None else default_tw
    tw = max(64, (tw // 2) * 2)
    th = max(64, int(round(tw / ar / 2.0)) * 2)
    return {"cols": cols, "rows": rows, "tile_w": tw, "tile_h": th, "per_sheet": cols * rows}


def make_run_dir(out_arg: str | None, stem: str) -> Path:
    if out_arg:
        out_dir = Path(out_arg).resolve()
    else:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_stem = re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("_") or "clip"
        out_dir = (Path.cwd() / DEFAULT_OUT_DIRNAME / f"{safe_stem}_{stamp}").resolve()
    (out_dir / "frames").mkdir(parents=True, exist_ok=True)
    return out_dir


def stitch_sheets(
    ffmpeg: str,
    frame_records: list[dict[str, Any]],
    grid: dict[str, int],
    out_dir: Path,
    labels: bool = True,
) -> list[str]:
    if not frame_records:
        raise SystemExit("Error: zero frames were extracted.")

    per_sheet = grid["per_sheet"]
    cols = grid["cols"]
    tw = grid["tile_w"]
    th = grid["tile_h"]
    font_path = find_font_for_drawtext() if labels else None

    sheet_paths: list[str] = []
    total_sheets = math.ceil(len(frame_records) / per_sheet)

    for sheet_idx in range(total_sheets):
        chunk = frame_records[sheet_idx * per_sheet : (sheet_idx + 1) * per_sheet]
        chunk_cols = min(cols, len(chunk))
        chunk_rows = math.ceil(len(chunk) / chunk_cols)
        sheet_file = out_dir / f"sheet_{sheet_idx + 1:02d}.png"

        # Assign sheet numbers back onto records
        for rec in chunk:
            rec["sheet"] = sheet_idx + 1

        with tempfile.TemporaryDirectory(prefix="ag_sheet_") as tmp:
            tmp_path = Path(tmp)
            # Build per-tile labeled PNGs or single filtergraph via concat
            # Using individual inputs + xstack/tile? With drawtext per-frame timestamp,
            # labeling via concat + filter_complex is fastest and exact when timestamps are uniform,
            # OR we can pass exact per-frame text via drawtext textfile? Even simpler:
            # compute exact start_t and dt for uniform streams, or use concat with frame-accurate drawtext.
            concat_file = tmp_path / "list.txt"
            lines = ["ffconcat version 1.0"]
            for rec in chunk:
                p_str = str(Path(rec["path"]).resolve()).replace("\\", "/").replace("'", "'\\''")
                lines.append(f"file '{p_str}'")
                lines.append("duration 1")
            # Repeat last file per ffconcat spec so last frame is not dropped
            last_p = str(Path(chunk[-1]["path"]).resolve()).replace("\\", "/").replace("'", "'\\''")
            lines.append(f"file '{last_p}'")
            concat_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

            vf_parts = [
                f"scale={tw}:{th}:force_original_aspect_ratio=decrease",
                f"pad={tw}:{th}:(ow-iw)/2:(oh-ih)/2:color=#111111",
            ]

            if labels:
                start_tile = chunk[0]["tile"]
                start_ms = int(round(chunk[0]["time_s"] * 1000.0))
                if len(chunk) > 1:
                    dt_ms = (chunk[-1]["time_s"] - chunk[0]["time_s"]) * 1000.0 / (len(chunk) - 1)
                else:
                    dt_ms = 0.0
                font_opt = f"fontfile='{escape_ff_path(font_path)}':" if font_path else ""
                fontsize = max(14, min(22, int(tw * 0.075)))
                # Label format: "#01 2.00s"
                ms_expr = f"({start_ms}+n*{dt_ms:.3f})"
                sec_int = f"%{{eif\\:floor({ms_expr}/1000)\\:d}}"
                sec_frac = f"%{{eif\\:mod(floor({ms_expr}/10),100)\\:d\\:2}}"
                tile_expr = f"%{{eif\\:n+{start_tile}\\:d\\:2}}"
                label_txt = f"#{tile_expr} {sec_int}.{sec_frac}s"
                vf_parts.append(
                    f"drawtext={font_opt}text='{label_txt}':"
                    f"fontcolor=white:fontsize={fontsize}:"
                    f"box=1:boxcolor=black@0.72:boxborderw=4:x=6:y=6"
                )

            vf_parts.append(f"tile={chunk_cols}x{chunk_rows}:padding=4:margin=4:color=#1a1a1a")
            vf = ",".join(vf_parts)

            cmd = [
                ffmpeg,
                "-y",
                "-v",
                "error",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(concat_file),
                "-vf",
                vf,
                "-frames:v",
                "1",
                str(sheet_file),
            ]
            res = subprocess.run(cmd, capture_output=True, text=True, check=False)
            if res.returncode != 0:
                raise SystemExit(f"Error: FFmpeg sheet stitch failed:\n{res.stderr.strip()}")

        sheet_paths.append(str(sheet_file))

    return sheet_paths


def run_peek_video(
    ffmpeg: str,
    ffprobe: str,
    src: Path,
    args: argparse.Namespace,
) -> dict[str, Any]:
    meta = probe_media(ffprobe, src)
    total_dur = meta["duration"]
    src_fps = meta["fps"]

    start = max(0.0, float(args.start))
    if total_dur > 0 and start >= total_dur:
        raise SystemExit(f"Error: --start ({start}s) is beyond media duration ({total_dur:.2f}s).")

    remaining = max(0.05, total_dur - start) if total_dur > 0 else 0.0

    # Determine sampling window and FPS
    if args.frames is not None:
        target_frames = max(1, int(args.frames))
        duration = float(args.duration) if args.duration is not None else (remaining or 1.0)
        if total_dur > 0:
            duration = min(duration, remaining)
        eff_fps = target_frames / max(0.001, duration)
    elif args.fps is not None:
        eff_fps = max(0.1, float(args.fps))
        if args.duration is not None:
            duration = float(args.duration)
        else:
            # Smart default: 1.0s burst if clip is long, else full remaining clip
            duration = min(1.0, remaining) if remaining > 1.2 else (remaining or 1.0)
        if total_dur > 0:
            duration = min(duration, remaining)
        target_frames = max(1, int(round(duration * eff_fps)))
    else:
        # Neither --fps nor --frames specified:
        if args.duration is not None:
            duration = min(float(args.duration), remaining) if total_dur > 0 else float(args.duration)
        else:
            duration = remaining or 1.0
        if duration <= 1.2:
            eff_fps = min(30.0, src_fps)
            target_frames = max(1, int(round(duration * eff_fps)))
        else:
            target_frames = min(30, args.max_tiles)
            eff_fps = target_frames / max(0.001, duration)

    out_dir = make_run_dir(args.out, src.stem)
    frames_dir = out_dir / "frames"
    ext = "png" if args.format == "png" else "jpg"
    pattern = str(frames_dir / f"f%03d.{ext}")

    cmd = [ffmpeg, "-y", "-v", "error"]
    if start > 0:
        cmd.extend(["-ss", f"{start:.4f}"])
    cmd.extend(["-i", str(src)])
    if duration > 0:
        cmd.extend(["-t", f"{duration:.4f}"])
    cmd.extend(["-vf", f"fps={eff_fps:.6f}"])
    if args.frames is not None:
        cmd.extend(["-frames:v", str(target_frames)])
    if ext == "jpg":
        cmd.extend(["-q:v", "2"])
    cmd.append(pattern)

    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        raise SystemExit(f"Error: FFmpeg frame extraction failed:\n{res.stderr.strip()}")

    extracted = sorted(frames_dir.glob(f"f*.{ext}"), key=natural_sort_key)
    if not extracted:
        raise SystemExit("Error: FFmpeg extracted 0 frames. Check --start / --duration.")

    frame_records: list[dict[str, Any]] = []
    for i, fpath in enumerate(extracted):
        t_s = round(start + (i / eff_fps), 4)
        frame_records.append(
            {
                "tile": i + 1,
                "sheet": 1,
                "time_s": t_s,
                "path": str(fpath.resolve()),
            }
        )

    grid = choose_grid(
        meta["width"],
        meta["height"],
        max_tiles=args.max_tiles,
        cols=args.cols,
        rows=args.rows,
        tile_width=args.tile_width,
    )
    sheets = stitch_sheets(ffmpeg, frame_records, grid, out_dir, labels=not args.no_labels)

    manifest = {
        "source": str(src.resolve()),
        "source_type": "video",
        "width": meta["width"],
        "height": meta["height"],
        "source_fps": round(src_fps, 3),
        "source_duration_s": round(total_dur, 4),
        "window": {
            "start_s": round(start, 4),
            "duration_s": round(duration, 4),
            "effective_fps": round(eff_fps, 3),
            "frame_count": len(frame_records),
        },
        "grid": {
            "cols": grid["cols"],
            "rows": grid["rows"],
            "tile_w": grid["tile_w"],
            "tile_h": grid["tile_h"],
        },
        "out_dir": str(out_dir),
        "sheets": sheets,
        "frames": frame_records,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def run_peek_sequence(
    ffmpeg: str,
    ffprobe: str,
    src_dir: Path,
    args: argparse.Namespace,
) -> dict[str, Any]:
    imgs = sorted(
        [p for p in src_dir.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTS],
        key=natural_sort_key,
    )
    if not imgs:
        raise SystemExit(f"Error: no image files found in '{src_dir}'.")

    # Optionally subsample if --frames is given
    if args.frames is not None and args.frames < len(imgs):
        n = max(1, int(args.frames))
        if n == 1:
            selected = [imgs[0]]
        else:
            step = (len(imgs) - 1) / float(n - 1)
            selected = [imgs[int(round(i * step))] for i in range(n)]
    else:
        selected = imgs

    meta = probe_media(ffprobe, selected[0])
    out_dir = make_run_dir(args.out, src_dir.name)
    frames_dir = out_dir / "frames"
    seq_fps = float(args.fps) if args.fps else 30.0

    frame_records: list[dict[str, Any]] = []
    for i, img in enumerate(selected):
        dst = frames_dir / f"f{i + 1:03d}{img.suffix.lower()}"
        shutil.copy2(img, dst)
        frame_records.append(
            {
                "tile": i + 1,
                "sheet": 1,
                "time_s": round(i / seq_fps, 4),
                "source_file": img.name,
                "path": str(dst.resolve()),
            }
        )

    grid = choose_grid(
        meta["width"],
        meta["height"],
        max_tiles=args.max_tiles,
        cols=args.cols,
        rows=args.rows,
        tile_width=args.tile_width,
    )
    sheets = stitch_sheets(ffmpeg, frame_records, grid, out_dir, labels=not args.no_labels)

    manifest = {
        "source": str(src_dir.resolve()),
        "source_type": "sequence",
        "width": meta["width"],
        "height": meta["height"],
        "window": {
            "effective_fps": seq_fps,
            "frame_count": len(frame_records),
        },
        "grid": {
            "cols": grid["cols"],
            "rows": grid["rows"],
            "tile_w": grid["tile_w"],
            "tile_h": grid["tile_h"],
        },
        "out_dir": str(out_dir),
        "sheets": sheets,
        "frames": frame_records,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def cmd_peek(args: argparse.Namespace) -> None:
    ffmpeg, ffprobe = require_ffmpeg()
    src = Path(args.input)
    if not src.exists():
        raise SystemExit(f"Error: input not found: {src}")

    if src.is_dir():
        manifest = run_peek_sequence(ffmpeg, ffprobe, src, args)
    else:
        manifest = run_peek_video(ffmpeg, ffprobe, src, args)

    print(json.dumps(manifest, indent=2))


def cmd_zoom(args: argparse.Namespace) -> None:
    ffmpeg, ffprobe = require_ffmpeg()
    src = Path(args.input)
    if not src.is_file():
        raise SystemExit(f"Error: video file not found: {src}")

    meta = probe_media(ffprobe, src)
    if args.at is not None:
        t_s = max(0.0, float(args.at))
    elif args.frame is not None:
        t_s = max(0.0, float(args.frame) / meta["fps"])
    else:
        raise SystemExit("Error: pass either --at <seconds> or --frame <index>.")

    out_dir = Path(args.out).resolve() if args.out else (Path.cwd() / DEFAULT_OUT_DIRNAME / "zoom").resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    ext = "png" if args.format == "png" else "jpg"
    out_file = out_dir / f"{src.stem}_t{t_s:.3f}s.{ext}"

    cmd = [
        ffmpeg,
        "-y",
        "-v",
        "error",
        "-ss",
        f"{t_s:.4f}",
        "-i",
        str(src),
        "-frames:v",
        "1",
    ]
    if ext == "jpg":
        cmd.extend(["-q:v", "2"])
    cmd.append(str(out_file))

    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0 or not out_file.is_file():
        raise SystemExit(f"Error: zoom extraction failed:\n{res.stderr.strip()}")

    result = {
        "source": str(src.resolve()),
        "time_s": round(t_s, 4),
        "width": meta["width"],
        "height": meta["height"],
        "path": str(out_file.resolve()),
    }
    print(json.dumps(result, indent=2))


def cmd_blender(args: argparse.Namespace) -> None:
    ffmpeg, ffprobe = require_ffmpeg()
    blend = Path(args.blend)
    if not blend.is_file():
        raise SystemExit(f"Error: .blend file not found: {blend}")

    blender_exe = find_blender(args.blender)
    helper = Path(__file__).resolve().parent / "blender_capture.py"
    if not helper.is_file():
        raise SystemExit(f"Error: missing helper script: {helper}")

    out_dir = make_run_dir(args.out, blend.stem)
    raw_dir = out_dir / "_blender_raw"
    raw_dir.mkdir(parents=True, exist_ok=True)

    cmd = [
        blender_exe,
        "-b",
        str(blend.resolve()),
        "--python-exit-code",
        "1",
        "-P",
        str(helper),
        "--",
        "--out",
        str(raw_dir),
        "--engine",
        args.engine,
        "--res-scale",
        str(args.res_scale),
        "--step",
        str(args.step),
    ]
    if args.frame_start is not None:
        cmd.extend(["--frame-start", str(args.frame_start)])
    if args.frame_end is not None:
        cmd.extend(["--frame-end", str(args.frame_end)])
    if args.camera:
        cmd.extend(["--camera", args.camera])

    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        raise SystemExit(f"Error: Blender capture failed:\n{res.stderr.strip()}\n{res.stdout.strip()}")

    # Reuse sequence stitcher pointing into the same out_dir
    seq_args = argparse.Namespace(
        frames=args.frames,
        fps=args.fps,
        max_tiles=args.max_tiles,
        cols=args.cols,
        rows=args.rows,
        tile_width=args.tile_width,
        no_labels=args.no_labels,
        out=str(out_dir),
    )
    manifest = run_peek_sequence(ffmpeg, ffprobe, raw_dir, seq_args)
    shutil.rmtree(raw_dir, ignore_errors=True)
    manifest["source"] = str(blend.resolve())
    manifest["source_type"] = "blender"
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest, indent=2))


def cmd_web(args: argparse.Namespace) -> None:
    ffmpeg, ffprobe = require_ffmpeg()
    helper = Path(__file__).resolve().parent / "web_capture.py"
    if not helper.is_file():
        raise SystemExit(f"Error: missing helper script: {helper}")

    out_dir = make_run_dir(args.out, "web_capture")
    video_path = out_dir / "_web_capture.webm"

    cmd = [
        sys.executable,
        str(helper),
        args.target,
        "--out",
        str(video_path),
        "--duration",
        str(args.duration),
        "--viewport",
        args.viewport,
        "--wait-ms",
        str(args.wait_ms),
    ]
    if args.selector:
        cmd.extend(["--selector", args.selector])

    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        raise SystemExit(res.stderr.strip() or res.stdout.strip() or "Error: web capture failed.")

    peek_args = argparse.Namespace(
        start=0.0,
        duration=args.duration,
        fps=args.fps,
        frames=args.frames,
        max_tiles=args.max_tiles,
        cols=args.cols,
        rows=args.rows,
        tile_width=args.tile_width,
        format=args.format,
        no_labels=args.no_labels,
        out=str(out_dir),
    )
    manifest = run_peek_video(ffmpeg, ffprobe, video_path, peek_args)
    video_path.unlink(missing_ok=True)
    manifest["source"] = args.target
    manifest["source_type"] = "web"
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest, indent=2))


def cmd_clean(args: argparse.Namespace) -> None:
    target = Path(args.path).resolve() if args.path else (Path.cwd() / DEFAULT_OUT_DIRNAME).resolve()
    if target.name != DEFAULT_OUT_DIRNAME:
        raise SystemExit(
            f"Refusing to delete '{target}': safety check only allows deleting '{DEFAULT_OUT_DIRNAME}' directories."
        )
    if target.exists():
        shutil.rmtree(target)
        print(json.dumps({"cleaned": str(target), "removed": True}))
    else:
        print(json.dumps({"cleaned": str(target), "removed": False}))


def cmd_view(args: argparse.Namespace) -> None:
    script_dir = str(Path(__file__).resolve().parent)
    if script_dir not in sys.path:
        sys.path.insert(0, script_dir)
    import viewer

    base_dir = Path(args.dir).resolve() if args.dir else (Path.cwd() / DEFAULT_OUT_DIRNAME).resolve()
    viewer.serve_forever(base_dir, host=args.host, port=args.port, open_browser=not args.no_open)


def add_sheet_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--max-tiles", type=int, default=30, help="Max tiles per contact sheet (default: 30)")
    p.add_argument("--cols", type=int, default=None, help="Override grid columns")
    p.add_argument("--rows", type=int, default=None, help="Override grid rows")
    p.add_argument("--tile-width", type=int, default=None, help="Override tile width in pixels")
    p.add_argument("--no-labels", action="store_true", help="Disable #tile + timestamp overlay")
    p.add_argument("--out", default=None, help="Output directory (default: ./_agent_glasses/<run>)")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="agent_glasses",
        description="Single-shot motion contact sheets + full-resolution frame zoom for AI agents.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_peek = sub.add_parser("peek", help="Inspect a video/GIF file or image sequence folder")
    p_peek.add_argument("input", help="Path to video/GIF file or directory of images")
    p_peek.add_argument("--start", type=float, default=0.0, help="Start time in seconds (default: 0.0)")
    p_peek.add_argument("--duration", type=float, default=None, help="Window duration in seconds")
    p_peek.add_argument("--fps", type=float, default=None, help="Target FPS (e.g. 30, 60, 10)")
    p_peek.add_argument("--frames", type=int, default=None, help="Sample exactly N evenly spaced frames")
    p_peek.add_argument("--format", choices=["jpg", "png"], default="jpg", help="Individual frame format (default: jpg)")
    add_sheet_args(p_peek)
    p_peek.set_defaults(func=cmd_peek)

    p_zoom = sub.add_parser("zoom", help="Extract one full-resolution frame at an exact timestamp or frame index")
    p_zoom.add_argument("input", help="Path to video/GIF file")
    p_zoom.add_argument("--at", type=float, default=None, help="Exact timestamp in seconds")
    p_zoom.add_argument("--frame", type=int, default=None, help="0-based frame index")
    p_zoom.add_argument("--format", choices=["jpg", "png"], default="png", help="Output format (default: png)")
    p_zoom.add_argument("--out", default=None, help="Output directory")
    p_zoom.set_defaults(func=cmd_zoom)

    p_bl = sub.add_parser("blender", help="Fast Workbench/EEVEE frame capture from a .blend file")
    p_bl.add_argument("blend", help="Path to .blend file")
    p_bl.add_argument("--frame-start", type=int, default=None, help="Start frame (default: scene start)")
    p_bl.add_argument("--frame-end", type=int, default=None, help="End frame (default: scene end)")
    p_bl.add_argument("--step", type=int, default=1, help="Frame step (default: 1)")
    p_bl.add_argument("--engine", choices=["workbench", "eevee"], default="workbench", help="Render engine (default: workbench)")
    p_bl.add_argument("--res-scale", type=int, default=50, help="Resolution percentage 10-100 (default: 50)")
    p_bl.add_argument("--camera", default=None, help="Camera object name")
    p_bl.add_argument("--blender", default=None, help="Path to Blender executable")
    p_bl.add_argument("--fps", type=float, default=30.0, help="FPS metadata for timestamp labels (default: 30)")
    p_bl.add_argument("--frames", type=int, default=None, help="Optional subsample count")
    add_sheet_args(p_bl)
    p_bl.set_defaults(func=cmd_blender)

    p_web = sub.add_parser("web", help="Capture a live URL or local HTML animation via Playwright")
    p_web.add_argument("target", help="URL (https://...) or path to local .html file")
    p_web.add_argument("--duration", type=float, default=2.0, help="Capture duration in seconds (default: 2.0)")
    p_web.add_argument("--fps", type=float, default=30.0, help="Target FPS for sheet (default: 30)")
    p_web.add_argument("--frames", type=int, default=None, help="Sample exactly N frames instead of --fps")
    p_web.add_argument("--viewport", default="1080x1920", help="Viewport WxH (default: 1080x1920)")
    p_web.add_argument("--wait-ms", type=int, default=500, help="Initial settle wait in ms (default: 500)")
    p_web.add_argument("--selector", default=None, help="Optional CSS selector to wait for before recording")
    p_web.add_argument("--format", choices=["jpg", "png"], default="jpg", help="Individual frame format (default: jpg)")
    add_sheet_args(p_web)
    p_web.set_defaults(func=cmd_web)

    p_clean = sub.add_parser("clean", help="Remove temporary _agent_glasses output directory")
    p_clean.add_argument("path", nargs="?", default=None, help="Path to _agent_glasses directory (default: ./_agent_glasses)")
    p_clean.set_defaults(func=cmd_clean)

    p_view = sub.add_parser("view", help="Open local live web viewer to watch what the AI agent is inspecting")
    p_view.add_argument("--dir", default=None, help="Directory to watch (default: ./_agent_glasses)")
    p_view.add_argument("--port", type=int, default=8765, help="Local port (default: 8765)")
    p_view.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    p_view.add_argument("--no-open", action="store_true", help="Do not auto-open browser tab")
    p_view.set_defaults(func=cmd_view)

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
