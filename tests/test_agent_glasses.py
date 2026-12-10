#!/usr/bin/env python3
"""End-to-end automated tests for agent-glasses (uses synthetic FFmpeg media)."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "agent_glasses.py"

sys.path.insert(0, str(ROOT / "scripts"))
import agent_glasses as ag  # noqa: E402


def run_cli(*args: str, cwd: Path | None = None, expect_ok: bool = True) -> subprocess.CompletedProcess[str]:
    cmd = [sys.executable, str(SCRIPT), *args]
    res = subprocess.run(cmd, capture_output=True, text=True, cwd=str(cwd) if cwd else None)
    if expect_ok and res.returncode != 0:
        raise AssertionError(f"CLI failed ({res.returncode}): {' '.join(args)}\nSTDERR:\n{res.stderr}\nSTDOUT:\n{res.stdout}")
    return res


def make_synthetic_video(ffmpeg: str, out_path: Path, width: int, height: int, fps: int, duration: float) -> None:
    cmd = [
        ffmpeg,
        "-y",
        "-v",
        "error",
        "-f",
        "lavfi",
        "-i",
        f"testsrc2=size={width}x{height}:rate={fps}:duration={duration}",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        str(out_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    assert res.returncode == 0, f"FFmpeg test video failed: {res.stderr}"


def main() -> None:
    ffmpeg, ffprobe = ag.require_ffmpeg()
    with tempfile.TemporaryDirectory(prefix="ag_test_") as tmp:
        tmp_dir = Path(tmp)

        # 1. Portrait 9:16 30 FPS video (2.0s)
        vid_916 = tmp_dir / "reel_916.mp4"
        make_synthetic_video(ffmpeg, vid_916, 1080, 1920, 30, 2.0)

        # 1a. 1-second 30 FPS burst -> 10x3 grid, 1 sheet, 30 frames
        out_1a = tmp_dir / "out_916_1s"
        res = run_cli("peek", str(vid_916), "--start", "0.5", "--duration", "1.0", "--fps", "30", "--out", str(out_1a))
        m1 = json.loads(res.stdout)
        assert m1["grid"]["cols"] == 10 and m1["grid"]["rows"] == 3, f"Expected 10x3, got {m1['grid']}"
        assert len(m1["sheets"]) == 1 and Path(m1["sheets"][0]).is_file()
        assert len(m1["frames"]) == 30, f"Expected 30 frames, got {len(m1['frames'])}"
        assert Path(m1["frames"][13]["path"]).is_file()
        sheet_meta = ag.probe_media(ffprobe, Path(m1["sheets"][0]))
        assert sheet_meta["width"] > sheet_meta["height"], f"Portrait 10x3 sheet should be landscape, got {sheet_meta}"
        print(f"[PASS] 9:16 30fps 1s -> 10x3 sheet ({sheet_meta['width']}x{sheet_meta['height']}), 30 frames")

        # 1b. Auto-pagination: 2.0s @ 30 FPS = 60 frames -> 2 sheets
        out_1b = tmp_dir / "out_916_2s"
        res = run_cli("peek", str(vid_916), "--start", "0.0", "--duration", "2.0", "--fps", "30", "--out", str(out_1b))
        m2 = json.loads(res.stdout)
        assert len(m2["sheets"]) == 2, f"Expected 2 paginated sheets, got {len(m2['sheets'])}"
        assert len(m2["frames"]) == 60
        print("[PASS] Auto-pagination (60 frames -> 2 sheets)")

        # 2. Landscape 16:9 60 FPS video (1.0s)
        vid_169 = tmp_dir / "clip_169.mp4"
        make_synthetic_video(ffmpeg, vid_169, 1280, 720, 60, 1.0)

        out_2a = tmp_dir / "out_169_60fps"
        res = run_cli("peek", str(vid_169), "--start", "0.0", "--duration", "0.5", "--fps", "60", "--out", str(out_2a))
        m3 = json.loads(res.stdout)
        assert m3["grid"]["cols"] == 6 and m3["grid"]["rows"] == 5, f"Expected 6x5, got {m3['grid']}"
        assert len(m3["frames"]) == 30
        print("[PASS] 16:9 60fps 0.5s -> 6x5 sheet, 30 frames")

        # 2b. Overview --frames 15
        out_2b = tmp_dir / "out_169_15f"
        res = run_cli("peek", str(vid_169), "--frames", "15", "--out", str(out_2b))
        m4 = json.loads(res.stdout)
        assert len(m4["frames"]) == 15 and len(m4["sheets"]) == 1
        print("[PASS] Overview --frames 15")

        # 3. Image sequence folder input
        seq_out = tmp_dir / "out_seq"
        res = run_cli("peek", str(out_1a / "frames"), "--frames", "12", "--out", str(seq_out))
        m5 = json.loads(res.stdout)
        assert m5["source_type"] == "sequence" and len(m5["frames"]) == 12
        print("[PASS] Image sequence folder input")

        # 4. zoom subcommand
        zoom_out = tmp_dir / "out_zoom"
        res = run_cli("zoom", str(vid_916), "--at", "0.75", "--out", str(zoom_out))
        mz = json.loads(res.stdout)
        assert Path(mz["path"]).is_file()
        zmeta = ag.probe_media(ffprobe, Path(mz["path"]))
        assert zmeta["width"] == 1080 and zmeta["height"] == 1920
        print("[PASS] zoom --at 0.75 -> full-res 1080x1920")

        # 5. clean subcommand + safety guardrail
        fake_proj = tmp_dir / "proj"
        fake_proj.mkdir()
        run_cli("peek", str(vid_916), "--frames", "4", cwd=fake_proj)
        assert (fake_proj / "_agent_glasses").is_dir()
        run_cli("clean", cwd=fake_proj)
        assert not (fake_proj / "_agent_glasses").exists()
        bad_clean = run_cli("clean", str(fake_proj), expect_ok=False)
        assert bad_clean.returncode != 0
        print("[PASS] clean + safety check")

        # 6. Optional Blender adapter smoke test (runs if Blender is installed)
        blender_exe = None
        try:
            blender_exe = ag.find_blender()
        except SystemExit:
            pass
        if blender_exe:
            blend_file = tmp_dir / "cube_anim.blend"
            make_blend = [
                blender_exe,
                "-b",
                "--factory-startup",
                "--python-exit-code",
                "1",
                "--python-expr",
                (
                    "import bpy; s=bpy.context.scene; s.render.resolution_x=640; s.render.resolution_y=360; "
                    "s.frame_start=1; s.frame_end=10; c=bpy.data.objects['Cube']; "
                    "c.rotation_euler=(0,0,0); c.keyframe_insert('rotation_euler', frame=1); "
                    "c.rotation_euler=(0,0,1.57); c.keyframe_insert('rotation_euler', frame=10); "
                    f"bpy.ops.wm.save_as_mainfile(filepath=r'{blend_file}')"
                ),
            ]
            bres = subprocess.run(make_blend, capture_output=True, text=True)
            assert bres.returncode == 0 and blend_file.is_file(), f"Failed creating test .blend: {bres.stderr}"
            out_bl = tmp_dir / "out_blender"
            res = run_cli(
                "blender",
                str(blend_file),
                "--frame-start",
                "1",
                "--frame-end",
                "10",
                "--engine",
                "workbench",
                "--res-scale",
                "50",
                "--out",
                str(out_bl),
            )
            mbl = json.loads(res.stdout)
            assert mbl["source_type"] == "blender" and len(mbl["frames"]) == 10 and len(mbl["sheets"]) == 1
            print(f"[PASS] Blender adapter ({Path(blender_exe).name}) -> 10-frame Workbench contact sheet")

        # 7. Live web viewer server test (/, /api/runs, /files/..., traversal guard)
        import threading
        import urllib.request
        import viewer

        viewer_root = tmp_dir / "viewer_root"
        viewer_root.mkdir()
        run_cli("peek", str(vid_916), "--frames", "6", "--out", str(viewer_root / "run_demo"))
        srv = viewer.start_server(viewer_root, host="127.0.0.1", port=0)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            html = urllib.request.urlopen(f"http://127.0.0.1:{port}/").read().decode("utf-8")
            assert "agent-glasses" in html
            api = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/api/runs").read().decode("utf-8"))
            assert len(api["runs"]) == 1 and len(api["runs"][0]["frames"]) == 6
            sheet_bytes = urllib.request.urlopen(f"http://127.0.0.1:{port}{api['runs'][0]['sheet_urls'][0]}").read()
            assert sheet_bytes[:8] == b"\x89PNG\r\n\x1a\n"
            print("[PASS] Live web viewer (/, /api/runs, /files/... PNG serving)")
        finally:
            srv.shutdown()
            srv.server_close()

        # Save one sample sheet + frame into scratch for visual QA if requested
        if "--save-sample" in sys.argv:
            idx = sys.argv.index("--save-sample")
            sample_dir = Path(sys.argv[idx + 1])
            sample_dir.mkdir(parents=True, exist_ok=True)
            import shutil

            shutil.copy2(m1["sheets"][0], sample_dir / "sample_sheet_916.png")
            shutil.copy2(m1["frames"][13]["path"], sample_dir / "sample_frame_f014.jpg")
            print(f"[INFO] Saved visual QA samples to {sample_dir}")

    print("\nALL AUTOMATED TESTS PASSED!")


if __name__ == "__main__":
    main()
