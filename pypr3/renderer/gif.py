import bisect


import moderngl as mgl
import numpy as np
from PIL.GifImagePlugin import GifImageFile
lazy from PIL import Image


class GifTexture:
    def __init__(
        self, texture_array: mgl.TextureArray, frame_durations: list[float]
    ) -> None:
        self._texture_array = texture_array
        self._frame_durations = frame_durations

        self.frame_count = len(frame_durations)
        self.duration = sum(self._frame_durations)
        self._cumulative: list[float] = []

        acc = 0.0
        for d in self._frame_durations:
            acc += d
            self._cumulative.append(acc)

    def release(self):
        self._texture_array.release()

    def use(self, location: int = 0):
        self._texture_array.use(location)

    def get_frame(self, time: float) -> int:
        if self.frame_count == 1:
            return 0

        t = time % self.duration
        t = max(0.0, t)

        index = bisect.bisect_right(self._cumulative, t)

        if index >= self.frame_count:
            index = self.frame_count - 1

        return index

    @classmethod
    def from_image(cls, ctx: mgl.Context, image: GifImageFile):
        if image.format != "GIF":
            raise ValueError(f"Expected a GIF image, got {image.format!r}")

        frame_count = image.n_frames

        frames: list[bytes] = []
        frame_durations: list[float] = []
        for i in range(frame_count):
            image.seek(i)

            frame_data = (
                image.convert("RGBA")
                .transpose(Image.Transpose.FLIP_TOP_BOTTOM)
                .tobytes()
            )

            frames.append(frame_data)
            frame_durations.append(image.info["duration"] / 1000)

        tex_array = ctx.texture_array(
            size=(image.width, image.height, frame_count),
            components=4,
            data=np.stack(frames),
        )

        return cls(tex_array, frame_durations)

    @property
    def width(self) -> int:
        return self._texture_array.width

    @property
    def height(self) -> int:
        return self._texture_array.height
