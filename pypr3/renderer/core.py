import pygame
import moderngl as mgl


from pypr3.core import ResourceManager
from pypr3.renderer import Shader
from pypr3.renderer.hit import HitRenderer
from pypr3.renderer.text import TextRenderer, TextTexture
from pypr3.renderer.block import BlockRenderer
from pypr3.renderer.gif import GifTexture
from pypr3.utils import rotate_translate

DEFAULT_BLEND_FUNC = (
    mgl.SRC_ALPHA,
    mgl.ONE_MINUS_SRC_ALPHA,
    mgl.ONE,
    mgl.ONE,
)


class Renderer:
    def __init__(
        self,
        resource_manager: ResourceManager,
        gl_version: int = 330,
        standalone: bool = False,
        screen_size: tuple[int, int] | None = None,
    ) -> None:
        self._resource_manager = resource_manager

        self.ctx = mgl.create_context(require=gl_version, standalone=standalone)

        self.ctx.blend_func = DEFAULT_BLEND_FUNC  # type: ignore

        self._init_shaders()

        self.hit_renderer = HitRenderer(self.ctx, self._resource_manager)
        self.text_renderer = TextRenderer(self.ctx)
        self.block_renderer = BlockRenderer(self, self._resource_manager)

        if not screen_size is None:
            self.ctx.viewport = (0, 0, screen_size[0], screen_size[1])

    def _init_shaders(self):
        vs = self._resource_manager.get_shader("rect", "vert")
        fs = self._resource_manager.get_shader("rect", "frag")

        self._rect_shader: None | Shader = None

        if vs and fs:
            self._rect_shader = Shader(
                ctx=self.ctx,
                vertex_shader=vs,
                fragment_shader=fs,
                vertices=[-1.0, -1.0, 1.0, -1.0, 1.0, 1.0, -1.0, 1.0],
                vertex_format="2f",
                attributes=["in_pos"],
                indices=[0, 1, 2, 0, 3, 2],
            )

        vs = self._resource_manager.get_shader("texture", "vert")
        fs = self._resource_manager.get_shader("texture", "frag")

        self._texture_shader: None | Shader = None

        if vs and fs:
            self._texture_shader = Shader(
                ctx=self.ctx,
                vertex_shader=vs,
                fragment_shader=fs,
                vertices=[
                    -1.0,
                    -1.0,
                    0.0,
                    0.0,
                    1.0,
                    -1.0,
                    1.0,
                    0.0,
                    1.0,
                    1.0,
                    1.0,
                    1.0,
                    -1.0,
                    1.0,
                    0.0,
                    1.0,
                ],
                vertex_format="2f 2f",
                attributes=["in_pos", "in_texCoord"],
                indices=[0, 1, 2, 0, 3, 2],
            )

        fs = self._resource_manager.get_shader("texture", "tex_array_frag")

        self._texture_array_shader: None | Shader = None

        if vs and fs:
            self._texture_array_shader = Shader(
                ctx=self.ctx,
                vertex_shader=vs,
                fragment_shader=fs,
                vertices=[
                    -1.0,
                    -1.0,
                    0.0,
                    0.0,
                    1.0,
                    -1.0,
                    1.0,
                    0.0,
                    1.0,
                    1.0,
                    1.0,
                    1.0,
                    -1.0,
                    1.0,
                    0.0,
                    1.0,
                ],
                vertex_format="2f 2f",
                attributes=["in_pos", "in_texCoord"],
                indices=[0, 1, 2, 0, 3, 2],
            )

    def set_blend(
        self,
        enable: bool,
        blend_func: tuple[int, int] | tuple[int, int, int, int] | None = None,
    ):
        if enable:
            self.ctx.enable(mgl.BLEND)
        else:
            self.ctx.disable(mgl.BLEND)

        if blend_func is None:
            self.ctx.blend_func = DEFAULT_BLEND_FUNC  # type: ignore
        else:
            self.ctx.blend_func = blend_func  # type: ignore

    def clear(
        self, r: float = 0, g: float = 0, b: float = 0, a: float = 0, depth: float = 1
    ):
        self.ctx.clear(r, g, b, a, depth)

    def render_rect(
        self,
        screen_size: tuple[int, int],
        x: float,
        y: float,
        width: float,
        height: float,
        rotation: float,
        anchor: tuple[float, float] = (0.5, 0.5),
        color: tuple[float, float, float, float] = (1, 1, 1, 1),
    ):
        if not self._rect_shader:
            return

        self._rect_shader.set_uniform("u_screenSize", screen_size)
        self._rect_shader.set_uniform("u_position", (x, y))
        self._rect_shader.set_uniform("u_size", (width, height))
        self._rect_shader.set_uniform("u_rotation", rotation)
        self._rect_shader.set_uniform("u_anchor", anchor)
        self._rect_shader.set_uniform("u_color", color)

        self._rect_shader.render(mgl.TRIANGLES)

    def render_texture_array(
        self,
        screen_size: tuple[int, int],
        texture: mgl.TextureArray | GifTexture,
        x: float,
        y: float,
        w_scale: float,
        h_scale: float,
        rotation: float,
        anchor: tuple[float, float] = (0.5, 0.5),
        color: tuple[float, float, float, float] = (1, 1, 1, 1),
        texture_size: tuple[int, int] | None = None,
        layer: float = 0,
    ):
        if not self._texture_array_shader:
            return

        self._texture_array_shader.set_uniform("u_screenSize", screen_size)
        self._texture_array_shader.set_uniform(
            "u_textureSize", texture_size or (texture.width, texture.height)
        )
        self._texture_array_shader.set_uniform("u_position", (x, y))
        self._texture_array_shader.set_uniform("u_scale", (w_scale, h_scale))
        self._texture_array_shader.set_uniform("u_rotation", rotation)
        self._texture_array_shader.set_uniform("u_anchor", anchor)
        self._texture_array_shader.set_uniform("u_color", color)
        self._texture_array_shader.set_uniform("u_layer", layer)

        self._texture_array_shader.set_uniform("u_textureArray", 0)
        texture.use(0)

        self._texture_array_shader.render(mgl.TRIANGLES)

    def render_texture(
        self,
        screen_size: tuple[int, int],
        texture: mgl.Texture | TextTexture | GifTexture,
        x: float,
        y: float,
        w_scale: float,
        h_scale: float,
        rotation: float,
        anchor: tuple[float, float] = (0.5, 0.5),
        color: tuple[float, float, float, float] = (1, 1, 1, 1),
        texture_size: tuple[int, int] | None = None,
        gif_frame: float = 0,
    ):
        if isinstance(texture, GifTexture):
            self.render_texture_array(
                screen_size=screen_size,
                texture=texture,
                x=x,
                y=y,
                w_scale=w_scale,
                h_scale=h_scale,
                rotation=rotation,
                anchor=anchor,
                color=color,
                texture_size=texture_size,
                layer=gif_frame,
            )

            return

        if not self._texture_shader:
            return

        x_pos, y_pos = x, y
        if isinstance(texture, TextTexture):
            y_offset = -texture.y_offset * h_scale * (1 - anchor[1])

            x_pos, y_pos = rotate_translate(x_pos, y_pos, rotation, 0, y_offset)

        self._texture_shader.set_uniform("u_screenSize", screen_size)
        self._texture_shader.set_uniform(
            "u_textureSize", texture_size or (texture.width, texture.height)
        )
        self._texture_shader.set_uniform("u_position", (x_pos, y_pos))
        self._texture_shader.set_uniform("u_scale", (w_scale, h_scale))
        self._texture_shader.set_uniform("u_rotation", rotation)
        self._texture_shader.set_uniform("u_anchor", anchor)
        self._texture_shader.set_uniform("u_color", color)

        self._texture_shader.set_uniform("u_texture", 0)
        texture.use(0)

        self._texture_shader.render(mgl.TRIANGLES)

    def create_frame_buffer(
        self,
        size: tuple[int, int],
        components: int,
        samples: int = 0,
        alignment: int = 1,
        dtype: str = "f1",
        filter: tuple[int, int] = (mgl.LINEAR, mgl.LINEAR),
        repeat_x: bool = False,
        repeat_y: bool = False,
        swizzle: str = "RGBA",
    ):
        tex = self.ctx.texture(
            size,
            components=components,
            samples=samples,
            alignment=alignment,
            dtype=dtype,
        )

        tex.filter = filter
        tex.repeat_x = repeat_x
        tex.repeat_y = repeat_y
        tex.swizzle = swizzle

        frame_buffer = self.ctx.framebuffer(tex)

        return frame_buffer

    def handle_events(self, events: list[pygame.Event]):
        for event in events:
            if event.type == pygame.WINDOWRESIZED:
                self.ctx.viewport = (0, 0, event.x, event.y)

    @property
    def viewport(self):
        return self.ctx.viewport

    @viewport.setter
    def viewport(self, value: tuple[int, int, int, int]):
        if len(value) != 4:
            raise ValueError("Viewport must be (x, y, width, height)")

        _, _, w, h = value

        if w < 0 or h < 0:
            raise ValueError("Width and height must be positive")

        self.ctx.viewport = value
