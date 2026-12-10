---
name: agent-glasses
description: >-
  Single-shot motion contact sheets and full-resolution frame zoom for AI agents.
  Extracts 30/60 FPS (or custom-density) frames from videos, GIFs, image sequences,
  Blender .blend animations, or live HTML/Web pages, stitches them into aspect-ratio-aware
  labeled contact sheets (10x3 for 9:16 Reels, 6x5 for 16:9), and saves every individual
  full-res frame for instant read_file zoom. Use whenever inspecting animations, transitions,
  subtitles, 3D motion, clipping, or visual timing instead of taking blind single screenshots.
license: MIT
metadata:
  version: 1.0.0
---

# agent-glasses

Give your AI agent glasses for motion. Replace slow single-screenshot guesswork with **one-shot labeled contact sheets** plus **instant full-resolution single-frame zoom**.

## Core 2-Step Agent Protocol

1. **One-Shot Scan:** Run `agent_glasses.py` with the exact time window and frame rate you need (e.g., `1s @ 30 FPS`, `0.5s @ 60 FPS`, or `30 frames` across a full clip). Open `sheet_01.png` via `read_file` to inspect the entire motion arc in a single image.
2. **Full-Res Zoom:** Spot an issue on tile `#14` (clipping, subtitle overlap, transition glitch, pose pop)? Open `frames/f014.jpg` directly via `read_file` — zero extra commands needed. Need a timestamp between tiles? Run `zoom --at <seconds>`.

## Grid & Token Guardrails

- **Aspect-ratio smart layout (automatic):**
  - Portrait (`9:16` Reels/TikTok) -> `10 cols x 3 rows` (`240x426` tiles, crisp landscape sheet).
  - Landscape (`16:9`) -> `6 cols x 5 rows` (`320x180` tiles).
  - Square (`1:1`) -> `6 cols x 5 rows` (`300x300` tiles).
- **Auto-pagination:** Requests above `--max-tiles` (default `30`) split cleanly into `sheet_01.png`, `sheet_02.png`, ... so tiles never shrink into unreadable thumbnails.
- **Keep it tight:** Pick the narrowest `--start` / `--duration` and `--fps` that answers your question. Run `clean` when QA is finished.

## Commands

Run `scripts/agent_glasses.py` relative to this skill directory (zero pip dependencies; requires Python 3.9+ and `ffmpeg`/`ffprobe` in `PATH`).

### 1. Video, GIF, or Image Sequence (`peek`)
```bash
# Inspect 1 second at full 30 FPS (e.g. fast transition or gesture)
python scripts/agent_glasses.py peek reel.mp4 --start 2.0 --duration 1.0 --fps 30

# Inspect 0.5 seconds at 60 FPS
python scripts/agent_glasses.py peek clip.mp4 --start 0.0 --duration 0.5 --fps 60

# Overview: 30 evenly spaced frames across an entire clip
python scripts/agent_glasses.py peek reel.mp4 --frames 30

# Image sequence folder (e.g. Blender PNG frames)
python scripts/agent_glasses.py peek ./renders/ --frames 30

# Lossless PNG individual frames instead of JPEG q95
python scripts/agent_glasses.py peek reel.mp4 --start 1.0 --duration 1.0 --fps 30 --format png
```

### 2. Arbitrary Single-Frame Zoom (`zoom`)
```bash
# Extract one full-resolution frame at an exact timestamp or 0-based frame index
python scripts/agent_glasses.py zoom reel.mp4 --at 2.483
python scripts/agent_glasses.py zoom reel.mp4 --frame 74
```

### 3. Optional Blender `.blend` Preview (`blender`)
Renders a fast headless Workbench (default) or EEVEE frame range without modifying your `.blend` file, then stitches the contact sheet:
```bash
python scripts/agent_glasses.py blender scene.blend --frame-start 1 --frame-end 30 --engine workbench --res-scale 50
```

### 4. Optional Live Web / HTML Animation (`web`)
Captures a URL or local `.html` file via Playwright Chromium (`pip install playwright && python -m playwright install chromium`) and stitches the contact sheet:
```bash
python scripts/agent_glasses.py web http://localhost:3000 --duration 1.5 --fps 20 --viewport 1080x1920
```

### 5. Live Human Inspector (`view`)
Open a local browser dashboard (`http://127.0.0.1:8765`, auto-refreshes every 2s) so the user can watch every contact sheet and full-res frame the agent inspects in real time:
```bash
python scripts/agent_glasses.py view
```

### 6. Cleanup (`clean`)
```bash
python scripts/agent_glasses.py clean
```

## Output Structure

Every run creates `_agent_glasses/<clip>_<timestamp>/` and prints `manifest.json` to stdout:
- `sheet_01.png` (`sheet_02.png`, ...) — labeled contact sheet (`#01 2.00s` … `#30 2.97s`)
- `frames/f001.jpg` … `frames/f030.jpg` — full-resolution individual frames matching every tile 1:1
- `manifest.json` — exact mapping of `tile -> sheet, time_s, path`
