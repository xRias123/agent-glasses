# Test Report — `agent-glasses`

- **Date:** 2026-12-10
- **Environment:** Windows 11 x64, Python `3.14.0`, FFmpeg `9.1-full_build`, Blender `5.3.1`
- **Command:** `python tests/test_agent_glasses.py`
- **Result:** **9 / 9 PASSED** (exit code `0`)

## Automated Test Matrix

| # | Test Case | What Was Verified | Result |
| :-: | :--- | :--- | :-: |
| 1 | Portrait `9:16` 30 FPS (`1.0s` burst) | Auto-selected `10×3` grid (`2444×1294` landscape sheet), 30 labeled tiles (`#01 0.50s`–`#30 1.46s`), 30 full-res `1080×1920` individual frames, valid `manifest.json` | PASS |
| 2 | Auto-pagination (`2.0s @ 30 FPS = 60 frames`) | Automatically split into `sheet_01.png` + `sheet_02.png` with 60 individual frames | PASS |
| 3 | Landscape `16:9` 60 FPS (`0.5s` burst) | Auto-selected `6×5` grid, 30 frames extracted cleanly at 60 FPS | PASS |
| 4 | Overview mode (`--frames 15`) | Sampled 15 evenly spaced frames across full clip into 1 compact sheet | PASS |
| 5 | Image sequence folder input | Read directory of extracted frames, generated labeled contact sheet and manifest | PASS |
| 6 | Single-frame `zoom --at 0.75` | Extracted exact full-resolution `1080×1920` PNG frame at arbitrary timestamp | PASS |
| 7 | `clean` + safety guardrail | Removed `_agent_glasses/` cleanly; refused to delete non-`_agent_glasses` directories | PASS |
| 8 | Blender `.blend` adapter (`blender.exe`) | Generated 10-frame animated cube `.blend`, rendered headless Workbench frames, stitched labeled contact sheet | PASS |
| 9 | Live web viewer (`view`) | Verified HTTP `/`, `/api/runs` JSON manifest feed, and `/files/...` PNG image serving | PASS |

## Visual QA Verification

- Inspected generated `9:16` `10×3` contact sheet directly via vision (`read_file`): all 30 tiles sharp, legible `#idx timestamp` badges, dark padding, zero overlapping text.
- Inspected zoomed individual frame `#14` (`frames/f014.jpg`): full native `1080×1920` resolution, embedded FFmpeg `testsrc2` timecode matched `00:00:00.933` (exact to the millisecond).
