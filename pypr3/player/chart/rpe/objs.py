import re
from dataclasses import dataclass, field
from typing import Any, Callable, cast
from collections import deque


import moderngl as mgl
from loguru import logger


from pypr3.player.chart import Chart
from pypr3.player.chart.judge import Judge
from pypr3.player.chart.hit import Hit, HIT_GRID_SIZE, HIT_SIZE
from pypr3.player.chart.rpe.model import *
from pypr3.player.chart.rpe.easing import EASE_FUNCTIONS
from pypr3.player.chart.easing import clamp_ease, CubicBezier, zero
from pypr3.player.chart.note import NoteRenderable
from pypr3.player.ui.phi import PhiPlayingUI
from pypr3.utils import rotate_translate
from pypr3.renderer import Renderer, TextureRegistry
from pypr3.renderer.text import TextTexture
from pypr3.renderer.gif import GifTexture
from pypr3.audio import SoundRegistry

RPEN_RPE_VERSION = 200
CLAMP_EVENT_PROGRESS_RPE_VERSION = 200

RPE_SCREEN_WIDTH = 1350
RPE_SCREEN_HEIGHT = 900
SPEED_HEIGHT = 120 / RPE_SCREEN_HEIGHT

LINE_WIDTH = 4000 / RPE_SCREEN_WIDTH
LINE_HEIGHT = 5 / RPE_SCREEN_HEIGHT
LINE_DEFAULT_COLOR = (1, 1, 1)

DEFAULT_FONT_NAME = "default"
RPE_DEFAULT_FONT_FILES = ("cmdysj", "cmdysj.ttf")
RPE_FONT_SIZE = 50

NOTE_Z_ORDER = 1000
NOTE_COVER_FP = -1e-3

BLOCK_APPEAR_TIME = 0.5


def init_bpm_list(bpm_list: list[BpmModel]) -> deque["BpmEvent"]:
    result: list[BpmEvent] = []

    sorted_list = sorted(bpm_list, key=lambda x: x.startTime.value)

    for index, model in enumerate(sorted_list):
        start_beat = model.startTime if index > 0 else Beat(0, 0, 1)
        end_beat = (
            sorted_list[index + 1].startTime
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


def convert_normal_event_value(value: float, event_type: "EventType") -> float:
    match event_type:
        case EventType.MOVEX:
            return value / RPE_SCREEN_WIDTH
        case EventType.MOVEY:
            return value / RPE_SCREEN_HEIGHT
        case EventType.ROTATE | EventType.BLOCK_ROTATE:
            return -value
        case EventType.ALPHA:
            return value / 255
        case EventType.SPEED:
            return value * SPEED_HEIGHT
        case EventType.PAINT:
            return value / RPE_SCREEN_HEIGHT
        case _:
            return value


def convert_event_value(value: Any, event_type: "EventType") -> Any:
    if event_type == EventType.COLOR:
        return tuple([i / 255 for i in value])
    elif event_type == EventType.TEXT:
        return value
    else:
        return convert_normal_event_value(value, event_type)


def get_ease(
    event: NormalEventModel | ColorEventModel | TextEventModel,
) -> Callable[[float], float]:
    if event.bezier == 1:
        return CubicBezier(*event.bezierPoints)
    else:
        return clamp_ease(
            EASE_FUNCTIONS[event.easingType], event.easingLeft, event.easingRight
        )


def init_events(
    events: (
        list[NormalEventModel]
        | list[MoveXEventModel]
        | list[ColorEventModel]
        | list[TextEventModel]
    ),
    bpm_list: deque["BpmEvent"],
    event_type: "EventType",
    rpe_version: int = DEFAULT_RPE_VERSION,
):
    match event_type:
        case EventType.COLOR:
            event_object = ColorEvent
        case EventType.TEXT:
            event_object = TextEvent
        case EventType.GIF:
            event_object = GifEvent
        case _:
            event_object = Event

    result: list[Any] = []
    for event in sorted(events, key=lambda x: x.startTime.value):
        kwargs: dict[str, Any] = {
            "start_time": convert_time(event.startTime, bpm_list),
            "end_time": convert_time(event.endTime, bpm_list),
            "start": convert_event_value(event.start, event_type),
            "end": convert_event_value(event.end, event_type),
            "ease_func": get_ease(event),
            "clamp_progress": rpe_version >= CLAMP_EVENT_PROGRESS_RPE_VERSION,
        }

        if isinstance(event, TextEventModel):
            if event.font and event.font not in RPE_DEFAULT_FONT_FILES:
                kwargs["font_name"] = f"custom.{event.font}"
                kwargs["font_file"] = event.font

        result.append(event_object(**kwargs))

    return deque(result)


def init_block_transform_events(
    events: list[BlockTransformEventModel],
    bpm_list: deque["BpmEvent"],
    event_type: "EventType",
    rpe_version: int = DEFAULT_RPE_VERSION,
):
    result: list[BlockTransformEvent] = []
    last: BlockTransformEvent | None = None
    for data in sorted(events, key=lambda x: x.startTime.value):
        event = BlockTransformEvent(
            start_time=convert_time(data.startTime, bpm_list),
            end_time=convert_time(data.endTime, bpm_list),
            start=convert_event_value(data.transformStart or data.start, event_type),
            end=convert_event_value(data.transformEnd or data.end, event_type),
            ease_func=get_ease(data),
            clamp_progress=True,
            anchor=(
                data.anchor.x / RPE_SCREEN_WIDTH,
                data.anchor.y / RPE_SCREEN_HEIGHT,
            ),
        )

        if last and last.start != event.end:
            result.append(
                BlockTransformEvent(
                    start_time=last.end_time,
                    end_time=event.start_time,
                    start=last.end,
                    end=event.start,
                    ease_func=zero,
                    clamp_progress=True,
                    anchor=last.anchor,
                )
            )

        result.append(event)

        last = event

    return deque(result)


def init_speed_events(
    events: list[NormalEventModel],
    bpm_list: deque["BpmEvent"],
    rpe_version: int = DEFAULT_RPE_VERSION,
) -> deque["SpeedEvent"]:
    result: list[SpeedEvent] = []

    fp: float = 0  # Floor position

    for index, data in enumerate(sorted(events, key=lambda x: x.startTime.value)):
        if index == 0:
            event = SpeedEvent(
                start_time=convert_time(Beat(-999999, 0, 1), bpm_list),
                end_time=convert_time(data.startTime, bpm_list),
                start=convert_event_value(data.start, EventType.SPEED),
                end=convert_event_value(data.start, EventType.SPEED),
                ease_func=EASE_FUNCTIONS[EaseType.LINEAR],
                fp_offset=fp,
                clamp_progress=rpe_version >= CLAMP_EVENT_PROGRESS_RPE_VERSION,
            )

            result.append(event)

            fp += event.get_event_fp()

        event = SpeedEvent(
            start_time=convert_time(data.startTime, bpm_list),
            end_time=convert_time(data.endTime, bpm_list),
            start=convert_event_value(data.start, EventType.SPEED),
            end=convert_event_value(data.end, EventType.SPEED),
            ease_func=clamp_ease(
                EASE_FUNCTIONS[data.easingType], data.easingLeft, data.easingRight
            ),
            fp_offset=fp,
            clamp_progress=rpe_version >= CLAMP_EVENT_PROGRESS_RPE_VERSION,
        )

        result.append(event)

        fp += event.get_event_fp()

        next_beat = (
            Beat(999999, 0, 1)
            if index == len(events) - 1
            else events[index + 1].startTime
        )

        if next_beat.value > data.endTime.value:
            event = SpeedEvent(
                start_time=convert_time(data.endTime, bpm_list),
                end_time=convert_time(next_beat, bpm_list),
                start=convert_event_value(data.end, EventType.SPEED),
                end=convert_event_value(data.end, EventType.SPEED),
                ease_func=EASE_FUNCTIONS[EaseType.LINEAR],
                fp_offset=fp,
                clamp_progress=rpe_version >= CLAMP_EVENT_PROGRESS_RPE_VERSION,
            )

            result.append(event)

            fp += event.get_event_fp()

    return deque(result)


def init_notes(line: "Line", notes: list[NoteModel]) -> list[list["Note"]]:
    all_notes = [Note(line, note) for note in notes]

    speed_groups: dict[float, list[Note]] = {}
    for note in all_notes:
        speed_groups.setdefault(note.speed, []).append(note)

    return [sorted(group, key=lambda x: x.fp) for group in (speed_groups.values())]


@dataclass
class BpmEvent:
    start_beat: Beat
    end_beat: Beat
    bpm: float

    def get_duration(self):
        return 60 / self.bpm * (self.end_beat.value - self.start_beat.value)

    def get_time_at_beat(self, beat: Beat):
        return 60 / self.bpm * (beat.value - self.start_beat.value)


@dataclass
class Event:
    start_time: float
    end_time: float
    start: Any
    end: Any
    ease_func: Callable[[float], float]
    clamp_progress: bool = False

    def get_value(self, time: float) -> Any:
        if self.start_time == self.end_time:
            progress = 1.0
        else:
            progress = (time - self.start_time) / (self.end_time - self.start_time)
            progress = min(progress, 1.0)

        if self.clamp_progress:
            progress = max(progress, 0.0)

        try:
            ease_progress = self.ease_func(progress)
        except OverflowError:
            ease_progress = 0

        return (self.start + (self.end - self.start) * ease_progress).real

    def get_is_start(self, time: float) -> bool:
        return time >= self.start_time

    def get_is_end(self, time: float) -> bool:
        return time >= self.end_time


@dataclass
class GifEvent(Event):
    def get_value(self, time: float) -> Any:
        if not self.start_time <= time < self.end_time:
            return None

        return super().get_value(time)


@dataclass
class ColorEvent(Event):
    start: tuple[float, float, float]
    end: tuple[float, float, float]

    def get_value(self, time: float) -> tuple[float, float, float]:
        if self.start_time == self.end_time:
            progress = 1.0
        else:
            progress = (time - self.start_time) / (self.end_time - self.start_time)
            progress = min(progress, 1.0)

        if self.clamp_progress:
            progress = max(progress, 0.0)

        try:
            ease_progress = self.ease_func(progress)
        except OverflowError:
            ease_progress = 0

        r = self.start[0] + (self.end[0] - self.start[0]) * ease_progress
        g = self.start[1] + (self.end[1] - self.start[1]) * ease_progress
        b = self.start[2] + (self.end[2] - self.start[2]) * ease_progress

        return (r.real, g.real, b.real)


def extract_leading_number(s: str) -> float | None:
    match = re.match(r"^[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?", s)
    if match:
        return float(match.group())

    return None


@dataclass
class TextEvent(Event):
    start: str
    end: str
    font_name: str = DEFAULT_FONT_NAME
    font_file: str = "none"
    _texts: list[str] = field(default_factory=lambda: [])
    _is_number: bool = False
    _is_int: bool = False
    _start_number: float = 0
    _end_number: float = 0

    def __post_init__(self):
        self._texts = []

        if self.start == self.end:
            return

        is_number = "%P%" in self.start and "%P%" in self.end

        if is_number:
            self.start = self.start.replace("%P%", "")
            self.end = self.end.replace("%P%", "")

            self._is_number = True

            self._start_number = extract_leading_number(self.start) or self.end_time
            self._end_number = extract_leading_number(self.end) or 0

            self._is_int = (
                self._start_number.is_integer() and self._end_number.is_integer()
            )

            return

        if self.start.startswith(self.end):
            start_text = self.end
            end_text = self.start
            reverse = True
        elif self.end.startswith(self.start):
            start_text = self.start
            end_text = self.end
            reverse = False
        else:
            self.start = self.start.replace("%P%", "")
            self.end = self.end.replace("%P%", "")

            return

        change_text = end_text[len(start_text) :]

        if len(change_text) <= 1:
            return

        for _ in range(len(change_text[0].encode("utf-8", "replace"))):
            self._texts.append(start_text)

        text = start_text
        for index, char in enumerate(change_text):
            text += char

            if index < len(change_text) - 1:
                next_char = change_text[index + 1]

                for _ in range(len(next_char.encode("utf-8", "replace"))):
                    self._texts.append(text)

        self._texts.append(end_text)

        if reverse:
            self._texts = self._texts[::-1]

    def get_value(self, time: float) -> str:
        if time < self.start_time:
            return ""

        if time >= self.end_time:
            return self.end

        if self._texts or self._is_number:
            if self.start_time == self.end_time:
                progress = 1.0
            else:
                progress = (time - self.start_time) / (self.end_time - self.start_time)

            if self.clamp_progress:
                progress = max(progress, 0.0)

            try:
                ease_progress = self.ease_func(progress)
            except OverflowError:
                ease_progress = 0

            if self._is_number:
                number = (
                    self._start_number
                    + (self._end_number - self._start_number) * ease_progress
                )

                return str(int(number) if self._is_int else round(number, 3))
            else:
                ease_progress = max(min(ease_progress, 1), 0)

                return self._texts[int(ease_progress * (len(self._texts) - 1))]

        return self.start


@dataclass
class BlockTransformEvent(Event):
    anchor: tuple[float, float] = (0, 0)

    def get_value(self, time: float) -> Any:
        if self.start_time == self.end_time:
            progress = 1.0
        else:
            progress = (time - self.start_time) / (self.end_time - self.start_time)
            progress = min(progress, 1.0)

        if self.clamp_progress:
            progress = max(progress, 0.0)

        try:
            ease_progress = self.ease_func(progress)
        except OverflowError:
            ease_progress = 0

        return (self.start + (self.end - self.start) * ease_progress).real

    def get_is_start(self, time: float) -> bool:
        return time >= self.start_time

    def get_is_end(self, time: float) -> bool:
        return time >= self.end_time


@dataclass
class SpeedEvent(Event):
    start: float
    end: float
    fp_offset: float = 0

    _samples: int = 64
    _times: list[float] = field(default_factory=lambda: [])
    _fps: list[float] = field(default_factory=lambda: [])
    _is_linear: bool = True

    def __post_init__(self):
        self._is_linear = self.ease_func == EASE_FUNCTIONS[EaseType.LINEAR]

        if self._is_linear:
            return

        dt = (self.end_time - self.start_time) / self._samples

        cumulative = 0.0
        prev_v = self.get_value(self.start_time)

        for i in range(self._samples + 1):
            t = self.start_time + i * dt
            v = self.get_value(t)

            if i > 0:
                cumulative += (prev_v + v) * dt / 2

            self._times.append(t)
            self._fps.append(cumulative)

            prev_v = v

    def get_fp(self, time: float) -> Any:
        if time <= self.start_time:
            return self.fp_offset
        if time >= self.end_time:
            return self.fp_offset + self.get_event_fp()

        if self._is_linear:
            if self.start_time == self.end_time:
                return self.fp_offset
            else:
                progress = (time - self.start_time) / (self.end_time - self.start_time)
                progress = min(progress, 1.0)

            if self.clamp_progress:
                progress = max(progress, 0.0)

            top = self.start + (self.end - self.start) * progress

            return self.fp_offset + (self.start + top) * (time - self.start_time) / 2
        else:
            dt = (self.end_time - self.start_time) / self._samples
            idx = int((time - self.start_time) / dt)
            idx = min(idx, self._samples - 1)

            t0 = self._times[idx]
            t1 = self._times[idx + 1]
            fp0 = self._fps[idx]
            fp1 = self._fps[idx + 1]

            if t1 == t0:
                return self.fp_offset + fp0

            ratio = (time - t0) / (t1 - t0)

            return self.fp_offset + fp0 + (fp1 - fp0) * ratio

    def get_event_fp(self) -> float:
        if self._is_linear:
            return (self.start + self.end) * (self.end_time - self.start_time) / 2
        else:
            return self._fps[-1]

    def get_is_start(self, time: float) -> bool:
        return time >= self.start_time

    def get_is_end(self, time: float) -> bool:
        return time >= self.end_time


class Line:
    def __init__(
        self,
        data: JudgeLineModel,
        bpm_list: deque[BpmEvent],
        rpe_version: int = DEFAULT_RPE_VERSION,
    ) -> None:
        self.bpm_factor = data.bpmfactor
        self.bpm_list = deque(
            [
                BpmEvent(
                    start_beat=event.start_beat,
                    end_beat=event.end_beat,
                    bpm=event.bpm / self.bpm_factor if self.bpm_factor else 0,
                )
                for event in bpm_list
            ]
        )

        self._rpe_version = rpe_version

        self.x_events = [
            init_events(
                layer.moveXEvents, self.bpm_list, EventType.MOVEX, self._rpe_version
            )
            for layer in data.eventLayers
            if layer and layer.moveXEvents
        ]
        self.y_events = [
            init_events(
                layer.moveYEvents, self.bpm_list, EventType.MOVEY, self._rpe_version
            )
            for layer in data.eventLayers
            if layer and layer.moveYEvents
        ]
        self.rotate_events = [
            init_events(
                layer.rotateEvents, self.bpm_list, EventType.ROTATE, self._rpe_version
            )
            for layer in data.eventLayers
            if layer and layer.rotateEvents
        ]
        self.alpha_events = [
            init_events(
                layer.alphaEvents, self.bpm_list, EventType.ALPHA, self._rpe_version
            )
            for layer in data.eventLayers
            if layer and layer.alphaEvents
        ]
        self.speed_events = [
            init_speed_events(layer.speedEvents, self.bpm_list, self._rpe_version)
            for layer in data.eventLayers
            if layer and layer.speedEvents
        ]

        self.x_scale_events = [
            init_events(layer, self.bpm_list, EventType.SCALEX, self._rpe_version)
            for layer in [data.extended.scaleXEvents]
            if layer
        ]
        self.y_scale_events = [
            init_events(layer, self.bpm_list, EventType.SCALEY, self._rpe_version)
            for layer in [data.extended.scaleYEvents]
            if layer
        ]
        self.color_events = [
            init_events(layer, self.bpm_list, EventType.COLOR, self._rpe_version)
            for layer in [data.extended.colorEvents]
            if layer
        ]
        self.text_events: list[deque[TextEvent]] = [
            init_events(layer, self.bpm_list, EventType.TEXT, self._rpe_version)
            for layer in [data.extended.textEvents]
            if layer
        ]
        self.gif_events: list[deque[GifEvent]] = [
            init_events(layer, self.bpm_list, EventType.GIF, self._rpe_version)
            for layer in [data.extended.gifEvents]
            if layer
        ]

        self.note_groups = init_notes(
            self, [note for note in data.notes if note.type != NoteType.HOLD]
        )
        self.hold_groups = init_notes(
            self, [note for note in data.notes if note.type == NoteType.HOLD]
        )
        self.is_cover = data.isCover == 1

        self.x: float = 0
        self.y: float = 0
        self.rotation: float = 0
        self.alpha: float = 0
        self.current_fp: float = 0

        self.x_scale: float = 1
        self.y_scale: float = 1
        self.color: tuple[float, float, float] = LINE_DEFAULT_COLOR

        self.is_text = bool(self.text_events)
        self.text: str | None = ""
        self.text_texture: TextTexture | None = None
        self.font_name = DEFAULT_FONT_NAME

        self.father_index: int = data.father
        self.father_line: Line | None = None
        self.rotate_with_father: bool = data.rotateWithFather

        self.texture_file = data.Texture
        self.has_texture = self.texture_file != "line.png"
        self.texture_name = (
            f"line.custom.{self.texture_file}" if self.has_texture else "none"
        )

        self.gif_start_time: float = 0
        self.gif_frame: int = 0
        self.last_gif_progress: float | None = None

        self.anchor = data.anchor
        self.z_order = data.zOrder

        self.attach_ui_id = data.attachUI

        self.is_updated: bool = False

        self.hits: list[Hit] = []

    def post_init(self, lines: list["Line"]):
        if self.father_index != -1:
            self.father_line = lines[self.father_index]

    def _update_events(
        self,
        time: float,
        event_layers: (
            list[deque[Event]]
            | list[deque[ColorEvent]]
            | list[deque[SpeedEvent]]
            | list[deque[TextEvent]]
            | list[deque[GifEvent]]
        ),
        default_value: Any = 0,
    ) -> Any:
        value = default_value

        for events in event_layers:
            while (
                len(events) >= 2
                and time >= events[1].start_time
                and (
                    time >= events[0].end_time or not isinstance(events[0], SpeedEvent)
                )
            ):
                events.popleft()

            if events:
                if isinstance(events[0], ColorEvent):
                    event_value = events[0].get_value(time)
                    value: Any = (
                        value[0] + event_value[0],
                        value[1] + event_value[1],
                        value[2] + event_value[2],
                    )
                elif isinstance(events[0], SpeedEvent):
                    value += events[0].get_fp(time)
                elif isinstance(events[0], TextEvent):
                    value += events[0].get_value(time)
                elif isinstance(events[0], GifEvent):
                    value = events[0].get_value(time)
                else:
                    value += events[0].get_value(time)

        return value

    def _update_notes(self, time: float):
        for group in self.hold_groups.copy():
            for note in group.copy():
                if note.update(time):
                    group.remove(note)

                if note.should_spawn_hit:
                    self.hits.append(
                        Hit(
                            x=note.x_pos,
                            y=note.hit_y,
                            start_time=note.hit_time,
                            line_x=self.x,
                            line_y=self.y,
                            line_r=self.rotation,
                            color=note.hit_color,
                        )
                    )

                if note.base_fp * note.base_speed > 2:  # TODO
                    break

            if not group:
                self.hold_groups.remove(group)

        for group in self.note_groups.copy():
            for note in group.copy():
                if note.update(time):
                    group.remove(note)

                if note.should_spawn_hit:
                    self.hits.append(
                        Hit(
                            x=note.x_pos,
                            y=note.hit_y,
                            start_time=note.hit_time,
                            line_x=self.x,
                            line_y=self.y,
                            line_r=self.rotation,
                            color=note.hit_color,
                        )
                    )

                if note.base_fp * note.base_speed > 2:  # TODO
                    break

            if not group:
                self.note_groups.remove(group)

    def _update_hits(self, time: float):
        for hit in self.hits.copy():
            if hit.update(time):
                self.hits.remove(hit)

    def render_holds(
        self,
        renderer: Renderer,
        chart_size: tuple[float, float],
        screen_size: tuple[int, int],
    ):
        if self.alpha < 0:
            return

        for group in self.hold_groups:
            for note in group:
                if note.base_fp * note.base_speed > 2:  # TODO
                    break

                note.render(renderer, chart_size, screen_size)

    def render_notes(
        self,
        renderer: Renderer,
        chart_size: tuple[float, float],
        screen_size: tuple[int, int],
    ):
        if self.alpha < 0:
            return

        for group in self.note_groups:
            for note in group:
                if note.base_fp * note.base_speed > 2:  # TODO
                    break

                note.render(renderer, chart_size, screen_size)

    def render_hits(
        self,
        renderer: Renderer,
        chart_size: tuple[float, float],
        screen_size: tuple[int, int],
    ):
        for hit in self.hits.copy():
            hit.render(renderer, chart_size, screen_size)

    def get_fp(self, time: float):  # Get floor position
        result: float = 0

        for layer in self.speed_events:
            first, last = 0, len(layer) - 1

            mid = 0
            while first <= last:
                mid = (first + last) // 2
                event = layer[mid]

                if event.start_time <= time < event.end_time:
                    result += event.get_fp(time)

                    break
                elif event.start_time > time:
                    last = mid - 1
                else:  # time >= event.end_time
                    first = mid + 1
            else:
                result += layer[-1].get_fp(time)

        return result

    def update(
        self, time: float, chart_size: tuple[float, float], screen_size: tuple[int, int]
    ):
        if self.is_updated:
            return

        if self.x_events:
            self.x = self._update_events(time, self.x_events)
        if self.y_events:
            self.y = self._update_events(time, self.y_events)
        if self.rotate_events:
            self.rotation = self._update_events(time, self.rotate_events)

        if self.father_line:
            self.father_line.update(time, chart_size, screen_size)

            w, h = chart_size

            self.x, self.y = rotate_translate(
                self.father_line.x * w,
                self.father_line.y * h,
                self.father_line.rotation,
                self.x * w,
                self.y * h,
            )
            self.x /= w
            self.y /= h

            if self.rotate_with_father:
                self.rotation += self.father_line.rotation

        if self.alpha_events:
            self.alpha = self._update_events(time, self.alpha_events)
        if self.speed_events:
            self.current_fp = self._update_events(time, self.speed_events)

        if self.x_scale_events:
            self.x_scale = self._update_events(time, self.x_scale_events)
        if self.y_scale_events:
            self.y_scale = self._update_events(time, self.y_scale_events)
        if self.color_events:
            self.color = self._update_events(time, self.color_events, (0, 0, 0))
        if self.text_events:
            self.text = self._update_events(time, self.text_events, "")
            self.font_name = self.text_events[0][0].font_name

        if self.has_texture:
            texture = TextureRegistry.get(self.texture_name)

            if isinstance(texture, GifTexture):
                gif_progress = None
                if self.gif_events:
                    gif_progress = self._update_events(time, self.gif_events, None)

                if gif_progress is None:
                    if not self.last_gif_progress is None:
                        self.gif_start_time = (
                            time - self.last_gif_progress * texture.duration
                        )

                    gif_time = time - self.gif_start_time
                else:
                    gif_time = gif_progress * texture.duration
                self.gif_frame = texture.get_frame(gif_time)

                self.last_gif_progress = gif_progress

        self._update_notes(time)

        self._update_hits(time)

        self.is_updated = True

    def render(
        self,
        renderer: Renderer,
        chart_size: tuple[float, float],
        screen_size: tuple[int, int],
    ):
        if self.alpha <= 0:
            return

        w, h = chart_size

        if self.is_text and not self.text is None:
            need_rerender = (
                self.text_texture is None or self.text != self.text_texture.text
            )
            if need_rerender:
                if not self.text_texture is None:
                    self.text_texture.texture.release()

                try:
                    self.text_texture = renderer.text_renderer.render_text(
                        self.text, self.font_name
                    )
                except:
                    self.text_texture = renderer.text_renderer.render_text(
                        self.text, DEFAULT_FONT_NAME
                    )

            if self.text_texture and self.text:
                text_scale = (
                    (RPE_FONT_SIZE / self.text_texture.font_size)
                    * h
                    / RPE_SCREEN_HEIGHT
                )

                renderer.render_texture(
                    screen_size=screen_size,
                    texture=self.text_texture,
                    x=self.x * w,
                    y=self.y * h,
                    w_scale=text_scale * self.x_scale,
                    h_scale=text_scale * self.y_scale,
                    rotation=self.rotation,
                    anchor=self.anchor,
                    color=(*self.color, self.alpha),
                )

            return

        if self.attach_ui_id != AttachUIId.NONE:
            return

        if self.has_texture:
            texture = TextureRegistry.get(self.texture_name)
            texture_scale = h / RPE_SCREEN_HEIGHT

            if texture:
                renderer.render_texture(
                    screen_size=screen_size,
                    texture=texture,
                    x=self.x * w,
                    y=self.y * h,
                    w_scale=texture_scale * self.x_scale,
                    h_scale=texture_scale * self.y_scale,
                    rotation=self.rotation,
                    anchor=self.anchor,
                    color=(*self.color, self.alpha),
                    gif_frame=self.gif_frame,
                )

        else:
            renderer.render_rect(
                screen_size=screen_size,
                x=self.x * w,
                y=self.y * h,
                width=LINE_WIDTH * w * self.x_scale,
                height=LINE_HEIGHT * h * self.y_scale,
                rotation=self.rotation,
                anchor=self.anchor,
                color=(*self.color, self.alpha),
            )


class Note(NoteRenderable):
    _HITSOUND_MAP: dict[NoteType, str] = {
        NoteType.TAP: "hitsound.tap",
        NoteType.DRAG: "hitsound.drag",
        NoteType.HOLD: "hitsound.hold",
        NoteType.FLICK: "hitsound.flick",
    }

    _NORMAL_TEXTURE_MAP: dict[NoteType, tuple[str, str, str]] = {
        NoteType.TAP: ("note.tap", "none", "none"),
        NoteType.DRAG: ("note.drag", "none", "none"),
        NoteType.HOLD: ("note.hold.head", "note.hold.body", "note.hold.tail"),
        NoteType.FLICK: ("note.flick", "none", "none"),
    }

    _HIGHLIGHT_TEXTURE_MAP: dict[NoteType, tuple[str, str, str]] = {
        NoteType.TAP: ("note.tap.hl", "none", "none"),
        NoteType.DRAG: ("note.drag.hl", "none", "none"),
        NoteType.HOLD: ("note.hold.head.hl", "note.hold.body.hl", "note.hold.tail.hl"),
        NoteType.FLICK: ("note.flick.hl", "none", "none"),
    }

    def __init__(self, line: Line, data: NoteModel) -> None:
        super().__init__()

        self.line = line

        self.type: NoteType = data.type
        self.time = convert_time(data.startTime, self.line.bpm_list)
        self.end_time = convert_time(data.endTime, self.line.bpm_list)
        self.x_pos = data.positionX / RPE_SCREEN_WIDTH
        self.is_above = data.above == 1
        self.y_offset = data.yOffset / RPE_SCREEN_HEIGHT

        self.direction = 1 if self.is_above else -1

        self.base_speed = data.speed
        self.speed: float = self.base_speed * self.direction

        self.fp = self.line.get_fp(self.time) + self.y_offset
        self.base_fp = self.fp
        self.current_fp = self.base_fp * self.speed
        if self.type == NoteType.HOLD:
            self.end_fp = self.line.get_fp(self.end_time) + self.y_offset
            self.length = (self.end_fp - self.fp) * self.speed
            self.base_end_fp = self.end_fp
            self.current_end_fp = self.base_end_fp * self.speed
        else:
            self.end_fp = 0
            self.length = 0
            self.base_end_fp = 0
            self.current_end_fp = 0

        self.is_hited: bool = False
        self.is_real = not data.isFake

        self.width = data.size
        self.visible_time = self.time - data.visibleTime
        self.is_visible = False
        self.color: tuple[float, float, float, float] = (
            data.tint[0] / 255,
            data.tint[1] / 255,
            data.tint[2] / 255,
            data.alpha / 255,
        )
        self.hit_color: tuple[float, float, float] = (
            data.tintHitEffects[0] / 255,
            data.tintHitEffects[1] / 255,
            data.tintHitEffects[2] / 255,
        )

        self.should_spawn_hit: bool = False
        self.hit_time: float = 0
        self.hold_next_spawn_hit_time = self.time + 0.15  # TODO
        self.hit_y = self.y_offset * self.speed

        self.has_custom_hitsound = not data.hitsound is None
        self.hitsound_file = data.hitsound if not data.hitsound is None else "none"
        self.hitsound_name = (
            f"hitsound.custom.{self.hitsound_file}"
            if self.has_custom_hitsound
            else self._HITSOUND_MAP.get(self.type, "none")
        )

    def update(self, time: float) -> bool:
        self.should_spawn_hit = False

        if time >= self.visible_time:
            self.is_visible = True

        if self.type == NoteType.HOLD:
            self.base_end_fp = self.end_fp - self.line.current_fp
            self.current_end_fp = self.base_end_fp * self.speed

        if time >= self.time:
            self.base_fp = self.y_offset
            self.current_fp = self.y_offset * self.speed

            if not self.is_hited:
                self.is_hited = True

                if self.is_real:
                    hitsound = SoundRegistry.get(self.hitsound_name)
                    if hitsound:
                        hitsound.play()

                    self.should_spawn_hit = True
                    self.hit_time = self.time

            if self.type == NoteType.HOLD and time < self.end_time:
                self.length = self.current_end_fp - self.current_fp

                if self.is_real and time >= self.hold_next_spawn_hit_time:
                    self.should_spawn_hit = True
                    self.hit_time = self.hold_next_spawn_hit_time

                    self.hold_next_spawn_hit_time += 0.15  # TODO

                return False
            else:
                if self.judge and self.is_real:
                    self.judge.judge(0)

                return True
        else:
            self.base_fp = self.fp - self.line.current_fp
            self.current_fp = self.base_fp * self.speed

        return False

    def render(
        self,
        renderer: Renderer,
        chart_size: tuple[float, float],
        screen_size: tuple[int, int],
    ) -> None:
        cover_fp = self.base_end_fp if self.type == NoteType.HOLD else self.base_fp
        if self.line.is_cover and cover_fp < NOTE_COVER_FP and not self.is_hited:
            return
        if self.base_fp * self.base_speed > 2:  # TODO
            return
        if not self.is_visible:
            return

        if not self.textures:
            return

        w, h = chart_size
        x, y = rotate_translate(
            self.line.x * w,
            self.line.y * h,
            self.line.rotation,
            self.x_pos * w,
            self.current_fp * h,
        )

        if self.type == NoteType.HOLD:
            self._render_hold(renderer, chart_size, screen_size, x, y)
        else:
            self._render_texture(
                renderer,
                chart_size,
                screen_size,
                0,
                x,
                y,
                w_scale=self.width,
                color=self.color,
                rotation=self.line.rotation,
            )

    def _render_hold(
        self,
        renderer: Renderer,
        chart_size: tuple[float, float],
        screen_size: tuple[int, int],
        x: float,
        y: float,
    ) -> None:
        w, h = chart_size

        # Head
        if not self.is_hited:
            if not self._render_texture(
                renderer,
                chart_size,
                screen_size,
                0,
                x,
                y,
                w_scale=self.width,
                h_scale=self.direction,
                rotation=self.line.rotation,
                color=self.color,
                anchor=(0.5, 1),
            ):
                return

        # Body
        tex_w, _ = self._texture_sizes[1]
        if not self._render_texture(
            renderer,
            chart_size,
            screen_size,
            1,
            x,
            y,
            w_scale=self.width,
            h_scale=self.length * h,
            rotation=self.line.rotation,
            color=self.color,
            anchor=(0.5, 0),
            size_override=(round(tex_w * w), 1),
        ):
            return

        # Tail
        end_x, end_y = rotate_translate(x, y, self.line.rotation, 0, self.length * h)
        self._render_texture(
            renderer,
            chart_size,
            screen_size,
            2,
            end_x,
            end_y,
            w_scale=self.width,
            color=self.color,
            h_scale=self.direction,
            rotation=self.line.rotation,
            anchor=(0.5, 0),
        )


@dataclass
class ActiveInterval:
    start_time: float
    end_time: float
    ready_flash: float

    def is_end(self, time: float):
        return time >= self.end_time

    def is_active(self, time: float):
        return self.start_time <= time < self.end_time

    def is_ready(self, time: float):
        return self.start_time - self.ready_flash <= time < self.start_time


def init_active_intervals(
    intervals: list[BlockActiveIntervalModel], bpm_list: deque[BpmEvent]
) -> deque[ActiveInterval]:
    return deque(
        sorted(
            [
                ActiveInterval(
                    start_time=convert_time(interval.startTime, bpm_list),
                    end_time=convert_time(interval.endTime, bpm_list),
                    ready_flash=interval.readyFlash,
                )
                for interval in intervals
            ],
            key=lambda x: x.start_time,
        )
    )


class Block:
    def __init__(
        self,
        data: BlockAreaModel,
        bpm_list: deque[BpmEvent],
        rpe_version: int = DEFAULT_RPE_VERSION,
    ) -> None:
        top_right = data.bottomLeft
        bottom_left = data.topRight

        self.base_width = abs(top_right.x - bottom_left.x) / RPE_SCREEN_WIDTH
        self.base_height = abs(top_right.y - bottom_left.y) / RPE_SCREEN_HEIGHT
        self.base_x = (top_right.x + bottom_left.x) / 2 / RPE_SCREEN_WIDTH
        self.base_y = (top_right.y + bottom_left.y) / 2 / RPE_SCREEN_HEIGHT

        self.appear_time = convert_time(data.appearTime, bpm_list)
        self.disappear_time = convert_time(data.disappearTime, bpm_list)

        self.active_intervals = init_active_intervals(data.activeIntervals, bpm_list)

        self.is_invert = data.isInvert

        self.move_x_events: deque[Event] = init_events(
            data.moveXEvents, bpm_list, EventType.MOVEX, rpe_version
        )
        self.move_y_events: deque[Event] = init_events(
            data.moveYEvents, bpm_list, EventType.MOVEY, rpe_version
        )
        self.rotate_events: deque[BlockTransformEvent] = init_block_transform_events(
            data.rotateEvents, bpm_list, EventType.BLOCK_ROTATE, rpe_version
        )
        self.scale_x_events: deque[BlockTransformEvent] = init_block_transform_events(
            data.scaleXEvents, bpm_list, EventType.BLOCK_SCALE, rpe_version
        )
        self.scale_y_events: deque[BlockTransformEvent] = init_block_transform_events(
            data.scaleYEvents, bpm_list, EventType.BLOCK_SCALE, rpe_version
        )

        self.x = self.base_x
        self.y = self.base_y
        self.width = self.base_width
        self.height = self.base_height
        self.rotation = 0
        self.scale_x = 1
        self.scale_y = 1

        self.is_display = False
        self.color = (0, 0, 0)

        self.layer_id = data.layerId

    def _update_active(self, time: float) -> tuple[bool, bool]:
        while self.active_intervals and self.active_intervals[0].is_end(time):
            self.active_intervals.popleft()

        if self.active_intervals:
            interval = self.active_intervals[0]
            return interval.is_active(time), interval.is_ready(time)
        else:
            return False, False

    def _update_move(self, time: float, is_y: bool = False):
        events = self.move_y_events if is_y else self.move_x_events

        while len(events) >= 2 and time >= events[1].start_time:
            events.popleft()

        if events:
            if time < events[0].start_time:
                return
            else:
                value = events[0].get_value(time)
                if is_y:
                    self.y += value - self.base_y
                else:
                    self.x += value - self.base_x

    def _update_rotate(self, time: float, chart_size: tuple[float, float]):
        self.x *= chart_size[0]
        self.y *= chart_size[1]

        for event in self.rotate_events:
            if time < event.start_time:
                break

            rotate_anchor = (
                event.anchor[0] * chart_size[0],
                event.anchor[1] * chart_size[1],
            )
            rotate_offset = (self.x - rotate_anchor[0], self.y - rotate_anchor[1])

            if time >= event.end_time:
                render_rotation = event.end
            else:
                render_rotation = event.get_value(time)

            self.rotation = render_rotation

            rotation = render_rotation - event.start

            self.x, self.y = rotate_translate(*rotate_anchor, rotation, *rotate_offset)

        self.x /= chart_size[0]
        self.y /= chart_size[1]

    def _update_scale(
        self, time: float, chart_size: tuple[float, float], is_y: bool = False
    ):
        self.x *= chart_size[0]
        self.y *= chart_size[1]

        events = self.scale_y_events if is_y else self.scale_x_events
        for event in events:
            if time < event.start_time:
                break

            scale_anchor = (
                event.anchor[0] * chart_size[0],
                event.anchor[1] * chart_size[1],
            )
            scale_offset = (self.x - scale_anchor[0], self.y - scale_anchor[1])

            if time >= event.end_time:
                value = event.end
            else:
                value = event.get_value(time)
            render_scale = (1, value) if is_y else (value, 1)

            if is_y:
                self.scale_y = value
            else:
                self.scale_x = value

            scale = render_scale[1 if is_y else 0] / event.start if event.start else 1

            if is_y:
                self.y: float = scale_anchor[1] + scale_offset[1] * scale
            else:
                self.x: float = scale_anchor[0] + scale_offset[0] * scale

        self.x /= chart_size[0]
        self.y /= chart_size[1]

    def update(self, time: float, chart_size: tuple[float, float]):
        is_enable, is_ready = self._update_active(time)
        self.is_display = self.appear_time <= time < self.disappear_time
        is_disable = (not is_enable) and self.is_display

        self.color = (int(is_enable), int(is_disable), int(is_ready))

        self.x = self.base_x
        self.y = self.base_y

        self._update_scale(time, chart_size, is_y=False)
        self._update_scale(time, chart_size, is_y=True)
        self._update_rotate(time, chart_size)
        self._update_move(time, is_y=False)
        self._update_move(time, is_y=True)

    def render(
        self,
        renderer: Renderer,
        chart_size: tuple[float, float],
        screen_size: tuple[int, int],
    ):
        if not self.scale_x or not self.scale_y:
            return

        if not any(self.color):
            return

        w, h = chart_size

        renderer.render_rect(
            screen_size=screen_size,
            x=self.x * w,
            y=self.y * h,
            width=self.width * self.scale_x * w,
            height=self.height * self.scale_y * h,
            rotation=self.rotation,
            color=(
                self.color[0],
                self.color[1],
                self.color[2],
                1,
            ),
        )


class RpeChart(Chart):
    def __init__(self, data: RpeChartModel) -> None:
        self.meta = data.META

        self.rpe_version = self.meta.RPEVersion

        logger.debug(
            f"Chart format: {"RPEN" if self.rpe_version >= RPEN_RPE_VERSION else "RPE"} ({self.rpe_version})"
        )

        self.offset = self.meta.offset / 1000
        self.bpm_list = init_bpm_list(data.BPMList)

        self.lines = [
            Line(line_model, self.bpm_list, self.rpe_version)
            for line_model in data.judgeLineList
        ]

        self.back_lines: list[Line] = [
            line for line in self.lines if line.z_order < NOTE_Z_ORDER
        ]
        self.front_lines: list[Line] = [
            line for line in self.lines if line.z_order >= NOTE_Z_ORDER
        ]

        self.back_lines.sort(key=lambda x: x.z_order)
        self.front_lines.sort(key=lambda x: x.z_order)

        for line in self.lines:
            line.post_init(self.lines)

        self.blocks = [
            Block(block_model, self.bpm_list, self.rpe_version)
            for block_model in data.blockAreaList
        ]
        self.blocks.sort(key=lambda x: x.appear_time)

        block_layer_dict: dict[str, list[Block]] = {}
        for block in self.blocks:
            block_layer_dict.setdefault(block.layer_id, [])
            block_layer_dict[block.layer_id].append(block)
        self.block_layers: list[list[Block]] = list(block_layer_dict.values())

        note_count = sum(
            [
                sum([len(group) for group in line.note_groups + line.hold_groups])
                for line in self.lines
            ]
        )
        real_note_count = sum(
            [
                sum(
                    [
                        len([note for note in group if note.is_real])
                        for group in line.note_groups + line.hold_groups
                    ]
                )
                for line in self.lines
            ]
        )
        self._judge = Judge(real_note_count)

        self._ui: PhiPlayingUI | None = None

        logger.debug(f"#Lines: {len(self.lines)}")
        logger.debug(f"#Notes: {note_count} ({real_note_count})")
        logger.debug(f"#Blocks: {len(self.blocks)}")
        logger.debug(f"#Block layers: {len(self.block_layers)}")

        self._init_note()

    def _init_note(self) -> None:
        time_groups: dict[float, list[Note]] = {}

        for line in self.lines:
            for group in line.note_groups:
                for note in group:
                    time_groups.setdefault(note.time, []).append(note)

            for group in line.hold_groups:
                for hold in group:
                    time_groups.setdefault(hold.time, []).append(hold)

        for notes in time_groups.values():
            for note in notes:
                note.is_highlight = len(notes) > 1

                note.init_textures()

                note.set_judge(self._judge)

    def init_ui(self, renderer: Renderer):
        self._ui = PhiPlayingUI(renderer, self._judge)

        return self._ui

    def update(
        self, time: float, chart_size: tuple[float, float], screen_size: tuple[int, int]
    ):
        chart_time = time - self.offset

        for line in self.lines:
            line.is_updated = False

        for line in self.lines:
            line.update(chart_time, chart_size, screen_size)

        for layer in self.block_layers.copy():
            for block in layer.copy():
                if block.appear_time > chart_time:
                    break

                if block.disappear_time <= chart_time:
                    layer.remove(block)

                    continue

                block.update(chart_time, chart_size)

    def render(
        self,
        time: float,
        renderer: Renderer,
        chart_size: tuple[float, float],
        screen_size: tuple[int, int],
    ):
        w = chart_size[0]

        for line in self.back_lines:
            line.render(renderer, chart_size, screen_size)

        for line in self.lines:
            line.render_holds(renderer, chart_size, screen_size)

        for line in self.lines:
            line.render_notes(renderer, chart_size, screen_size)

        hit_renderer = renderer.hit_renderer
        hit_renderer.clear()

        for line in self.lines:
            line.render_hits(renderer, chart_size, screen_size)

        hit_renderer.render_particles(screen_size=screen_size)

        texture = cast(mgl.Texture, TextureRegistry.get("hit_fx"))

        if texture:
            hit_renderer.render_hits(
                screen_size=screen_size,
                texture=texture,
                grid_size=HIT_GRID_SIZE,
                texture_size=(round(HIT_SIZE * w), round(HIT_SIZE * w)),
            )

        for line in self.front_lines:
            line.render(renderer, chart_size, screen_size)

    def render_after_ui(
        self,
        time: float,
        renderer: Renderer,
        chart_size: tuple[float, float],
        screen_size: tuple[int, int],
    ):
        for layer in self.block_layers:
            normal_blocks = [
                block for block in layer if not block.is_invert and block.is_display
            ]
            subtract_blocks = [
                block for block in layer if block.is_invert and block.is_display
            ]

            should_render_block = normal_blocks or subtract_blocks
            block_renderer = renderer.block_renderer

            if should_render_block:
                block_renderer.begin(screen_size, rpen_subtract=True)

                for block in normal_blocks:
                    block.render(renderer, chart_size, screen_size)

                block_renderer.subtract_begin(screen_size)
                for block in subtract_blocks:
                    if not block.is_display:
                        break

                    block.render(renderer, chart_size, screen_size)

                block_renderer.subtract_end(screen_size)

                block_renderer.end(time, screen_size)

            if should_render_block:
                block_renderer.render_disabled(time, screen_size)

            if should_render_block:
                block_renderer.render_ready(time, screen_size)

            if should_render_block:
                block_renderer.render_active(time, screen_size)

    @classmethod
    def from_any(cls, data: Any) -> "RpeChart":
        if isinstance(data, dict):
            return cls(data=RpeChartModel.model_validate(data))
        else:
            raise TypeError(f"Expected dict, got {type(data).__name__}")

    def get_texture_assets(self) -> list[tuple[str, str]]:
        textures: list[tuple[str, str]] = []
        for line in self.lines:
            if line.has_texture:
                textures.append((line.texture_name, line.texture_file))

        return list(dict.fromkeys(textures))

    def get_sound_assets(self) -> list[tuple[str, str]]:
        sounds: list[tuple[str, str]] = []
        for line in self.lines:
            for group in line.note_groups + line.hold_groups:
                for note in group:
                    if note.has_custom_hitsound:
                        sounds.append((note.hitsound_name, note.hitsound_file))

        return list(dict.fromkeys(sounds))

    def get_font_assets(self) -> list[tuple[str, str]]:
        fonts: list[tuple[str, str]] = []
        for line in self.lines:
            for layer in line.text_events:
                for event in layer:
                    if event.font_name != DEFAULT_FONT_NAME:
                        fonts.append((event.font_name, event.font_file))

        return list(dict.fromkeys(fonts))
