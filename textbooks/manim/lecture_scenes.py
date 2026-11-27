from manim import *


class LectureScene6(Scene):
    def construct(self):
        title = Text('基礎汎用例題', font="Noto Sans JP", font_size=44)
        title.to_edge(UP)
        self.play(Write(title), run_time=0.8)

        axes = Axes(
            x_range=[-6.0, 6.0, 1],
            y_range=[-2.0, 10.0, 1],
            x_length=10,
            y_length=5.8,
            axis_config={"include_numbers": False, "font_size": 22},
        )
        axes.shift(DOWN * 0.45)
        axes_group = VGroup(axes)

        if 'graph' in ("axes", "graph", "mapping", "proof"):
            self.play(Create(axes), run_time=1.0)

        objects = VGroup()
        obj_0 = Dot(axes.c2p(0.0, 0.0), radius=0.10, color=BLUE); lab_0 = Text('原点', font='Noto Sans JP', font_size=28); lab_0.next_to(obj_0, UP + RIGHT, buff=0.12); objects.add(obj_0, lab_0); obj_1 = Dot(axes.c2p(2.0, 4.0), radius=0.10, color=BLUE); lab_1 = Text('(2, 4)', font='Noto Sans JP', font_size=28); lab_1.next_to(obj_1, UP + RIGHT, buff=0.12); objects.add(obj_1, lab_1);
        if len(objects) > 0:
            self.play(FadeIn(objects), run_time=0.8)

        formula_objects = VGroup()
        formula_0 = Text('y = x^2', font='Noto Sans JP', font_size=34); formula_0.move_to(RIGHT * 3.8 + DOWN * -0.5); formula_objects.add(formula_0);
        if len(formula_objects) > 0:
            self.play(Write(formula_objects), run_time=1.2)

        self.wait(1.0)
