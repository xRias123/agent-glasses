# agent-glasses

**Give your AI agent glasses for motion.**

Single-shot, agent-driven contact sheets (`30/60 FPS` or custom density) + instant full-resolution frame zoom for inspecting videos, GIFs, image sequences, Blender `.blend` animations, and live Web/HTML animations.

## Why?

When AI agents inspect animations with single screenshots, they either see only the last frame or waste 10+ tool calls taking blind snapshots. **`agent-glasses`** replaces that loop with a 2-step workflow:

1. **One-Shot Scan:** Extract a targeted window (e.g., `1s @ 30 FPS`, `0.5s @ 60 FPS`, or `30 frames` across a whole clip) into a single aspect-ratio-aware labeled contact sheet (`sheet_01.png`).
2. **Instant Full-Res Zoom:** Every tile is saved in full native resolution (`frames/f001.jpg` … `f030.jpg`) alongside `manifest.json`, so the agent can open any flagged tile (`#14`) directly with zero extra commands — or run `zoom --at <seconds>` for any timestamp between tiles.

## Features

- **Zero Python dependencies:** Pure Python 3.9+ standard library + `ffmpeg` / `ffprobe`.
- **Vision-optimized auto-grid:** Automatically picks `10×3` for portrait (`9:16` Reels/TikTok) and `6×5` for landscape (`16:9`) / square (`1:1`) so LLM vision models keep every tile sharp.
- **Auto-pagination:** Never crams 60+ frames into unreadable thumbnails; automatically splits into `sheet_01.png`, `sheet_02.png`, …
- **Burned tile badges:** Every tile shows `#01 2.00s` (tile index + exact timestamp).
- **Optional adapters:**
  - `blender`: Fast headless Workbench/EEVEE frame capture directly from `.blend` files.
  - `web`: Live URL / local HTML animation capture via optional Playwright.

## Install as an Agent Skill

```bash
npx skills add xRias123/agent-glasses
```

## Quick Start

```bash
# 1 second at 30 FPS (30 labeled tiles in 1 sheet + 30 full-res frames)
python scripts/agent_glasses.py peek reel.mp4 --start 2.0 --duration 1.0 --fps 30

# 30 evenly spaced overview frames across an entire video
python scripts/agent_glasses.py peek reel.mp4 --frames 30

# Zoom into an exact timestamp
python scripts/agent_glasses.py zoom reel.mp4 --at 2.483

# Fast Blender .blend animation preview
python scripts/agent_glasses.py blender scene.blend --frame-start 1 --frame-end 30

# Clean up temporary output
python scripts/agent_glasses.py clean
```

## Requirements

- **Core (`peek`, `zoom`, `clean`):** Python 3.9+, `ffmpeg` & `ffprobe` in `PATH`.
- **Optional (`blender`):** Blender 4.x / 5.x.
- **Optional (`web`):** `pip install playwright && python -m playwright install chromium`.

## Verification & Tests

Run the self-contained end-to-end test suite (uses synthetic FFmpeg media; automatically runs the Blender adapter test if Blender is installed):

```bash
python tests/test_agent_glasses.py
```

Latest verified results (**8/8 passed**, including `9:16` 30 FPS, `16:9` 60 FPS, auto-pagination, image sequence, `zoom`, `clean`, and Blender 5.3 Workbench): see [docs/TEST_REPORT.md](docs/TEST_REPORT.md).

## License

MIT
