import argparse
import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def python_string(value: str) -> str:
    return repr(str(value).replace("\\", "\\\\"))


def manim_source_for_scene(scene: dict[str, object], class_name: str) -> str:
    kind = str(scene.get("manim", {}).get("kind") or "formula")
    manim = scene.get("manim")
    if not isinstance(manim, dict):
        manim = {}

    title = str(scene.get("title") or "")
    equations = [
        str(value)
        for value in manim.get("equations", [])
        if isinstance(value, str)
    ] if isinstance(manim.get("equations"), list) else []
    points = [
        point
        for point in manim.get("points", [])
        if isinstance(point, dict)
    ] if isinstance(manim.get("points"), list) else []
    curves = [
        curve
        for curve in manim.get("curves", [])
        if isinstance(curve, dict)
        and isinstance(curve.get("points"), list)
        and len(curve["points"]) >= 2
    ] if isinstance(manim.get("curves"), list) else []
    curve_colors = ["BLUE_D", "RED_D", "GREEN_D", "PURPLE_D"]
    curve_code = "".join(
        f"curve_{index} = VMobject(color={curve_colors[index % len(curve_colors)]}); "
        f"curve_{index}.set_points_as_corners(["
        + ", ".join(
            f"axes.c2p({float(point['x']):.12g}, {float(point['y']):.12g})"
            for point in curve["points"]
            if isinstance(point, dict) and "x" in point and "y" in point
        )
        + f"]); curve_{index}.set_stroke(width=5); objects.add(curve_{index}); "
        + (
            f"curve_label_{index} = Text({python_string(str(curve['label']))}, font='Noto Sans JP', font_size=26, color={curve_colors[index % len(curve_colors)]}); "
            f"curve_label_{index}.move_to(axes.c2p({float(curve['label_position']['x'])}, {float(curve['label_position']['y'])})); "
            f"objects.add(curve_label_{index}); "
            if isinstance(curve.get("label_position"), dict)
            and "x" in curve["label_position"]
            and "y" in curve["label_position"]
            else ""
        )
        for index, curve in enumerate(curves)
    )

    x_range = manim.get("x_range")
    y_range = manim.get("y_range")
    x_min, x_max = (-6, 6) if not isinstance(x_range, list) or len(x_range) != 2 else (float(x_range[0]), float(x_range[1]))
    y_min, y_max = (-4, 4) if not isinstance(y_range, list) or len(y_range) != 2 else (float(y_range[0]), float(y_range[1]))

    return f'''from manim import *


class {class_name}(Scene):
    def construct(self):
        title = Text({python_string(title)}, font="Noto Sans JP", font_size=44, color=BLACK)
        title.to_edge(UP)
        self.play(Write(title), run_time=0.8)

        axes = Axes(
            x_range=[{x_min}, {x_max}, 1],
            y_range=[{y_min}, {y_max}, 1],
            x_length=10,
            y_length=5.8,
            axis_config={{"include_numbers": False, "font_size": 22, "color": BLACK, "stroke_width": 2.5}},
        )
        axes.shift(DOWN * 0.45)
        axes_group = VGroup(axes)

        if {python_string(kind)} in ("axes", "graph", "mapping", "proof"):
            self.play(Create(axes), run_time=1.0)

        objects = VGroup()
        {curve_code}
        {"".join(
            f"obj_{index} = Dot(axes.c2p({float(point['x'])}, {float(point['y'])}), radius=0.10, color=BLUE_D); "
            f"lab_{index} = Text({python_string(str(point.get('label', '')))}, font='Noto Sans JP', font_size=28, color=BLACK); "
            f"lab_{index}.next_to(obj_{index}, UP + RIGHT, buff=0.12); "
            f"objects.add(obj_{index}, lab_{index});"
            for index, point in enumerate(points)
        )}
        if len(objects) > 0:
            self.play(FadeIn(objects), run_time=0.8)

        formula_objects = VGroup()
        {"".join(
            f"formula_{index} = Text({python_string(equation)}, font='Noto Sans JP', font_size=34, color=BLACK); "
            f"formula_{index}.move_to(RIGHT * 3.8 + DOWN * {(index - len(equations) / 2) * 0.9:.1f}); "
            f"formula_objects.add(formula_{index});"
            for index, equation in enumerate(equations)
        )}
        if len(formula_objects) > 0:
            self.play(Write(formula_objects), run_time=1.2)

        self.wait(1.0)
'''


def find_manim_output(render_dir: Path, class_name: str) -> Path:
    candidates = sorted(render_dir.rglob(f"{class_name}.mp4"), key=lambda path: str(path))
    if candidates:
        preference = [
            candidate
            for candidate in candidates
            if "1080p60" in str(candidate)
        ]
        if preference:
            return preference[0]
        return candidates[-1]
    raise FileNotFoundError(f"Manimの出力MP4が見つかりません: {class_name}.mp4")


def render_manim_scenes(lecture_path: Path, *, quality: str = "-qh") -> dict[str, object]:
    lecture_path = lecture_path.resolve()
    lecture = json.loads(lecture_path.read_text(encoding="utf-8"))
    scenes = lecture.get("remotion", {}).get("scenes")
    if not isinstance(scenes, list):
        raise ValueError("remotion.scenesが配列ではありません")

    manim_dir = lecture_path.parent / "manim"
    manim_dir.mkdir(parents=True, exist_ok=True)
    public_dir = ROOT / "remotion" / "public" / "manim"
    public_dir.mkdir(parents=True, exist_ok=True)

    source_path = manim_dir / "lecture_scenes.py"
    source_parts: list[str] = []
    rendered: list[dict[str, object]] = []

    for index, scene in enumerate(scenes):
        if not isinstance(scene, dict) or not isinstance(scene.get("manim"), dict):
            continue
        class_name = f"LectureScene{index + 1}"
        scene["manim"]["scene_name"] = class_name
        source_parts.append(
            manim_source_for_scene(scene, class_name)
        )

    if not source_parts:
        return {
            "rendered_count": 0,
            "output_directory": str(manim_dir),
        }

    source_path.write_text("\n\n".join(source_parts), encoding="utf-8")

    for index, scene in enumerate(scenes):
        if not isinstance(scene, dict) or not isinstance(scene.get("manim"), dict):
            continue
        class_name = str(scene["manim"]["scene_name"])
        media_dir = manim_dir / "media"
        command = [
            sys.executable,
            "-m",
            "manim",
            "render",
            quality,
            "--config_file",
            str(ROOT / "tools" / "manim.cfg"),
            "--disable_caching",
            "--media_dir",
            str(media_dir),
            str(source_path),
            class_name,
        ]
        subprocess.run(command, check=True, cwd=lecture_path.parent)

        output_source = find_manim_output(media_dir, class_name)
        output_public = public_dir / f"{index + 1:03d}-{class_name}.mp4"
        output_public.write_bytes(output_source.read_bytes())
        relative_file = f"manim/{output_public.name}"
        scene["manim"]["file"] = relative_file
        rendered.append(
            {
                "scene_index": index,
                "scene_name": class_name,
                "file": relative_file,
            }
        )

    lecture_path.write_text(
        json.dumps(lecture, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (manim_dir / "render-manifest.json").write_text(
        json.dumps(
            {
                "status": "rendered",
                "rendered": rendered,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return {
        "rendered_count": len(rendered),
        "output_directory": str(public_dir),
        "rendered": rendered,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="講義JSONのManim図解をレンダーしてRemotionへ差し込む",
    )
    parser.add_argument("lecture_json")
    parser.add_argument(
        "--quality",
        choices=["ql", "qm", "qh", "qk"],
        default="qh",
    )
    args = parser.parse_args()

    result = render_manim_scenes(
        Path(args.lecture_json),
        quality=f"-{args.quality}",
    )
    print(
        f"Rendered {result['rendered_count']} Manim scenes "
        f"to {result['output_directory']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
