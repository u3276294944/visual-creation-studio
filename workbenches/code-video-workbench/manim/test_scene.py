from manim import (
    Create, Dot, FadeIn, Line, RegularPolygon, Rotate, Scene, Text,
    VGroup, DOWN, LEFT, RIGHT, TAU, UP, smooth,
)


class SmokeManim(Scene):
    def construct(self):
        self.camera.background_color = "#101827"
        title = Text("几何动效", font="PingFang SC", font_size=52, color="#F4F6FD")
        title.to_edge(UP, buff=0.68)
        baseline = Line(LEFT * 4.6, RIGHT * 4.6, color="#30466B").shift(DOWN * 2)
        outline = RegularPolygon(n=6, radius=1.38, color="#69DBDC")
        outline.set_fill("#1C495D", opacity=0.85)
        marker = Dot(outline.get_vertices()[0], radius=0.12, color="#FFCE73")
        shape = VGroup(outline, marker)

        self.add(baseline)
        self.play(FadeIn(title, shift=UP * 0.15), Create(outline), run_time=0.5)
        self.add(marker)
        self.play(Rotate(shape, angle=TAU / 3, rate_func=smooth), run_time=1.25)
        self.wait(0.25)
