"""Headless Blender frame capture helper invoked by agent_glasses.py blender."""

import argparse
import sys
from pathlib import Path

import bpy


def parse_args() -> argparse.Namespace:
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    p = argparse.ArgumentParser()
    p.add_argument("--out", required=True)
    p.add_argument("--engine", choices=["workbench", "eevee"], default="workbench")
    p.add_argument("--res-scale", type=int, default=50)
    p.add_argument("--step", type=int, default=1)
    p.add_argument("--frame-start", type=int, default=None)
    p.add_argument("--frame-end", type=int, default=None)
    p.add_argument("--camera", default=None)
    return p.parse_args(argv)


def main() -> None:
    args = parse_args()
    scene = bpy.context.scene
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.camera:
        cam = bpy.data.objects.get(args.camera)
        if cam is None:
            raise SystemExit(f"Camera not found: {args.camera}")
        scene.camera = cam

    if scene.camera is None:
        raise SystemExit("No active camera in scene. Add a camera or pass --camera <name>.")

    if args.engine == "workbench":
        scene.render.engine = "BLENDER_WORKBENCH"
    else:
        # Blender 4.2+ uses BLENDER_EEVEE_NEXT, Blender 5.0+ uses BLENDER_EEVEE
        available = {e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items}
        scene.render.engine = "BLENDER_EEVEE" if "BLENDER_EEVEE" in available else "BLENDER_EEVEE_NEXT"

    scene.render.resolution_percentage = max(10, min(100, args.res_scale))
    scene.render.image_settings.file_format = "PNG"
    scene.render.use_file_extension = True

    f_start = args.frame_start if args.frame_start is not None else scene.frame_start
    f_end = args.frame_end if args.frame_end is not None else scene.frame_end
    step = max(1, args.step)

    for frame in range(f_start, f_end + 1, step):
        scene.frame_set(frame)
        scene.render.filepath = str(out_dir / f"frame_{frame:04d}.png")
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main()
