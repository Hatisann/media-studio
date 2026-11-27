import json
import sys
from pathlib import Path


TOOLS_DIR = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS_DIR))

from render_manim_scenes import manim_source_for_scene


def test_manim_source_contains_axes_points_and_equation():
    scene = {
        "title": "関数グラフ",
        "manim": {
            "kind": "graph",
            "equations": ["y = x^2"],
            "x_range": [-6, 6],
            "y_range": [-2, 10],
            "points": [
                {"x": 0, "y": 0, "label": "原点"},
                {"x": 2, "y": 4, "label": "(2, 4)"},
            ],
        },
    }

    source = manim_source_for_scene(scene, "LectureScene1")

    assert "class LectureScene1(Scene)" in source
    assert "axes = Axes" in source
    assert "原点" in source
    assert "(2, 4)" in source
    assert "y = x^2" in source
    assert "self.play(Create(axes)" in source


def test_manim_source_plots_curve_points_and_label():
    scene = {
        "title": "単調性",
        "manim": {
            "kind": "graph",
            "curves": [
                {
                    "label": "f(x)",
                    "points": [{"x": -1, "y": -1}, {"x": 0, "y": 0}, {"x": 1, "y": 1}],
                    "label_position": {"x": 1, "y": 1},
                }
            ],
        },
    }

    source = manim_source_for_scene(scene, "LectureSceneCurve")

    assert "set_points_as_corners" in source
    assert "axes.c2p(-1, -1)" in source
    assert "axes.c2p(1, 1)" in source
    assert "Text('f(x)'" in source


def test_template_declares_manim_graph_scene():
    root = Path(__file__).resolve().parents[1]
    template = json.loads(
        (root / "textbooks" / "lecture.template.json").read_text(
            encoding="utf-8"
        )
    )

    manim_scene = next(
        scene
        for scene in template["remotion"]["scenes"]
        if "manim" in scene
    )
    assert manim_scene["manim"]["kind"] == "graph"
    assert manim_scene["manim"]["equations"] == ["y = x^2"]


def test_manim_output_preference_prefers_1080p60(tmp_path):
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    from render_manim_scenes import find_manim_output

    low = tmp_path / "480p15" / "LectureScene6.mp4"
    high = tmp_path / "1080p60" / "LectureScene6.mp4"
    low.parent.mkdir(parents=True)
    high.parent.mkdir(parents=True)
    low.write_bytes(b"low")
    high.write_bytes(b"high")

    assert find_manim_output(tmp_path, "LectureScene6") == high
