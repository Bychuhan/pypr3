from typing import Any


import moderngl as mgl


from pypr3.renderer.gif import GifTexture
from pypr3.renderer.shader import Shader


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


class ShaderRegistry:
    _shaders: dict[str, Shader] = {}
    _shader_uniforms: dict[str, dict[str, Any]] = {}

    @classmethod
    def register(cls, key: str, shader: Shader, uniforms: dict[str, Any]) -> None:
        cls._shaders[key] = shader
        cls._shader_uniforms[key] = uniforms

    @classmethod
    def get(cls, shader: str) -> Shader | None:
        return cls._shaders.get(shader)

    @classmethod
    def get_shader_uniform(cls, shader: str) -> dict[str, Any] | None:
        return cls._shader_uniforms.get(shader)

    @classmethod
    def unregister(cls, key: str) -> Shader | None:
        cls._shader_uniforms.pop(key, None)
        return cls._shaders.pop(key, None)
