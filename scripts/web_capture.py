"""Optional Playwright web animation capture helper invoked by agent_glasses.py web."""

import argparse
import shutil
import sys
import tempfile
import time
from pathlib import Path


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser()
    p.add_argument("target")
    p.add_argument("--out", required=True)
    p.add_argument("--duration", type=float, default=2.0)
    p.add_argument("--viewport", default="1080x1920")
    p.add_argument("--wait-ms", type=int, default=500)
    p.add_argument("--selector", default=None)
    return p.parse_args()


def main() -> None:
    args = parse_args()
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise SystemExit(
            "Error: Playwright is not installed. Install optional web adapter with:\n"
            "  pip install playwright && python -m playwright install chromium"
        )

    try:
        vw_s, vh_s = args.viewport.lower().split("x", 1)
        vw, vh = int(vw_s), int(vh_s)
    except ValueError:
        raise SystemExit(f"Error: invalid --viewport '{args.viewport}'. Expected WxH (e.g. 1080x1920).")

    target = args.target
    if not target.startswith(("http://", "https://", "file://")):
        target = Path(target).resolve().as_uri()

    out_path = Path(args.out).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="ag_web_") as tmp_dir:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                viewport={"width": vw, "height": vh},
                record_video_dir=tmp_dir,
                record_video_size={"width": vw, "height": vh},
            )
            page = context.new_page()
            page.goto(target, wait_until="load")
            if args.selector:
                page.wait_for_selector(args.selector, timeout=15000)
            if args.wait_ms > 0:
                page.wait_for_timeout(args.wait_ms)
            time.sleep(max(0.1, args.duration))
            video = page.video
            context.close()
            browser.close()
            if video is None:
                raise SystemExit("Error: Playwright did not produce a video recording.")
            recorded = Path(video.path())
            shutil.move(str(recorded), str(out_path))


if __name__ == "__main__":
    main()
