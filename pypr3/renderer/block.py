from typing import cast, TYPE_CHECKING


import moderngl as mgl
from OpenGL.GL import glTexParameteri, glBindTexture, GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_TEXTURE_WRAP_T, GL_MIRRORED_REPEAT  # type: ignore


from pypr3.core import ResourceManager, AssetCategory
from pypr3.renderer import Shader
from pypr3.renderer.texture import TextureConverter
from pypr3.renderer.registry import TextureRegistry

if TYPE_CHECKING:
    from pypr3.renderer import Renderer

BLOCK_RENDER_SCALE = 8
RING_RENDER_SCALE = 4


class BlockRenderer:
    def __init__(self, renderer: Renderer, resource_manager: ResourceManager) -> None:
        self._renderer = renderer
        self._resource_manager = resource_manager

        self.block_fbo1: mgl.Framebuffer | None = None
        self.block_fbo2: mgl.Framebuffer | None = None
        self.sub_block_fbo: mgl.Framebuffer | None = None
        self.compose_fbo: mgl.Framebuffer | None = None
        self.ring_fbo: mgl.Framebuffer | None = None
        self.temp_scene_fbo: mgl.Framebuffer | None = None

        self.source_block_fbo: mgl.Framebuffer | None = None
        self.target_block_fbo: mgl.Framebuffer | None = None

        self._init_shaders()

    def _init_shaders(self):
        fullscreen_vs = self._resource_manager.get_shader("base", "fullscreen_vert")

        fs = self._resource_manager.get_shader("block", "subtract_blend")
        self._subtract_shader: None | Shader = None

        if fullscreen_vs and fs:
            self._subtract_shader = Shader(
                ctx=self._renderer.ctx,
                vertex_shader=fullscreen_vs,
                fragment_shader=fs,
                vertices=[-1.0, -1.0, 1.0, -1.0, 1.0, 1.0, -1.0, 1.0],
                vertex_format="2f",
                attributes=["in_pos"],
                indices=[0, 1, 2, 0, 3, 2],
            )

        fs = self._resource_manager.get_shader("block", "compose")
        self._compose_shader: None | Shader = None

        if fullscreen_vs and fs:
            self._compose_shader = Shader(
                ctx=self._renderer.ctx,
                vertex_shader=fullscreen_vs,
                fragment_shader=fs,
                vertices=[-1.0, -1.0, 1.0, -1.0, 1.0, 1.0, -1.0, 1.0],
                vertex_format="2f",
                attributes=["in_pos"],
                indices=[0, 1, 2, 0, 3, 2],
            )

            self._compose_shader.set_uniform("u_displaceStrength", 0.1)
            self._compose_shader.set_uniform("u_displaceSpeed", 2.59)
            self._compose_shader.set_uniform("u_displaceScale", (2.13, 1.02))
            self._compose_shader.set_uniform("u_displaceDir", (0.5, 0.5))

        fs = self._resource_manager.get_shader("block", "ring")
        self._ring_shader: None | Shader = None

        if fullscreen_vs and fs:
            self._ring_shader = Shader(
                ctx=self._renderer.ctx,
                vertex_shader=fullscreen_vs,
                fragment_shader=fs,
                vertices=[-1.0, -1.0, 1.0, -1.0, 1.0, 1.0, -1.0, 1.0],
                vertex_format="2f",
                attributes=["in_pos"],
                indices=[0, 1, 2, 0, 3, 2],
            )

        fs = self._resource_manager.get_shader("block", "disabled")
        self._disabled_shader: None | Shader = None

        if fullscreen_vs and fs:
            self._disabled_shader = Shader(
                ctx=self._renderer.ctx,
                vertex_shader=fullscreen_vs,
                fragment_shader=fs,
                vertices=[-1.0, -1.0, 1.0, -1.0, 1.0, 1.0, -1.0, 1.0],
                vertex_format="2f",
                attributes=["in_pos"],
                indices=[0, 1, 2, 0, 3, 2],
            )

            self._disabled_shader.set_uniform(
                "u_fillColor", (0.497, 0.13766898, 0.13766898)
            )
            self._disabled_shader.set_uniform("u_fillOpacity", 0.4)
            self._disabled_shader.set_uniform(
                "u_sparkTint", (0.31132078, 0.077830195, 0.077830195)
            )
            self._disabled_shader.set_uniform("u_sparkOpacity", 3.5)
            self._disabled_shader.set_uniform("u_sparkScale", (3, 1.2))
            self._disabled_shader.set_uniform("u_sparkDisplaceStrength", 2.29)
            self._disabled_shader.set_uniform("u_sparkDisplaceScale", (0.5, 0.2))
            self._disabled_shader.set_uniform("u_sparkDisplaceSpeed", 0.3)
            self._disabled_shader.set_uniform("u_sparkDisplaceDir", (1, 1))

        fs = self._resource_manager.get_shader("block", "ready")
        self._ready_shader: None | Shader = None

        if fullscreen_vs and fs:
            self._ready_shader = Shader(
                ctx=self._renderer.ctx,
                vertex_shader=fullscreen_vs,
                fragment_shader=fs,
                vertices=[-1.0, -1.0, 1.0, -1.0, 1.0, 1.0, -1.0, 1.0],
                vertex_format="2f",
                attributes=["in_pos"],
                indices=[0, 1, 2, 0, 3, 2],
            )

            self._ready_shader.set_uniform("u_shineColor", (1, 1, 1))
            self._ready_shader.set_uniform("u_shineBright", 0.12)
            self._ready_shader.set_uniform("u_shineSpeed", 37.9)

        fs = self._resource_manager.get_shader("block", "active")
        self._active_shader: None | Shader = None

        if fullscreen_vs and fs:
            self._active_shader = Shader(
                ctx=self._renderer.ctx,
                vertex_shader=fullscreen_vs,
                fragment_shader=fs,
                vertices=[-1.0, -1.0, 1.0, -1.0, 1.0, 1.0, -1.0, 1.0],
                vertex_format="2f",
                attributes=["in_pos"],
                indices=[0, 1, 2, 0, 3, 2],
            )

            self._active_shader.set_uniform(
                "u_fillColor", (0.7132075, 0.23549296, 0.23549296)
            )
            self._active_shader.set_uniform("u_fillOpacity", 0.667)
            self._active_shader.set_uniform("u_fillStrength", 0.667)
            self._active_shader.set_uniform("u_edgeColor", (1, 0.33018857, 0.33018857))
            self._active_shader.set_uniform("u_edgeOpacity", 0.8)
            self._active_shader.set_uniform("u_sparkTint", (1, 0.28490567, 0.28490567))
            self._active_shader.set_uniform("u_sparkOpacity", 5.69)
            self._active_shader.set_uniform("u_sparkScale", (3, 1.2))
            self._active_shader.set_uniform("u_sparkDisplaceStrength", 2.39)
            self._active_shader.set_uniform("u_sceneDisplaceStrength", 0.15)
            self._active_shader.set_uniform("u_displaceScale", (0.8, 0.3))
            self._active_shader.set_uniform("u_displaceSpeed", 1.5)
            self._active_shader.set_uniform("u_displaceDir", (1, 1))
            self._active_shader.set_uniform("u_displaceBlendAlpha", 0.411)
            self._active_shader.set_uniform("u_pixelSize", 6)
            self._active_shader.set_uniform("u_hueShift", 0.2)

        with self._resource_manager.open(
            self._resource_manager.get_path(AssetCategory.TEXTURE, "block_displace.png")
        ) as f:
            texture = cast(
                mgl.Texture, TextureConverter.from_bytes(self._renderer.ctx, f.read())
            )

            glBindTexture(GL_TEXTURE_2D, texture.glo)
            glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_MIRRORED_REPEAT)
            glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_MIRRORED_REPEAT)
            glBindTexture(GL_TEXTURE_2D, 0)

            texture.filter = (mgl.NEAREST, mgl.NEAREST)

            TextureRegistry.register("block.displace", texture)

        with self._resource_manager.open(
            self._resource_manager.get_path(AssetCategory.TEXTURE, "block_spark.png")
        ) as f:
            texture = cast(
                mgl.Texture, TextureConverter.from_bytes(self._renderer.ctx, f.read())
            )

            texture.repeat_x = True
            texture.repeat_y = True

            texture.filter = (mgl.NEAREST, mgl.NEAREST)

            TextureRegistry.register("block.spark", texture)

    def _get_block_render_size(self, screen_size: tuple[int, int]) -> tuple[int, int]:
        return (
            screen_size[0] // BLOCK_RENDER_SCALE,
            screen_size[1] // BLOCK_RENDER_SCALE,
        )

    def _get_ring_render_size(self, screen_size: tuple[int, int]) -> tuple[int, int]:
        return (
            screen_size[0] // RING_RENDER_SCALE,
            screen_size[1] // RING_RENDER_SCALE,
        )

    def _resize_block_fbo(
        self,
        fbo: mgl.Framebuffer | None,
        size: tuple[int, int],
        components: int = 4,
        swizzle: str = "RGB1",
        dtype: str = "f1",
    ) -> mgl.Framebuffer:
        if fbo is None or fbo.size != size:
            if not fbo is None:
                fbo.release()

            new_fbo = self._renderer.create_frame_buffer(
                size,
                components,
                filter=(mgl.NEAREST, mgl.NEAREST),
                swizzle=swizzle,
                dtype=dtype,
            )

            new_fbo.viewport = (0, 0, size[0], size[1])

            return new_fbo
        else:
            return fbo

    def begin(self, screen_size: tuple[int, int], rpen_subtract: bool = False):
        self.block_fbo1 = self._resize_block_fbo(
            self.block_fbo1, self._get_block_render_size(screen_size)
        )
        self.block_fbo2 = self._resize_block_fbo(
            self.block_fbo2, self._get_block_render_size(screen_size)
        )
        self.sub_block_fbo = self._resize_block_fbo(
            self.sub_block_fbo,
            self._get_block_render_size(screen_size),
            dtype="f4" if rpen_subtract else "f1",
        )
        self.temp_scene_fbo = self._resize_block_fbo(self.temp_scene_fbo, screen_size)

        if self._subtract_shader:
            self._subtract_shader.set_uniform("u_RPENSubtract", rpen_subtract)

        self.source_block_fbo: mgl.Framebuffer | None = self.block_fbo1
        self.target_block_fbo: mgl.Framebuffer | None = self.block_fbo2

        self.source_block_fbo.use()
        self.source_block_fbo.clear()

        self._renderer.set_blend(True, (mgl.ONE, mgl.ONE))

    def subtract_begin(self, screen_size: tuple[int, int]):
        if self.sub_block_fbo is None:
            return

        self.sub_block_fbo.use()
        self.sub_block_fbo.clear()

        self._renderer.set_blend(True, (mgl.ONE, mgl.ONE))

    def subtract_end(self, screen_size: tuple[int, int]):
        if (
            self.source_block_fbo is None
            or self.target_block_fbo is None
            or self.sub_block_fbo is None
            or self._subtract_shader is None
        ):
            return

        self.target_block_fbo.use()
        self.target_block_fbo.clear()

        self._subtract_shader.set_uniform("u_blockTex", 0)
        self._subtract_shader.set_uniform("u_subtractTex", 1)

        cast(mgl.Texture, self.source_block_fbo.color_attachments[0]).use(0)
        cast(mgl.Texture, self.sub_block_fbo.color_attachments[0]).use(1)

        self._subtract_shader.render(mgl.TRIANGLE_STRIP)

        self.source_block_fbo, self.target_block_fbo = (
            self.target_block_fbo,
            self.source_block_fbo,
        )

        self._renderer.set_blend(True)

    def end(self, time: float, screen_size: tuple[int, int]):
        self._compose(time, screen_size)

        self._renderer.ctx.screen.use()

        self._renderer.set_blend(True)

    def _compose(self, time: float, screen_size: tuple[int, int]):
        if (
            self._compose_shader is None
            or self.source_block_fbo is None
            or self.sub_block_fbo is None
            or self._ring_shader is None
        ):
            return

        displace_tex = TextureRegistry.get("block.displace")

        if displace_tex is None:
            return

        self._renderer.set_blend(False)

        block_render_size = self._get_block_render_size(screen_size)
        ring_render_size = self._get_ring_render_size(screen_size)
        self.compose_fbo = self._resize_block_fbo(self.compose_fbo, block_render_size)
        self.ring_fbo = self._resize_block_fbo(
            self.ring_fbo, ring_render_size, components=1
        )

        # Compose

        self.compose_fbo.use()
        self.compose_fbo.clear()

        self._compose_shader.set_uniform("u_time", time)

        self._compose_shader.set_uniform("u_blockTex", 0)
        self._compose_shader.set_uniform("u_displaceTex", 1)

        cast(mgl.Texture, self.source_block_fbo.color_attachments[0]).use(0)
        displace_tex.use(1)

        self._compose_shader.render(mgl.TRIANGLE_STRIP)

        # Ring

        self.ring_fbo.use()
        self.ring_fbo.clear()

        self._ring_shader.set_uniform("u_screenSize", ring_render_size)

        self._ring_shader.set_uniform("u_composeTex", 0)

        cast(mgl.Texture, self.compose_fbo.color_attachments[0]).use(0)

        self._ring_shader.render(mgl.TRIANGLE_STRIP)

        self._renderer.set_blend(True)

    def render_disabled(self, time: float, screen_size: tuple[int, int]):
        displace_tex = TextureRegistry.get("block.displace")
        spark_tex = TextureRegistry.get("block.spark")

        if (
            self._disabled_shader is None
            or self.compose_fbo is None
            or self.temp_scene_fbo is None
            or displace_tex is None
            or spark_tex is None
        ):
            return

        self._renderer.set_blend(False)

        self._disabled_shader.set_uniform("u_time", time)

        self._disabled_shader.set_uniform("u_sceneTex", 0)
        self._disabled_shader.set_uniform("u_composeTex", 1)
        self._disabled_shader.set_uniform("u_displaceTex", 2)
        self._disabled_shader.set_uniform("u_sparkTex", 3)

        self._renderer.ctx.copy_framebuffer(
            self.temp_scene_fbo, self._renderer.ctx.screen
        )

        cast(mgl.Texture, self.temp_scene_fbo.color_attachments[0]).use(0)
        cast(mgl.Texture, self.compose_fbo.color_attachments[0]).use(1)
        displace_tex.use(2)
        spark_tex.use(3)

        self._disabled_shader.render(mgl.TRIANGLE_STRIP)

        self._renderer.set_blend(True)

    def render_ready(self, time: float, screen_size: tuple[int, int]):
        if (
            self._ready_shader is None
            or self.compose_fbo is None
            or self.temp_scene_fbo is None
        ):
            return

        self._renderer.set_blend(False)

        self._ready_shader.set_uniform("u_time", time)

        self._ready_shader.set_uniform("u_sceneTex", 0)
        self._ready_shader.set_uniform("u_composeTex", 1)

        self._renderer.ctx.copy_framebuffer(
            self.temp_scene_fbo, self._renderer.ctx.screen
        )

        cast(mgl.Texture, self.temp_scene_fbo.color_attachments[0]).use(0)
        cast(mgl.Texture, self.compose_fbo.color_attachments[0]).use(1)

        self._ready_shader.render(mgl.TRIANGLE_STRIP)

        self._renderer.set_blend(True)

    def render_active(self, time: float, screen_size: tuple[int, int]):
        displace_tex = TextureRegistry.get("block.displace")
        spark_tex = TextureRegistry.get("block.spark")

        if (
            self._active_shader is None
            or self.compose_fbo is None
            or self.ring_fbo is None
            or self.temp_scene_fbo is None
            or displace_tex is None
            or spark_tex is None
        ):
            return

        self._renderer.set_blend(False)

        self._active_shader.set_uniform("u_screenSize", screen_size)
        self._active_shader.set_uniform("u_time", time)

        self._active_shader.set_uniform("u_sceneTex", 0)
        self._active_shader.set_uniform("u_composeTex", 1)
        self._active_shader.set_uniform("u_ringTex", 2)
        self._active_shader.set_uniform("u_displaceTex", 3)
        self._active_shader.set_uniform("u_sparkTex", 4)

        self._renderer.ctx.copy_framebuffer(
            self.temp_scene_fbo, self._renderer.ctx.screen
        )

        cast(mgl.Texture, self.temp_scene_fbo.color_attachments[0]).use(0)
        cast(mgl.Texture, self.compose_fbo.color_attachments[0]).use(1)
        cast(mgl.Texture, self.ring_fbo.color_attachments[0]).use(2)
        displace_tex.use(3)
        spark_tex.use(4)

        self._active_shader.render(mgl.TRIANGLE_STRIP)

        self._renderer.set_blend(True)
