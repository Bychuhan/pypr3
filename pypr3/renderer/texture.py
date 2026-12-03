from pathlib import Path
from io import BytesIO
from typing import cast


import moderngl as mgl
from PIL.GifImagePlugin import GifImageFile
lazy from PIL import Image


from pypr3.renderer.gif import GifTexture


class TextureConverter:
    @staticmethod
    def from_file(ctx: mgl.Context, path: str | Path) -> mgl.Texture | GifTexture:
        with Image.open(path) as image:
            return TextureConverter.from_image(ctx, image)

    @staticmethod
    def from_bytes_with_wh(
        ctx: mgl.Context, mode: str, size: tuple[int, int], data: bytes
    ) -> mgl.Texture | GifTexture:
        with Image.frombytes(mode, size, data) as image:
            return TextureConverter.from_image(ctx, image)

    @staticmethod
    def from_bytes(ctx: mgl.Context, data: bytes) -> mgl.Texture | GifTexture:
        with Image.open(BytesIO(data)) as image:
            return TextureConverter.from_image(ctx, image)

    @staticmethod
    def from_image(ctx: mgl.Context, image: Image.Image) -> mgl.Texture | GifTexture:
        if image.format == "GIF":
            return GifTexture.from_image(ctx, cast(GifImageFile, image))

        image = image.convert("RGBA")
        image = image.transpose(Image.Transpose.FLIP_TOP_BOTTOM)

        texture = ctx.texture(size=image.size, components=4, data=image.tobytes())

        texture.repeat_x = False
        texture.repeat_y = False

        texture.filter = (mgl.LINEAR, mgl.LINEAR)

        return texture
