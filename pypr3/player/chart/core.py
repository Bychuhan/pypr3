from abc import ABC, abstractmethod
from typing import Any


from pypr3.renderer import Renderer
from pypr3.player.ui import PlayingUI


class Chart(ABC):
    @abstractmethod
    def update(
        self, time: float, chart_size: tuple[float, float], screen_size: tuple[int, int]
    ):
        pass

    @abstractmethod
    def render(
        self,
        time: float,
        renderer: Renderer,
        chart_size: tuple[float, float],
        screen_size: tuple[int, int],
    ):
        pass

    @classmethod
    @abstractmethod
    def from_any(cls, data: Any) -> "Chart":
        pass

    def init_ui(self, renderer: Renderer) -> PlayingUI | None:
        pass

    def render_after_ui(
        self,
        time: float,
        renderer: Renderer,
        chart_size: tuple[float, float],
        screen_size: tuple[int, int],
    ):
        pass

    def get_texture_assets(self) -> list[tuple[str, str]]:
        return []

    def get_sound_assets(self) -> list[tuple[str, str]]:
        return []

    def get_font_assets(self) -> list[tuple[str, str]]:
        return []

    def get_shader_assets(self) -> list[tuple[str, str]]:
        return []
