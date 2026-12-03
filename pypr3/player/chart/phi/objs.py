from collections import deque
from dataclasses import dataclass
from typing import Any, cast


import moderngl as mgl
from loguru import logger


from pypr3.audio import SoundRegistry
from pypr3.player.chart import Chart
from pypr3.player.chart.judge import Judge
from pypr3.player.chart.hit import Hit, HIT_GRID_SIZE, HIT_SIZE
from pypr3.player.chart.note import NoteRenderable
from pypr3.player.chart.phi.model import *
from pypr3.player.chart.phi.easing import EASE_FUNCTIONS
from pypr3.player.ui.phi import PhiPlayingUI
from pypr3.renderer import Renderer, TextureRegistry
from pypr3.utils import rotate_translate

LINE_WIDTH = 5.76
LINE_HEIGHT = 0.0075

SPEED_HEIGHT = 0.6

NOTE_X = 0.05625
NOTE_COVER_FP = -1e-3
NOTE_MAX_VISIBLE_FP = 2

BLOCK_APPEAR_TIME = 0.5
BLOCK_READY_TIME = 0.5


def convert_time(time: float, bpm: float) -> float:
    return 1.875 / bpm * time


def convert_event_value(value: float, event_type: "EventType") -> float:
    if event_type == EventType.MOVE:
        return value - 0.5
    if event_type == EventType.SPEED:
        return value * SPEED_HEIGHT
    return value


def init_events(
    events: list[EventModel], bpm: float, event_type: "EventType"
) -> deque["Event"]:
    return deque(
        [
            Event(
                start_time=convert_time(event.startTime, bpm),
                end_time=convert_time(event.endTime, bpm),
                start=convert_event_value(event.start, event_type),
                end=convert_event_value(event.end, event_type),
                start2=convert_event_value(event.start2, event_type),
                end2=convert_event_value(event.end2, event_type),
            )
            for event in sorted(events, key=lambda x: x.startTime)
        ]
    )


def init_speed_events(events: list[SpeedEventModel], bpm: float) -> deque["Event"]:
    result: list[Event] = []

    fp = 0  # Floor position
    for event in sorted(events, key=lambda x: x.startTime):
        start_time = convert_time(event.startTime, bpm)
        end_time = convert_time(event.endTime, bpm)
        value = convert_event_value(event.value, EventType.SPEED)

        event_fp = value * (end_time - start_time)

        result.append(
            Event(start_time=start_time, end_time=end_time, start=fp, end=fp + event_fp)
        )

        fp += event_fp

    return deque(result)


def init_notes(
    line: "Line", above_notes: list[NoteModel], below_notes: list[NoteModel]
) -> tuple[list[list["Note"]], list["Note"]]:
    all_notes = [Note(line, note, True) for note in above_notes] + [
        Note(line, note, False) for note in below_notes
    ]

    holds: list[Note] = []

    speed_groups: dict[float, list[Note]] = {}
    for note in all_notes:
        if note.type == NoteType.OTHER:
            continue
        elif note.type == NoteType.HOLD:
            holds.append(note)
        else:
            speed_groups.setdefault(note.speed, []).append(note)

    holds.sort(key=lambda x: x.fp)

    return [
        sorted(group, key=lambda x: x.fp) for group in (speed_groups.values())
    ], holds


@dataclass
class Event:
    start_time: float
    end_time: float
    start: float
    end: float
    start2: float = 0
    end2: float = 0

    def get_single_value(self, time: float) -> float:
        return self.start + (self.end - self.start) * self.get_progress(time)

    def get_move_value(self, time: float) -> tuple[float, float]:
        progress = self.get_progress(time)

        return (
            self.start + (self.end - self.start) * progress,
            self.start2 + (self.end2 - self.start2) * progress,
        )

    def get_progress(self, time: float) -> float:
        if self.start_time == self.end_time:
            return 1

        return (time - self.start_time) / (self.end_time - self.start_time)

    def get_is_end(self, time: float) -> bool:
        return time >= self.end_time


class Line:
    def __init__(self, data: JudgeLineModel) -> None:
        self.bpm = data.bpm
        self.move_events = init_events(
            data.judgeLineMoveEvents, self.bpm, EventType.MOVE
        )
        self.rotate_events = init_events(
            data.judgeLineRotateEvents, self.bpm, EventType.ROTATE
        )
        self.disappear_events = init_events(
            data.judgeLineDisappearEvents, self.bpm, EventType.DISAPPEAR
        )
        self.speed_events = init_speed_events(data.speedEvents, self.bpm)

        self.note_groups, self.hold_groups = init_notes(
            self, data.notesAbove, data.notesBelow
        )

        self.x: float = 0
        self.y: float = 0
        self.rotation: float = 0
        self.alpha: float = 0
        self.current_fp: float = 0

        self.hits: list[Hit] = []

    def _update_events(
        self, time: float, events: deque[Event], event_type: EventType
    ) -> None:
        while events and events[0].get_is_end(time):
            events.popleft()

        if events:
            match event_type:
                case EventType.MOVE:
                    self.x, self.y = events[0].get_move_value(time)
                case EventType.ROTATE:
                    self.rotation = events[0].get_single_value(time)
                case EventType.DISAPPEAR:
                    self.alpha = events[0].get_single_value(time)
                case EventType.SPEED:
                    self.current_fp = events[0].get_single_value(time)
                case _:
                    pass

    def _update_notes(self, time: float):
        for note in self.hold_groups.copy():
            if note.update(time):
                self.hold_groups.remove(note)

            if note.should_spawn_hit:
                self.hits.append(
                    Hit(
                        x=note.x_pos,
                        start_time=note.hit_time,
                        line_x=self.x,
                        line_y=self.y,
                        line_r=self.rotation,
                    )
                )

            if note.base_fp > NOTE_MAX_VISIBLE_FP:
                break

        for group in self.note_groups.copy():
            for note in group.copy():
                if note.update(time):
                    group.remove(note)

                if note.should_spawn_hit:
                    self.hits.append(
                        Hit(
                            x=note.x_pos,
                            start_time=note.hit_time,
                            line_x=self.x,
                            line_y=self.y,
                            line_r=self.rotation,
                        )
                    )

                if note.base_fp * note.base_speed > NOTE_MAX_VISIBLE_FP:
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
        for note in self.hold_groups:
            if note.base_fp > NOTE_MAX_VISIBLE_FP:
                break

            note.render(renderer, chart_size, screen_size)

    def render_notes(
        self,
        renderer: Renderer,
        chart_size: tuple[float, float],
        screen_size: tuple[int, int],
    ):
        for group in self.note_groups:
            for note in group:
                if note.base_fp * note.base_speed > NOTE_MAX_VISIBLE_FP:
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
        first, last = 0, len(self.speed_events) - 1

        mid = 0
        while first <= last:
            mid = (first + last) // 2
            event = self.speed_events[mid]

            if event.start_time <= time < event.end_time:
                return event.get_single_value(time)
            elif event.start_time > time:
                last = mid - 1
            else:  # time >= event.end_time
                first = mid + 1

        return self.speed_events[-1].get_single_value(time)

    def update(self, time: float):
        self._update_events(time, self.move_events, EventType.MOVE)
        self._update_events(time, self.rotate_events, EventType.ROTATE)
        self._update_events(time, self.disappear_events, EventType.DISAPPEAR)
        self._update_events(time, self.speed_events, EventType.SPEED)

        self._update_notes(time)

        self._update_hits(time)

    def render(
        self,
        renderer: Renderer,
        chart_size: tuple[float, float],
        screen_size: tuple[int, int],
    ):
        if self.alpha <= 0:
            return

        w, h = chart_size

        renderer.render_rect(
            screen_size=screen_size,
            x=self.x * w,
            y=self.y * h,
            width=LINE_WIDTH * h,
            height=LINE_HEIGHT * h,
            rotation=self.rotation,
            color=(1, 1, 1, self.alpha),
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

    def __init__(self, line: Line, data: NoteModel, is_above: bool) -> None:
        super().__init__()

        self.line = line

        self.type: NoteType = data.type
        self.time = convert_time(data.time, self.line.bpm)
        self.x_pos = data.positionX * NOTE_X
        self.hold_time = convert_time(data.holdTime, self.line.bpm)
        self.fp = self.line.get_fp(self.time)

        self.direction = 1 if is_above else -1

        if self.type == NoteType.HOLD:
            self.base_speed = 1
            self.hold_speed = data.speed * SPEED_HEIGHT * self.direction
            self.hold_direction = 1 if self.hold_speed >= 0 else -1
        else:
            self.base_speed = data.speed
            self.hold_speed = 0
            self.hold_direction = 0

        self.speed: float = self.base_speed * self.direction

        self.base_fp = self.fp
        self.current_fp = self.base_fp * self.speed

        self.is_visible = self._get_is_visible()
        self.is_hited: bool = False

        if self.type == NoteType.HOLD:
            self.length = self.hold_speed * self.hold_time
            self.end_time = self.time + self.hold_time
        else:
            self.length = 0
            self.end_time = 0

        self.should_spawn_hit: bool = False
        self.hit_time: float = 0
        self.hold_next_spawn_hit_time = self.time + 30 / self.line.bpm

        self.hitsound_name = self._HITSOUND_MAP.get(self.type, "none")

    def _get_is_visible(self):
        if self.type == NoteType.HOLD:
            return self.hold_time != 0 and self.hold_speed != 0

        return True

    def update(self, time: float) -> bool:
        self.should_spawn_hit = False

        if time >= self.time:
            self.base_fp = 0
            self.current_fp = 0

            if not self.is_hited:
                self.is_hited = True

                hitsound = SoundRegistry.get(self.hitsound_name)
                if hitsound:
                    hitsound.play()

                self.should_spawn_hit = True
                self.hit_time = self.time

            if self.type == NoteType.HOLD and time < self.end_time:
                self.length = (self.end_time - time) * self.hold_speed

                if time >= self.hold_next_spawn_hit_time:
                    self.should_spawn_hit = True
                    self.hit_time = self.hold_next_spawn_hit_time

                    self.hold_next_spawn_hit_time += 30 / self.line.bpm

                return False
            else:
                if self.judge:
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
        if self.base_fp * self.base_speed < NOTE_COVER_FP and not self.is_hited:
            return
        if not self.is_visible:
            return
        if self.base_fp * self.base_speed > NOTE_MAX_VISIBLE_FP:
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
                renderer, chart_size, screen_size, 0, x, y, rotation=self.line.rotation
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
                h_scale=self.hold_direction,
                rotation=self.line.rotation,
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
            w_scale=1,
            h_scale=self.length * h,
            rotation=self.line.rotation,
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
            h_scale=self.hold_direction,
            rotation=self.line.rotation,
            anchor=(0.5, 0),
        )


class Block:
    def __init__(self, data: BlockAreaModel) -> None:
        top_right = data.topRightPercentage
        bottom_left = data.bottomLeftPercentage

        self.base_width = abs(top_right.x - bottom_left.x)
        self.base_height = abs(top_right.y - bottom_left.y)
        self.base_x = (top_right.x + bottom_left.x) / 2 - 0.5
        self.base_y = (top_right.y + bottom_left.y) / 2 - 0.5

        self.appear_time = data.appearTime
        self.enable_time = data.enableTime
        self.disable_time = data.disableTime
        self.disappear_time = data.disappearTime

        self.is_subtract = data.isSubtract

        self.move_events = deque(sorted(data.moveEvents, key=lambda x: x.time))
        self.rotate_events = deque(sorted(data.rotateEvents, key=lambda x: x.time))
        self.scale_events = deque(sorted(data.scaleEvents, key=lambda x: x.time))

        self.x = self.base_x
        self.y = self.base_y
        self.width = self.base_width
        self.height = self.base_height
        self.rotation = 0
        self.scale = (1, 1)

        self.is_display = False
        self.color = (0, 0, 0)
        self.alpha = 1

    def _update_move(self, time: float):
        while len(self.move_events) >= 2 and time >= self.move_events[1].time:
            self.move_events.popleft()

        if self.move_events and time >= self.move_events[0].time:
            if len(self.move_events) == 1:
                event_pos = (
                    self.move_events[0].endPosition.x - 0.5,
                    self.move_events[0].endPosition.y - 0.5,
                )
            else:
                now_event = self.move_events[0]
                next_event = self.move_events[1]

                try:
                    progress = (time - now_event.time) / (
                        next_event.time - now_event.time
                    )
                except ZeroDivisionError:
                    progress = 1
                eased_progress_x = EASE_FUNCTIONS[now_event.easeTypeX](progress)
                eased_progress_y = EASE_FUNCTIONS[now_event.easeTypeY](progress)
                event_pos = (
                    now_event.endPosition.x
                    + (next_event.endPosition.x - now_event.endPosition.x)
                    * eased_progress_x
                    - 0.5,
                    now_event.endPosition.y
                    + (next_event.endPosition.y - now_event.endPosition.y)
                    * eased_progress_y
                    - 0.5,
                )
            self.x += event_pos[0] - self.base_x
            self.y += event_pos[1] - self.base_y

    def _update_rotate(self, time: float, chart_size: tuple[float, float]):
        self.x *= chart_size[0]
        self.y *= chart_size[1]

        for index, event in enumerate(self.rotate_events):
            if time < event.time:
                break

            now_event = event
            next_event = (
                event
                if index == len(self.rotate_events) - 1
                else self.rotate_events[index + 1]
            )

            rotate_anchor = (
                (event.anchor.x - 0.5) * chart_size[0],
                (event.anchor.y - 0.5) * chart_size[1],
            )
            rotate_offset = (self.x - rotate_anchor[0], self.y - rotate_anchor[1])

            if time >= next_event.time:
                render_rotation = next_event.rotation
            else:
                try:
                    progress = (time - now_event.time) / (
                        next_event.time - now_event.time
                    )
                except ZeroDivisionError:
                    progress = 1
                eased_progress = EASE_FUNCTIONS[now_event.easeType](progress)
                render_rotation = (
                    now_event.rotation
                    + (next_event.rotation - now_event.rotation) * eased_progress
                )

            self.rotation = render_rotation

            rotation = render_rotation - now_event.rotation

            self.x, self.y = rotate_translate(*rotate_anchor, rotation, *rotate_offset)

        self.x /= chart_size[0]
        self.y /= chart_size[1]

    def _update_scale(self, time: float, chart_size: tuple[float, float]):
        self.x *= chart_size[0]
        self.y *= chart_size[1]

        for index, event in enumerate(self.scale_events):
            if time < event.time:
                break

            now_event = event
            next_event = (
                event
                if index == len(self.scale_events) - 1
                else self.scale_events[index + 1]
            )

            scale_anchor = (
                (event.anchor.x - 0.5) * chart_size[0],
                (event.anchor.y - 0.5) * chart_size[1],
            )
            scale_offset = (self.x - scale_anchor[0], self.y - scale_anchor[1])

            if time >= next_event.time:
                render_scale = (next_event.scale.x, next_event.scale.y)
            else:
                try:
                    progress = (time - now_event.time) / (
                        next_event.time - now_event.time
                    )
                except ZeroDivisionError:
                    progress = 1
                eased_progress_x = EASE_FUNCTIONS[now_event.easeTypeX](progress)
                eased_progress_y = EASE_FUNCTIONS[now_event.easeTypeY](progress)
                render_scale = (
                    now_event.scale.x
                    + (next_event.scale.x - now_event.scale.x) * eased_progress_x,
                    now_event.scale.y
                    + (next_event.scale.y - now_event.scale.y) * eased_progress_y,
                )

            self.scale = render_scale

            scale = (
                render_scale[0] / now_event.scale.x if now_event.scale.x else 1,
                render_scale[1] / now_event.scale.y if now_event.scale.y else 1,
            )

            self.x: float = scale_anchor[0] + scale_offset[0] * scale[0]
            self.y: float = scale_anchor[1] + scale_offset[1] * scale[1]

        self.x /= chart_size[0]
        self.y /= chart_size[1]

    def update(self, time: float, chart_size: tuple[float, float]):
        self.alpha = max(min((time - self.appear_time) / BLOCK_APPEAR_TIME, 1), 0)

        self.is_display = self.appear_time <= time < self.disappear_time
        is_enable = (self.enable_time <= time < self.disable_time) and self.is_display
        is_disable = (not is_enable) and self.is_display
        is_ready = self.enable_time - BLOCK_READY_TIME <= time < self.enable_time

        self.color = (int(is_enable), int(is_disable), int(is_ready))

        self.x = self.base_x
        self.y = self.base_y

        self._update_scale(time, chart_size)
        self._update_rotate(time, chart_size)
        self._update_move(time)

    def render(
        self,
        renderer: Renderer,
        chart_size: tuple[float, float],
        screen_size: tuple[int, int],
    ):
        if not all(self.scale):
            return

        if not any(self.color):
            return

        w, h = chart_size

        renderer.render_rect(
            screen_size=screen_size,
            x=self.x * w,
            y=self.y * h,
            width=self.width * self.scale[0] * w,
            height=self.height * self.scale[1] * h,
            rotation=self.rotation,
            color=(
                self.color[0],
                self.color[1] * self.alpha,
                self.color[2],
                1,
            ),
        )


class PhiChart(Chart):
    def __init__(self, data: PhiChartModel) -> None:
        self.format_version = data.formatVersion

        logger.debug(f"Chart format: Phi ({self.format_version})")

        self.offset = data.offset
        self.lines = [Line(line_model) for line_model in data.judgeLineList]
        self.blocks = [Block(block_model) for block_model in data.blockAreaList]
        self.blocks.sort(key=lambda x: x.appear_time)

        note_count = sum(
            [
                sum([len(group) for group in line.note_groups + [line.hold_groups]])
                for line in self.lines
            ]
        )
        self._judge = Judge(note_count)

        self._ui: PhiPlayingUI | None = None

        self._should_render_block: bool = False

        logger.debug(f"#Lines: {len(self.lines)}")
        logger.debug(f"#Notes: {note_count}")

        self._init_note()

    def _init_note(self) -> None:
        time_groups: dict[float, list[Note]] = {}

        for line in self.lines:
            for group in line.note_groups:
                for note in group:
                    time_groups.setdefault(note.time, []).append(note)

            for note in line.hold_groups:
                time_groups.setdefault(note.time, []).append(note)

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
            line.update(chart_time)

        for block in self.blocks.copy():
            if block.appear_time > chart_time:
                break

            if block.disappear_time <= chart_time:
                self.blocks.remove(block)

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

        normal_blocks = [
            block for block in self.blocks if not block.is_subtract and block.is_display
        ]
        subtract_blocks = [
            block for block in self.blocks if block.is_subtract and block.is_display
        ]

        self._should_render_block = bool(normal_blocks) or bool(subtract_blocks)
        block_renderer = renderer.block_renderer
        if self._should_render_block:
            block_renderer.begin(screen_size)

            for block in normal_blocks:
                block.render(renderer, chart_size, screen_size)

            for block in subtract_blocks:
                if not block.is_display:
                    break

                block_renderer.subtract_begin(screen_size)

                block.render(renderer, chart_size, screen_size)

                block_renderer.subtract_end(screen_size)

            block_renderer.end(time, screen_size)

        for line in self.lines:
            line.render(renderer, chart_size, screen_size)

        if self._should_render_block:
            block_renderer.render_disabled(time, screen_size)

        for line in self.lines:
            line.render_holds(renderer, chart_size, screen_size)

        for line in self.lines:
            line.render_notes(renderer, chart_size, screen_size)

        hit_renderer = renderer.hit_renderer
        hit_renderer.clear()

        for line in self.lines:
            line.render_hits(renderer, chart_size, screen_size)

        hit_renderer.render_particles(screen_size=screen_size)

        texture = TextureRegistry.get("hit_fx")

        if texture:
            hit_renderer.render_hits(
                screen_size=screen_size,
                texture=cast(mgl.Texture, texture),
                grid_size=HIT_GRID_SIZE,
                texture_size=(round(HIT_SIZE * w), round(HIT_SIZE * w)),
            )

    def render_after_ui(
        self,
        time: float,
        renderer: Renderer,
        chart_size: tuple[float, float],
        screen_size: tuple[int, int],
    ):
        block_renderer = renderer.block_renderer

        if self._should_render_block:
            block_renderer.render_ready(time, screen_size)

        if self._should_render_block:
            block_renderer.render_active(time, screen_size)

    @classmethod
    def from_any(cls, data: Any) -> "PhiChart":
        if isinstance(data, dict):
            return cls(data=PhiChartModel.model_validate(data))
        else:
            raise TypeError(f"Expected dict, got {type(data).__name__}")
