from typing import TYPE_CHECKING


from pypr3.player.chart.judge import Judge
from pypr3.player.ui.phi import PhiPlayingUI, PhiPlayingUIText, PhiPlayingUIRect
from pypr3.player.chart.rpe.model import AttachUIId
from pypr3.renderer.core import Renderer

if TYPE_CHECKING:
    from pypr3.player.chart.rpe.objs import Line


class RPEPlayingUI(PhiPlayingUI):
    def __init__(self, renderer: Renderer, judge: Judge):
        super().__init__(renderer, judge)

        _bar_height = 0.0107913669064748
        self._progress_bar_rects: dict[str, PhiPlayingUIRect] = {
            "white": {
                "base_pos": (-0.5, 0.5),
                "offset": ((0, 0), (0, -_bar_height / 2)),
                "size": ((0, self.BAR_WHITE_WIDTH), (0, _bar_height)),
                "rotation": 0,
                "anchor": (1, 0.5),
                "color": (1, 1, 1, 1),
            },
            "gray": {
                "base_pos": (-0.5, 0.5),
                "offset": ((0, 0), (0, -_bar_height / 2)),
                "size": ((0, 0), (0, _bar_height)),
                "rotation": 0,
                "anchor": (0, 0.5),
                "color": (0.56862745, 0.56862745, 0.56862745, 1),
            },
        }

        self.pause_line: Line | None = None
        self.progress_bar_line: Line | None = None
        self._text_line: dict[str, Line | None] = {
            "combo_number": None,
            "combo": None,
            "score": None,
            "name": None,
            "level": None,
        }

    def attach(self, attach_id: AttachUIId, line: Line):
        match attach_id:
            case AttachUIId.PAUSE:
                self.pause_line = line
            case AttachUIId.BAR:
                self.progress_bar_line = line
            case AttachUIId.COMBONUMBER:
                self._text_line["combo_number"] = line
            case AttachUIId.COMBO:
                self._text_line["combo"] = line
            case AttachUIId.SCORE:
                self._text_line["score"] = line
            case AttachUIId.NAME:
                self._text_line["name"] = line
            case AttachUIId.LEVEL:
                self._text_line["level"] = line
            case AttachUIId.NONE:
                pass

    def _build_attached_text_data(
        self, line: Line, data: PhiPlayingUIText
    ) -> PhiPlayingUIText:
        return {
            "texture": data["texture"],
            "text": data["text"],
            "base_pos": data["base_pos"],
            "offset": (
                (data["offset"][0][0] + line.x, data["offset"][0][1]),
                (data["offset"][1][0], data["offset"][1][1] + line.y),
            ),
            "size": (
                (
                    data["size"][0][0] * line.x_scale,
                    data["size"][0][1] * line.x_scale,
                ),
                (
                    data["size"][1][0] * line.y_scale,
                    data["size"][1][1] * line.y_scale,
                ),
            ),
            "rotation": data["rotation"] + line.rotation,
            "anchor": data["anchor"],
            "max_width": data["max_width"],
            "color": (*line.color, line.alpha),
            "display": True,
        }

    def _build_attached_rect_data(
        self, line: Line, data: PhiPlayingUIRect
    ) -> PhiPlayingUIRect:

        return {
            "base_pos": data["base_pos"],
            "offset": (
                (
                    data["offset"][0][0] + line.x,
                    data["offset"][0][1],
                ),
                (
                    data["offset"][1][0],
                    data["offset"][1][1] + line.y,
                ),
            ),
            "size": (
                (
                    data["size"][0][0] * line.x_scale,
                    data["size"][0][1] * line.x_scale,
                ),
                (
                    data["size"][1][0] * line.y_scale,
                    data["size"][1][1] * line.y_scale,
                ),
            ),
            "rotation": line.rotation,
            "anchor": data["anchor"],
            "color": (*line.color, line.alpha),
        }

    def render(
        self,
        time: float,
        renderer: Renderer,
        chart_size: tuple[float, float],
        screen_size: tuple[int, int],
    ):
        for name, data in self._texts.items():
            line = self._text_line.get(name, None)

            if line:
                data["texture"] = self._render_text(
                    renderer,
                    chart_size,
                    screen_size,
                    self._build_attached_text_data(line, data),
                )["texture"]
            else:
                self._render_text(renderer, chart_size, screen_size, data)

        for data in self._pause_rects:
            if self.pause_line:
                self._render_rect(
                    renderer,
                    chart_size,
                    screen_size,
                    self._build_attached_rect_data(self.pause_line, data),
                )
            else:
                self._render_rect(renderer, chart_size, screen_size, data)

        if self.progress_bar_line:
            self._render_progress_bar(
                time,
                renderer,
                chart_size,
                screen_size,
                {
                    k: self._build_attached_rect_data(self.progress_bar_line, data)
                    for k, data in self._progress_bar_rects.items()
                },
            )
        else:
            self._render_progress_bar(
                time, renderer, chart_size, screen_size, self._progress_bar_rects
            )
