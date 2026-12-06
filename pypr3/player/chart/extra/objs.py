import struct
from collections import deque
from dataclasses import dataclass
from typing import Any, cast, Callable


import moderngl as mgl
from loguru import logger


from pypr3.player.chart import Chart
from pypr3.player.chart.rpe.easing import EASE_FUNCTIONS
from pypr3.player.chart.extra.model import *
from pypr3.player.chart.easing import clamp_ease
from pypr3.renderer import Renderer, ShaderRegistry


def init_bpm_list(bpm_list: list[BpmModel]) -> deque["BpmEvent"]:
    result: list[BpmEvent] = []

    sorted_list = sorted(bpm_list, key=lambda x: x.time.value)

    for index, model in enumerate(sorted_list):
        start_beat = model.time if index > 0 else Beat(0, 0, 1)
        end_beat = (
            sorted_list[index + 1].time
            if index < len(sorted_list) - 1
            else Beat(999999, 0, 1)
        )

        result.append(BpmEvent(start_beat=start_beat, end_beat=end_beat, bpm=model.bpm))

    return deque(result)


def convert_time(time: Beat, bpm_list: deque["BpmEvent"]) -> float:
    result = 0

    for bpm_event in bpm_list:
        if time.value >= bpm_event.end_beat.value:
            result += bpm_event.get_duration()
        else:
            result += bpm_event.get_time_at_beat(time)

            break

    return result


@dataclass
class BpmEvent:
    start_beat: Beat
    end_beat: Beat
    bpm: float

    def get_duration(self):
        return 60 / self.bpm * (self.end_beat.value - self.start_beat.value)

    def get_time_at_beat(self, beat: Beat):
        return 60 / self.bpm * (beat.value - self.start_beat.value)


def get_ease(event: VarAnimModel) -> Callable[[float], float]:
    return clamp_ease(
        EASE_FUNCTIONS[event.easingType], event.easingLeft, event.easingRight
    )


@dataclass
class VarAnim:
    start_time: float
    end_time: float
    start: VarType
    end: VarType
    ease_func: Callable[[float], float]

    def get_value(self, time: float) -> Any:
        if self.start_time == self.end_time:
            progress = 1.0
        else:
            progress = (time - self.start_time) / (self.end_time - self.start_time)
            progress = min(progress, 1.0)

        progress = max(progress, 0.0)

        try:
            ease_progress = self.ease_func(progress)
        except OverflowError:
            ease_progress = 0

        if isinstance(self.start, tuple) and isinstance(self.end, tuple):
            return tuple(
                (start + (end - start) * ease_progress).real
                for start, end in zip(self.start, self.end)
            )
        elif isinstance(self.start, float) and isinstance(self.end, float):
            return (self.start + (self.end - self.start) * ease_progress).real
        else:
            return self.start

    def get_is_start(self, time: float) -> bool:
        return time >= self.start_time

    def get_is_end(self, time: float) -> bool:
        return time >= self.end_time


@dataclass
class Effect:
    start_time: float
    end_time: float
    shader_file: str
    is_global: bool
    uniforms: dict[str, VarType | deque[VarAnim]]

    def update(self, time: float):
        shader = ShaderRegistry.get(self.shader_name)
        default_uniforms = ShaderRegistry.get_shader_uniform(self.shader_name)

        if not shader:
            return

        if self.now_uniforms is None:
            if not default_uniforms is None:
                self.now_uniforms = default_uniforms.copy()
            else:
                return

        for k, v in self.uniforms.items():
            if not k in shader:
                logger.warning(f"Uniform '{k}' not found in '{self.shader_name}'")
                continue

            if isinstance(v, deque):
                while v and time >= v[0].end_time:
                    v.popleft()

                if v and v[0].get_is_start(time):
                    self.now_uniforms[k] = v[0].get_value(time)
            else:
                self.now_uniforms[k] = v

    def __post_init__(self):
        self.shader_name = f"custom.{self.shader_file}"
        self.now_uniforms: dict[str, Any] | None = None


def init_var_value(value: VarType) -> VarType:
    if isinstance(value, tuple) and len(value) == 4:
        r, g, b, a = (i / 255 if isinstance(i, int) else i for i in value)
        return (r, g, b, a)
    else:
        return value


def init_var_anim(
    data: list[VarAnimModel], bpm_list: deque[BpmEvent]
) -> deque[VarAnim]:
    return deque(
        sorted(
            [
                VarAnim(
                    start_time=convert_time(i.startTime, bpm_list),
                    end_time=convert_time(i.endTime, bpm_list),
                    start=init_var_value(i.start),
                    end=init_var_value(i.end),
                    ease_func=get_ease(i),
                )
                for i in data
            ],
            key=lambda x: x.start_time,
        )
    )


def init_effects(data: list[EffectModel], bpm_list: deque[BpmEvent]) -> list[Effect]:
    return sorted(
        [
            Effect(
                start_time=convert_time(i.start, bpm_list),
                end_time=convert_time(i.end, bpm_list),
                shader_file=i.shader,
                is_global=i.is_global,
                uniforms={
                    k: (
                        v
                        if isinstance(v, (float, int, tuple))
                        else init_var_anim(v, bpm_list)
                    )
                    for k, v in i.vars.items()
                },
            )
            for i in data
        ],
        key=lambda x: x.start_time,
    )


class ExtraChart(Chart):
    def __init__(self, data: ExtraChartModel, offset: float = 0):
        self.offset = offset
        self.bpm_list = init_bpm_list(data.bpm)

        self.effects: list[Effect] = init_effects(data.effects, self.bpm_list)

        self.ping_pong_fbo1: mgl.Framebuffer | None = None
        self.ping_pong_fbo2: mgl.Framebuffer | None = None

        self._now_effects: list[Effect] = []
        self._now_global_effects: list[Effect] = []

    def _resize_fbo(
        self,
        renderer: Renderer,
        fbo: mgl.Framebuffer | None,
        size: tuple[int, int],
    ) -> mgl.Framebuffer:
        if fbo is None or fbo.size != size:
            if not fbo is None:
                fbo.release()

            new_fbo = renderer.create_frame_buffer(
                size,
                components=4,
                filter=(mgl.LINEAR, mgl.LINEAR),
                swizzle="RGB1",
                dtype="f1",
            )

            new_fbo.viewport = (0, 0, size[0], size[1])

            return new_fbo
        else:
            return fbo

    def update(
        self, time: float, chart_size: tuple[float, float], screen_size: tuple[int, int]
    ):
        chart_time = time - self.offset

        self._now_effects.clear()
        self._now_global_effects.clear()

        for effect in self.effects.copy():
            if effect.start_time <= chart_time < effect.end_time:
                effect.update(chart_time)
            elif chart_time >= effect.end_time:
                self.effects.remove(effect)
                continue
            elif chart_time < effect.start_time:
                break
            else:
                continue

            if effect.is_global:
                self._now_global_effects.append(effect)
            else:
                self._now_effects.append(effect)

    def _use_effects(
        self,
        time: float,
        renderer: Renderer,
        screen_size: tuple[int, int],
        effects: list[Effect],
    ):
        scissor = renderer.ctx.scissor
        renderer.ctx.scissor = None
        renderer.set_blend(False)

        self.ping_pong_fbo1 = self._resize_fbo(
            renderer, self.ping_pong_fbo1, screen_size
        )
        self.ping_pong_fbo2 = self._resize_fbo(
            renderer, self.ping_pong_fbo2, screen_size
        )

        source, target = self.ping_pong_fbo1, self.ping_pong_fbo2
        renderer.ctx.copy_framebuffer(source, renderer.ctx.screen)

        valid_effects = [
            e
            for e in effects
            if ShaderRegistry.get(e.shader_name) and not e.now_uniforms is None
        ]

        for index, effect in enumerate(valid_effects):
            shader = ShaderRegistry.get(effect.shader_name)

            if not shader or effect.now_uniforms is None:
                continue

            for k, v in effect.now_uniforms.items():
                try:
                    shader.set_uniform(k, v)
                except KeyError:
                    logger.warning(f"Uniform '{k}' not found in '{effect.shader_name}'")
                except TypeError, struct.error:
                    logger.warning(
                        f"Uniform '{k}' in '{effect.shader_name}' has an incompatible type, value: {v!r}"
                    )

            shader.set_uniform("screenTexture", 0)
            if "screenSize" in shader:
                shader.set_uniform("screenSize", screen_size)
            if "time" in shader:
                shader.set_uniform("time", time)

            if index == len(effects) - 1:
                renderer.ctx.screen.use()
            else:
                target.use()

            cast(mgl.Texture, source.color_attachments[0]).use(0)

            shader.render(mgl.TRIANGLE_STRIP)

            source, target = target, source

        renderer.set_blend(True)
        renderer.ctx.scissor = scissor

    def render(
        self,
        time: float,
        renderer: Renderer,
        chart_size: tuple[float, float],
        screen_size: tuple[int, int],
    ):
        self._use_effects(time, renderer, screen_size, self._now_effects)

    def render_after_ui(
        self,
        time: float,
        renderer: Renderer,
        chart_size: tuple[float, float],
        screen_size: tuple[int, int],
    ):

        self._use_effects(time, renderer, screen_size, self._now_global_effects)

    @classmethod
    def from_any(cls, data: Any) -> "ExtraChart":
        if isinstance(data, dict):
            return cls(data=ExtraChartModel.model_validate(data))
        else:
            raise TypeError(f"Expected dict, got {type(data).__name__}")

    def get_shader_assets(self) -> list[tuple[str, str]]:
        shaders: list[tuple[str, str]] = []
        for effect in self.effects:
            shaders.append((effect.shader_name, effect.shader_file))

        return list(dict.fromkeys(shaders))
