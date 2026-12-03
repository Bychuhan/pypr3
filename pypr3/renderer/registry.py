import moderngl as mgl


from pypr3.renderer.gif import GifTexture


class TextureRegistry:
    _textures: dict[str, mgl.Texture | GifTexture] = {}

    @classmethod
    def register(cls, key: str, texture: mgl.Texture | GifTexture) -> None:
        cls._textures[key] = texture

    @classmethod
    def get(cls, texture: str) -> mgl.Texture | GifTexture | None:
        return cls._textures.get(texture)

    @classmethod
    def unregister(cls, key: str) -> mgl.Texture | GifTexture | None:
        return cls._textures.pop(key, None)
