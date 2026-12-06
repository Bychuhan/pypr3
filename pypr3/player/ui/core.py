from abc import ABC, abstractmethod


from pypr3.renderer import Renderer
from pypr3.player.info import ChartInfo


class PlayingUI(ABC):
    @abstractmethod
    def __init__(self, renderer: Renderer):
        pass

    @abstractmethod
    def update(
        self, time: float, chart_size: tuple[float, float], screen_size: tuple[int, int]
    ):
        pass

    def set_info(self, info: ChartInfo):
        pass

    def set_music_length(self, length: float):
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
