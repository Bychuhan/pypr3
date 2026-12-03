from enum import StrEnum


from pydantic import BaseModel, Field


from pypr3.player.chart.rpe.model import Beat, EaseType


class VideoScale(StrEnum):
    CROP_CENTER = "cropCenter"
    INSIDE = "inside"
    FIT = "fit"


class BpmModel(BaseModel):
    time: Beat = Beat(0, 0, 1)
    bpm: float = 60


VarType = (
    float
    | tuple[float, float]
    | tuple[float | int, float | int, float | int, float | int]
)


class VarAnimModel(BaseModel):
    startTime: Beat = Beat(0, 0, 1)
    endTime: Beat = Beat(0, 0, 1)
    easingType: EaseType = EaseType.LINEAR
    easingLeft: float = 0
    easingRight: float = 1
    start: VarType = 0
    end: VarType = 0


class EffectModel(BaseModel):
    start: Beat = Beat(0, 0, 1)
    end: Beat = Beat(0, 0, 1)
    shader: str = "Unknown"
    is_global: bool = Field(False, validation_alias="global")
    vars: dict[str, VarType | list[VarAnimModel]] = {}


class VideoModel(BaseModel):
    path: str = ""
    time: Beat = Beat(0, 0, 1)
    scale: VideoScale = VideoScale.CROP_CENTER
    alpha: float | list[VarAnimModel] = 1
    dim: float | list[VarAnimModel] = 0


class ExtraChartModel(BaseModel):
    bpm: list[BpmModel] = [BpmModel()]
    effects: list[EffectModel] = []
    videos: list[VideoModel] = []
