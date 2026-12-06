from typing import TypedDict, Callable


from pypr3.player.info.core import ChartInfo
from pypr3.player.ui import PlayingUI
from pypr3.player.chart.judge import Judge
from pypr3.renderer import Renderer
from pypr3.renderer.text import TextTexture


class PhiPlayingUIText(TypedDict):
    texture: TextTexture | None
    text: str | Callable[[], str]
    base_pos: tuple[float, float]  # w, h
    offset: tuple[
        tuple[float, float], tuple[float, float]
    ]  # (x * w + x * h), (y * w + y * h)
    size: tuple[
        tuple[float, float], tuple[float, float]
    ]  # (x * w + x * h), (y * w + y * h)
    rotation: float
    anchor: tuple[float, float]
    max_width: tuple[None | float, None | float]
    color: tuple[float, float, float, float]
    display: bool | Callable[[], bool]


class PhiPlayingUIRect(TypedDict):
    base_pos: tuple[float, float]  # w, h
    offset: tuple[
        tuple[float, float], tuple[float, float]
    ]  # (x * w + x * h), (y * w + y * h)
    size: tuple[
        tuple[float, float], tuple[float, float]
    ]  # (x * w + x * h), (y * w + y * h)
    rotation: float
    anchor: tuple[float, float]
    color: tuple[float, float, float, float]


class PhiPlayingUI(PlayingUI):
    SCORE_ZFILL_WIDTH = 7
    COMBO_LABEL = "COMBO"
    FONT_NAME = "default"

    BAR_WHITE_WIDTH = 0.00299760191846523

    def __init__(self, renderer: Renderer, judge: Judge):
        self._font_name = self.FONT_NAME
        self._font_size = renderer.text_renderer.get_font_size(self._font_name)
        self._judge = judge
        self._texts: dict[str, PhiPlayingUIText] = {
            "combo_number": {
                "texture": renderer.text_renderer.render_text("0", self._font_name),
                "text": self._get_combo_number_text,
                "base_pos": (0, 0.5),
                "offset": ((0, 0), (0, -0.048667)),
                "size": ((0, 0.00093111), (0, 0.00093111)),
                "rotation": 0,
                "anchor": (0.5, 0.5),
                "max_width": (None, None),
                "color": (1, 1, 1, 1),
                "display": self._get_combo_display,
            },
            "combo": {
                "texture": renderer.text_renderer.render_text(
                    self.COMBO_LABEL, self._font_name
                ),
                "text": self.COMBO_LABEL,
                "base_pos": (0, 0.5),
                "offset": ((0, 0), (0, -0.095)),
                "size": ((0, 0.00032), (0, 0.00032)),
                "rotation": 0,
                "anchor": (0.5, 0.5),
                "max_width": (None, None),
                "color": (1, 1, 1, 1),
                "display": self._get_combo_display,
            },
            "score": {
                "texture": renderer.text_renderer.render_text(
                    "0000000", self._font_name
                ),
                "text": self._get_score_text,
                "base_pos": (0.5, 0.5),
                "offset": ((0, -0.036889), (0, -0.029222)),
                "size": ((0, 0.00067222), (0, 0.00067222)),
                "rotation": 0,
                "anchor": (1, 1),
                "max_width": (None, None),
                "color": (1, 1, 1, 1),
                "display": True,
            },
            "name": {
                "texture": renderer.text_renderer.render_text(
                    "Unknown", self._font_name
                ),
                "text": "Unknown",
                "base_pos": (-0.5, -0.5),
                "offset": ((0, 0.04), (0, 0.031111)),
                "size": ((0, 0.00048222), (0, 0.00048222)),
                "rotation": 0,
                "anchor": (0, 0),
                "max_width": (None, 0.647),  # TODO
                "color": (1, 1, 1, 1),
                "display": True,
            },
            "level": {
                "texture": renderer.text_renderer.render_text(
                    "Unknown", self._font_name
                ),
                "text": "Unknown",
                "base_pos": (0.5, -0.5),
                "offset": ((0, -0.04), (0, 0.031111)),
                "size": ((0, 0.00048222), (0, 0.00048222)),
                "rotation": 0,
                "anchor": (1, 0),
                "max_width": (None, None),
                "color": (1, 1, 1, 1),
                "display": True,
            },
        }

        self._pause_rects: list[PhiPlayingUIRect] = [
            {
                "base_pos": (-0.5, 0.5),
                "offset": ((0, 0.0335731414868106), (0, -0.0371702637889688)),
                "size": ((0, 0.01), (0, 0.0365707434052758)),
                "rotation": 0,
                "anchor": (0, 1),
                "color": (1, 1, 1, 1),
            },
            {
                "base_pos": (-0.5, 0.5),
                "offset": ((0, 0.0335731414868106), (0, -0.0371702637889688)),
                "size": ((0, 0.01), (0, 0.0365707434052758)),
                "rotation": 0,
                "anchor": (-1.97841726618705, 1),
                "color": (1, 1, 1, 1),
            },
        ]

        _bar_height = 0.0107913669064748
        self._progress_bar_rects: dict[str, PhiPlayingUIRect] = {
            "white": {
                "base_pos": (-0.5, 0.5),
                "offset": ((0, 0), (0, 0)),
                "size": ((0, self.BAR_WHITE_WIDTH), (0, _bar_height)),
                "rotation": 0,
                "anchor": (1, 1),
                "color": (1, 1, 1, 1),
            },
            "gray": {
                "base_pos": (-0.5, 0.5),
                "offset": ((0, 0), (0, 0)),
                "size": ((0, 0), (0, _bar_height)),
                "rotation": 0,
                "anchor": (0, 1),
                "color": (0.56862745, 0.56862745, 0.56862745, 1),
            },
        }

        self.music_length = 1

    def set_info(self, info: ChartInfo):
        self._texts["name"]["text"] = info.name
        self._texts["level"]["text"] = info.level

    def set_music_length(self, length: float):
        self.music_length = length

    def update(
        self, time: float, chart_size: tuple[float, float], screen_size: tuple[int, int]
    ):
        pass

    def _get_ui_transform(
        self, size: tuple[float, float], data: PhiPlayingUIRect | PhiPlayingUIText
    ) -> tuple[tuple[float, float], tuple[float, float]]:
        pos = (
            size[0] * data["base_pos"][0]
            + size[0] * data["offset"][0][0]
            + size[1] * data["offset"][0][1],
            size[1] * data["base_pos"][1]
            + size[0] * data["offset"][1][0]
            + size[1] * data["offset"][1][1],
        )

        scale = (
            size[0] * data["size"][0][0] + size[1] * data["size"][0][1],
            size[0] * data["size"][1][0] + size[1] * data["size"][1][1],
        )

        return pos, scale

    def _render_text(
        self,
        renderer: Renderer,
        chart_size: tuple[float, float],
        screen_size: tuple[int, int],
        data: PhiPlayingUIText,
    ):
        if isinstance(data["display"], bool) and not data["display"]:
            return data

        if isinstance(data["display"], Callable) and not data["display"]():
            return data

        text = data["text"]
        if isinstance(text, str):
            current_text = text
        else:
            current_text = text()
        texture = data["texture"]

        if not texture or texture.text != current_text:
            if texture:
                texture.texture.release()

                del texture

            data["texture"] = texture = renderer.text_renderer.render_text(
                current_text, self._font_name
            )

        pos, scale = self._get_ui_transform(chart_size, data)

        renderer.render_texture(
            screen_size,
            texture,
            *pos,
            *scale,
            rotation=data["rotation"],
            anchor=data["anchor"],
            color=data["color"],
        )

        return data

    def _render_rect(
        self,
        renderer: Renderer,
        chart_size: tuple[float, float],
        screen_size: tuple[int, int],
        data: PhiPlayingUIRect,
    ):
        pos, scale = self._get_ui_transform(chart_size, data)

        renderer.render_rect(
            screen_size,
            *pos,
            *scale,
            rotation=data["rotation"],
            anchor=data["anchor"],
            color=data["color"],
        )

    def _render_progress_bar(
        self,
        time: float,
        renderer: Renderer,
        chart_size: tuple[float, float],
        screen_size: tuple[int, int],
        rect_data: dict[str, PhiPlayingUIRect],
    ):
        bar_width = chart_size[0] + self.BAR_WHITE_WIDTH * chart_size[1]
        progress = time / self.music_length

        data = rect_data["white"]
        white_pos, white_scale = self._get_ui_transform(chart_size, data)
        renderer.render_rect(
            screen_size,
            *white_pos,
            *white_scale,
            rotation=data["rotation"],
            anchor=(
                data["anchor"][0] - progress * bar_width / white_scale[0],
                data["anchor"][1],
            ),
            color=data["color"],
        )

        data = rect_data["gray"]
        gray_pos, gray_scale = self._get_ui_transform(chart_size, data)
        renderer.render_rect(
            screen_size,
            *gray_pos,
            progress * bar_width - white_scale[0],
            gray_scale[1],
            rotation=data["rotation"],
            anchor=data["anchor"],
            color=data["color"],
        )

    def render(
        self,
        time: float,
        renderer: Renderer,
        chart_size: tuple[float, float],
        screen_size: tuple[int, int],
    ):
        for _, data in self._texts.items():
            self._render_text(renderer, chart_size, screen_size, data)

        for data in self._pause_rects:
            self._render_rect(renderer, chart_size, screen_size, data)

        self._render_progress_bar(
            time, renderer, chart_size, screen_size, self._progress_bar_rects
        )

    def _get_combo_number_text(self):
        return str(self._judge.combo)

    def _get_combo_display(self):
        return self._judge.combo >= 3

    def _get_score_text(self):
        return str(round(self._judge.score)).zfill(self.SCORE_ZFILL_WIDTH)
