from enum import IntEnum, StrEnum
from typing import Any


from pydantic import (
    BaseModel,
    ValidationInfo,
    GetCoreSchemaHandler,
    AliasChoices,
    Field,
    model_validator,
    ConfigDict,
)
from pydantic_core.core_schema import with_info_plain_validator_function

DEFAULT_RPE_VERSION = 250


class NoteType(IntEnum):
    TAP = 1
    HOLD = 2
    FLICK = 3
    DRAG = 4

    @classmethod
    def _missing_(cls, value: object) -> "NoteType":
        return cls.TAP


class EventType(IntEnum):
    MOVEX = 0
    MOVEY = 1
    ROTATE = 2
    ALPHA = 3
    SPEED = 4
    SCALEX = 5
    SCALEY = 6
    COLOR = 7
    TEXT = 8
    PAINT = 9
    GIF = 10
    INCLINE = 11
    BLOCK_ROTATE = 12
    BLOCK_SCALE = 13


class EaseType(IntEnum):
    LINEAR = 1
    OUT_SINE = 2
    IN_SINE = 3
    OUT_QUAD = 4
    IN_QUAD = 5
    IN_OUT_SINE = 6
    IN_OUT_QUAD = 7
    OUT_CUBIC = 8
    IN_CUBIC = 9
    OUT_QUART = 10
    IN_QUART = 11
    IN_OUT_CUBIC = 12
    IN_OUT_QUART = 13
    OUT_QUINT = 14
    IN_QUINT = 15
    OUT_EXPO = 16
    IN_EXPO = 17
    OUT_CIRC = 18
    IN_CIRC = 19
    OUT_BACK = 20
    IN_BACK = 21
    IN_OUT_CIRC = 22
    IN_OUT_BACK = 23
    OUT_ELASTIC = 24
    IN_ELASTIC = 25
    OUT_BOUNCE = 26
    IN_BOUNCE = 27
    IN_OUT_BOUNCE = 28
    IN_OUT_ELASTIC = 29

    @classmethod
    def _missing_(cls, value: object) -> "EaseType":
        return cls.LINEAR


class AttachUIId(StrEnum):
    NONE = "none"
    PAUSE = "pause"
    COMBONUMBER = "combonumber"
    COMBO = "combo"
    SCORE = "score"
    BAR = "bar"
    NAME = "name"
    LEVEL = "level"

    @classmethod
    def _missing_(cls, value: object) -> "AttachUIId":
        return cls.NONE


class Beat:
    def __init__(self, measure: int, beat: int, tick: int):
        self.measure = measure
        self.beat = beat
        self.tick = tick

    @property
    def value(self):
        return self.measure + self.beat / self.tick

    @classmethod
    def __get_pydantic_core_schema__(
        cls, source_type: Any, handler: GetCoreSchemaHandler
    ):
        def create_beat(
            value: tuple[int, int, int] | Beat, info: ValidationInfo
        ) -> "Beat":
            if isinstance(value, Beat):
                return value
            else:
                return Beat(value[0], value[1], value[2])

            raise ValueError(f"Cannot create Beat from {value}")

        return with_info_plain_validator_function(create_beat)

    def __repr__(self) -> str:
        return f"Beat({self.measure}, {self.beat}, {self.tick})"


class BpmModel(BaseModel):
    bpm: float = 60
    startTime: Beat = Beat(0, 0, 1)


class MetaModel(BaseModel):
    RPEVersion: int = DEFAULT_RPE_VERSION
    background: str = "Unknown"
    charter: str = "Unknown"
    composer: str = "Unknown"
    id: str = "0"
    illustration: str = "Unknown"
    level: str = "Unknown"
    name: str = "Unknown"
    offset: float = 0
    song: str = "Unknown"


class EventModel(BaseModel):
    bezier: int = 0
    bezierPoints: tuple[float, float, float, float] = (0, 0, 1, 1)
    easingLeft: float = 0
    easingRight: float = 1
    easingType: EaseType = EaseType.LINEAR
    linkgroup: int = 0
    inst: int = 0
    startTime: Beat = Beat(0, 0, 1)
    endTime: Beat = Beat(1, 0, 1)


class NormalEventModel(EventModel):
    start: float = 0
    end: float = 0


class TrajectoryMode(StrEnum):
    PARAMETRIC = "parametric"
    POLAR = "polar"

    @classmethod
    def _missing_(cls, value: object) -> "TrajectoryMode":
        return cls.PARAMETRIC


# RPEN 210+
class TrajectoryOptionsModel(BaseModel):
    mode: TrajectoryMode = TrajectoryMode.PARAMETRIC
    xExpression: str = "200*cos(2*pi*t)"
    yExpression: str = "200*sin(2*pi*t)"
    radiusExpression: str = "200"
    rotationExpression: str = ""
    tangentRotation: bool = False
    parameterStart: str = "0"
    parameterEnd: str = "1"
    angleStart: str = "0"
    angleEnd: str = "2*pi"
    trimStart: float = 0
    trimEnd: float = 1
    rotation: float = 0
    scaleX: float = 1
    scaleY: float = 1
    alignStart: bool = False
    startX: float = 0
    startY: float = 0
    easingX: EaseType = EaseType.LINEAR
    easingY: EaseType = EaseType.LINEAR
    seed: float = 1
    randomness: float = 0
    parameters: dict[str, float] = {}


class TrajectorySplitSettingsModel(BaseModel):
    simplify: bool = True
    tolerance: float = 1


class TrajectoryAxis(StrEnum):
    MOVE_X = "x"
    MOVE_Y = "y"
    ROTATE = "rotation"


class TrajectoryModel(BaseModel):
    version: int = 1
    segments: int = 128
    options: TrajectoryOptionsModel = TrajectoryOptionsModel()
    split: TrajectorySplitSettingsModel = TrajectorySplitSettingsModel()
    domain: tuple[float, float] | None = None
    offsets: dict[TrajectoryAxis, tuple[float, float]] | None = None


class MoveXEventModel(NormalEventModel):
    trajectory: TrajectoryModel | None = None


class ColorEventModel(EventModel):
    start: tuple[int, int, int] = (0, 0, 0)
    end: tuple[int, int, int] = (0, 0, 0)


class TextEventModel(EventModel):
    start: str = ""
    end: str = ""
    font: str = "cmdysj"


class EventLayerModel(BaseModel):
    moveXEvents: list[MoveXEventModel] = []
    moveYEvents: list[NormalEventModel] = []
    rotateEvents: list[NormalEventModel] = []
    alphaEvents: list[NormalEventModel] = []
    speedEvents: list[NormalEventModel] = []


class ExtendedModel(BaseModel):
    colorEvents: list[ColorEventModel] = []
    scaleXEvents: list[NormalEventModel] = []
    scaleYEvents: list[NormalEventModel] = []
    textEvents: list[TextEventModel] = []
    paintEvents: list[NormalEventModel] = []
    gifEvents: list[NormalEventModel] = []
    inclineEvents: list[NormalEventModel] = []


class NoteModel(BaseModel):
    above: int = 1
    alpha: int = 255
    startTime: Beat = Beat(0, 0, 1)
    endTime: Beat = Beat(1, 0, 1)
    isFake: int = 0
    positionX: float = 0
    size: float = 1
    speed: float = 1
    type: NoteType = NoteType.TAP
    visibleTime: float = 999999
    yOffset: float = 0
    hitsound: str | None = Field(
        None, validation_alias=AliasChoices("hitsound", "hitSound")
    )
    judgeArea: float = 1
    tint: tuple[int, int, int] = Field(
        (255, 255, 255), validation_alias=AliasChoices("tint", "color")
    )
    tintHitEffects: tuple[int, int, int] = (255, 236, 160)


class ControlModel(BaseModel):
    easing: EaseType = EaseType.LINEAR
    x: float = 0


class PosControlModel(ControlModel):
    pos: float = 1


class SizeControlModel(ControlModel):
    size: float = 1


class SkewControlModel(ControlModel):
    skew: float = 1


class YControlModel(ControlModel):
    y: float = 1


class AlphaControlModel(ControlModel):
    alpha: float = 1


class JudgeLineModel(BaseModel):
    Group: int = 0
    Name: str = "Untitled"
    Texture: str = "line.png"
    anchor: tuple[float, float] = (0.5, 0.5)
    eventLayers: list[EventLayerModel | None] = []
    extended: ExtendedModel = ExtendedModel()
    father: int = -1
    isCover: int = 1
    notes: list[NoteModel] = []
    numOfNotes: int = 0
    zOrder: int = 0
    attachUI: AttachUIId = AttachUIId.NONE
    isGif: bool = False
    posControl: list[PosControlModel] = []
    sizeControl: list[SizeControlModel] = []
    skewControl: list[SkewControlModel] = []
    yControl: list[YControlModel] = []
    alphaControl: list[AlphaControlModel] = []
    bpmfactor: float = 1
    rotateWithFather: bool = False


class TimeTagModel(BaseModel):
    name: str = "Unknown"
    time: Beat = Beat(0, 0, 1)


# RPEN 220+
class BlockEventPosition(BaseModel):
    x: float = 0
    y: float = 0


class BlockActiveIntervalModel(BaseModel):
    startTime: Beat = Beat(0, 0, 1)
    endTime: Beat = Beat(1, 0, 1)
    readyFlash: float = 0.5


class BlockTransformEventModel(NormalEventModel):
    anchor: BlockEventPosition = BlockEventPosition()
    transformStart: float | None = None
    transformEnd: float | None = None
    transformStep: bool = False


class BlockAreaModel(BaseModel):
    Name: str = "Untitled"
    bottomLeft: BlockEventPosition = BlockEventPosition()
    topRight: BlockEventPosition = BlockEventPosition()
    appearTime: Beat = Beat(0, 0, 1)
    disappearTime: Beat = Beat(1, 0, 1)
    activeIntervals: list[BlockActiveIntervalModel] = []
    isInvert: bool = False
    moveXEvents: list[NormalEventModel] = []
    moveYEvents: list[NormalEventModel] = []
    rotateEvents: list[BlockTransformEventModel] = []
    scaleXEvents: list[BlockTransformEventModel] = []
    scaleYEvents: list[BlockTransformEventModel] = []
    layerId: str = "default"
    editorPositionX: float = 0


# RPEN 230+
class NoiseAreaLayerChannel(StrEnum):
    NORMAL = "normal"
    LOW = "low"

    @classmethod
    def _missing_(cls, value: object) -> "NoiseAreaLayerChannel":
        return cls.NORMAL


class NoiseSkinPresetModel(BaseModel):
    parameters: dict[
        str, float | tuple[float, float] | tuple[float, float, float, float]
    ] = {}
    channel: NoiseAreaLayerChannel = NoiseAreaLayerChannel.NORMAL


class NoiseAreaLayerModel(BaseModel):
    id: str = "default"
    name: str = "Untitled"
    skin: str = "shader/NoiseField"
    parameters: dict[
        str, float | tuple[float, float] | tuple[float, float, float, float]
    ] = {}
    channel: NoiseAreaLayerChannel = NoiseAreaLayerChannel.NORMAL
    skinPresets: dict[str, NoiseSkinPresetModel] = {}


class NoiseAreaOptionModel(BaseModel):
    ignoreTripleInversion: bool = False


# RPEN 240+
class GlobalEventSourceKind(StrEnum):
    BUILTIN = "builtin"
    MOD = "mod"

    @classmethod
    def _missing_(cls, value: object) -> "GlobalEventSourceKind":
        return cls.BUILTIN


class GlobalEventSourceModel(BaseModel):
    kind: GlobalEventSourceKind = GlobalEventSourceKind.BUILTIN
    id: str = "Unknown"
    name: str = "Untitled"
    author: str = "Unknown"
    version: str = "Unknown"


class GlobalEventColumnValueType(StrEnum):
    NUMBER = "number"
    TEXT = "text"
    BOOLEAN = "boolean"
    COLOR = "color"
    JSON = "json"

    @classmethod
    def _missing_(cls, value: object) -> "GlobalEventColumnValueType":
        return cls.NUMBER


class GlobalEventColumnEvent(EventModel):
    start: Any = 0
    end: Any = 0


DEFAULT_VALUE_FALLBACKS: dict[GlobalEventColumnValueType, Any] = {
    GlobalEventColumnValueType.NUMBER: 0,
    GlobalEventColumnValueType.TEXT: "",
    GlobalEventColumnValueType.BOOLEAN: False,
    GlobalEventColumnValueType.COLOR: (255, 255, 255),
    GlobalEventColumnValueType.JSON: None,
}


class GlobalEventColumnModel(BaseModel):
    model_config = ConfigDict(extra="allow")

    name: str = "Untitled"
    events: list[GlobalEventColumnEvent] = []
    valueType: GlobalEventColumnValueType = GlobalEventColumnValueType.NUMBER
    defaultValue: Any = None
    min: float | None = None
    max: float | None = None
    step: float | None = None
    width: float | None = None
    timelineLabel: str | None = None
    overlap: bool = False

    @model_validator(mode="after")
    def _value_type_default(self):
        if (
            self.defaultValue is None
            and self.valueType != GlobalEventColumnValueType.JSON
        ):
            self.defaultValue = DEFAULT_VALUE_FALLBACKS[self.valueType]
        return self


class GlobalEventTypeModel(BaseModel):
    name: str = "Untitled"
    source: GlobalEventSourceModel = GlobalEventSourceModel()
    columns: dict[str, GlobalEventColumnModel] = {}


class GlobalEventModel(BaseModel):
    version: int = 1
    types: dict[str, GlobalEventTypeModel] = {}


class RpeChartModel(BaseModel):
    BPMList: list[BpmModel] = []
    META: MetaModel = MetaModel()
    chartTime: float = 0
    judgeLineGroup: list[str] = []
    judgeLineList: list[JudgeLineModel] = []
    blockAreaList: list[BlockAreaModel] = []
    noiseAreaLayers: list[NoiseAreaLayerModel] = [NoiseAreaLayerModel()]
    noiseAreaOptions: NoiseAreaOptionModel = NoiseAreaOptionModel()
    globalEvents: GlobalEventModel = GlobalEventModel()
    multiLineString: str = "0"
    multiScale: float = 1
    markers: list[TimeTagModel] = Field(
        [], validation_alias=AliasChoices("markers", "timeTags")
    )
    xybind: bool = False
