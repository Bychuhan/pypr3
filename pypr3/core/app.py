import time
import sys
import os
import mimetypes
from pathlib import Path
from tkinter.filedialog import askopenfilename


import pygame
from loguru import logger


import pypr3
from pypr3.core import Window, ResourceManager
from pypr3.player import Player
from pypr3.renderer import Renderer

LOG_FILE = "app.log"


class App:
    def __init__(self) -> None:
        pygame.init()
        mimetypes.init()

        logger.remove()
        logger.add(sys.stderr)
        logger.add(LOG_FILE)

        logger.info(f"pypr3 {pypr3.__version__}")

        self.resource_manager = ResourceManager(self._resource_path("resources"))

        logger.debug(f"Resource root: {self.resource_manager.root}")

        self.window = Window(970, 600, "pypr3", resizable=True)
        self.window.create()

        self.renderer = Renderer(self.resource_manager, screen_size=(970, 600))
        self.renderer.set_blend(True)

        self.player = Player(self.resource_manager, self.renderer)
        self.player.init_assets()

    @staticmethod
    def _resource_path(relative_path: str) -> str:
        if hasattr(sys, "_MEIPASS"):
            base_path = getattr(sys, "_MEIPASS")
        else:
            base_path = os.path.abspath(".")
        return os.path.join(base_path, relative_path)

    def run(self) -> None:
        try:
            self.select_chart()
            self.main_loop()
        finally:
            self.exit()

    def select_chart(self) -> None:
        audio_types = " ".join(
            [f"*{k}" for k, v in mimetypes.types_map.items() if v.startswith("audio/")]
        )
        image_types = " ".join(
            [f"*{k}" for k, v in mimetypes.types_map.items() if v.startswith("image/")]
        )

        chart_path = Path(askopenfilename(filetypes=(("Chart", "*.json *.zip *.pez"),)))

        if chart_path.suffix in (".zip", ".pez"):
            self.player.load_pez(chart_path)
        else:
            self.player.load_chart(chart_path)
            self.player.load_music(askopenfilename(filetypes=(("Audio", audio_types),)))
            self.player.load_illustration(
                askopenfilename(filetypes=(("Image", image_types),))
            )

    def main_loop(self) -> None:
        frame_count = 0
        fps_timer = time.time()

        logger.info("Starting playback")

        st = time.time()
        self.player.play_music()

        running = True
        while running:
            events = pygame.event.get()

            for event in events:
                if event.type == pygame.QUIT:
                    running = False

            if not running:
                break

            self.window.handle_events(events)
            self.renderer.handle_events(events)

            screen_size = self.window.size

            self.renderer.clear()

            nowt = time.time() - st
            self.player.update(nowt, screen_size)
            self.player.render(nowt, screen_size)

            pygame.display.flip()

            frame_count += 1
            fps_elapsed = time.time() - fps_timer
            if fps_elapsed >= 1.0:
                logger.debug(f"FPS: {(frame_count / fps_elapsed):.2f}")
                frame_count = 0
                fps_timer = time.time()

    def exit(self) -> None:
        pygame.quit()
