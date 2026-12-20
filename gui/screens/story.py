"""
story.py - The comic-book introduction.

Seven panels tell how the heist begins.  The player is never held up:

    Continue    Right arrow, Enter, Space or a click on the picture
                (the first press finishes the text, the second turns the page)
    Previous    Left arrow or Backspace
    Skip        Esc, at any moment
    Replay      on the last page, or "Story" on the title screen

main.py shows the story only on the very first launch; after that it is
remembered in the settings file as seen.  The artwork is in gui/comic.py.
"""

import pygame

from gui import comic, fx
from gui.audio import audio
from gui.screens.base import Screen
from gui.theme import COLORS, WINDOW_WIDTH, WINDOW_HEIGHT, get_font, draw_text, wrap_text
from gui.widgets import Button, draw_key_hint

FRAME = pygame.Rect(80, 58, 1120, 480)
PAGE_TURN = 0.5                 # seconds a page turn takes
LETTERS_PER_SECOND = 52.0
BLOCK_PAUSE = 0.35              # wait between two text blocks
PAPER = (255, 240, 184)
INK = comic.INK


class StoryScreen(Screen):
    music = "story"
    keyboard_menu = False

    def __init__(self, app):
        super().__init__(app)
        self.index = 0
        self.page_time = 0.0            # seconds on the current page
        self.turn = 1.0                 # 0 = page turn just started, 1 = finished
        self.turn_direction = 1
        self.old_page = None            # a picture of the page being turned away
        self.canvas = pygame.Surface(FRAME.size)
        self.letters = 0.0              # how many letters of the page's text are shown
        self.typed = 0
        self._layout_cache = {}
        self._make_buttons()

    # -- pages ---------------------------------------------------------------
    @property
    def last_page(self):
        return self.index == len(comic.PANELS) - 1

    def _make_buttons(self):
        if self.last_page:
            entries = [("Previous", "previous", True), ("Replay Story", "replay", True),
                       ("Begin the Heist", "continue", True)]
        else:
            entries = [("Previous", "previous", self.index > 0), ("Skip", "skip", True),
                       ("Continue", "continue", True)]
        rects = [(80, 628, 170, 46), (262, 628, 170, 46), (980, 624, 220, 54)]
        self.buttons = [Button(label, action, rect, enabled=enabled,
                               font_size=20 if action == "continue" else 15)
                        for (label, action, enabled), rect in zip(entries, rects)]
        self.selected = 2

    def _go_to(self, index, direction):
        self.old_page = self.canvas.copy()
        self.index = index
        self.turn = 0.0
        self.turn_direction = direction
        self.page_time = 0.0
        self.letters = 0.0
        self.typed = 0
        self._make_buttons()
        audio.play("page_turn")

    def _blocks(self):
        return comic.PANELS[self.index]["text"]

    def _total_letters(self):
        return sum(len(block[1]) + BLOCK_PAUSE * LETTERS_PER_SECOND for block in self._blocks())

    def text_finished(self):
        return self.letters >= self._total_letters()

    def advance(self):
        """Continue: finish the text that is still appearing, or turn the page."""
        if not self.text_finished():
            self.letters = self._total_letters()
        elif self.last_page:
            self.finish()
        else:
            self._go_to(self.index + 1, 1)

    def back(self):
        if self.index > 0:
            self._go_to(self.index - 1, -1)

    def finish(self):
        """Leave the story.  It is marked as seen, so it will not play by itself again."""
        self.app.settings.set("story_seen", True)
        self.app.show_main_menu()

    # -- input -------------------------------------------------------------
    def handle_event(self, event):
        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_RIGHT, pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE,
                             pygame.K_d):
                self.choose("continue")
                return
            if event.key in (pygame.K_LEFT, pygame.K_BACKSPACE, pygame.K_a):
                self.choose("previous")
                return
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if FRAME.collidepoint(event.pos):
                self.choose("continue")
                return
        super().handle_event(event)

    def on_action(self, action):
        if action == "continue":
            self.advance()
        elif action == "previous":
            self.back()
        elif action == "replay":
            self._go_to(0, -1)
        elif action == "skip":
            self.finish()

    def on_escape(self):
        audio.play("ui_back")
        self.finish()

    # -- time ----------------------------------------------------------------
    def update(self, dt):
        super().update(dt)
        self.page_time += dt
        if self.turn < 1.0:
            self.turn = min(1.0, self.turn + dt / PAGE_TURN)
            if self.turn >= 1.0:
                self.old_page = None
            return
        if self.page_time > 0.8 and not self.last_page:
            comic.layers_of(self.index + 1)           # paint the next page while this one is read
        if not self.text_finished():
            self.letters += dt * LETTERS_PER_SECOND
            shown = self._letters_visible()
            if shown > self.typed:                    # a soft tick while the text appears
                audio.play("type_tick", 0.8)
                if self._title_appeared(self.typed, shown):
                    audio.play("comic_hit")
                self.typed = shown

    def _letters_visible(self):
        """How many real letters are on screen (pauses between blocks do not count)."""
        left = self.letters
        shown = 0
        for block in self._blocks():
            count = len(block[1])
            shown += int(max(0, min(count, left)))
            left -= count + BLOCK_PAUSE * LETTERS_PER_SECOND
            if left <= 0:
                break
        return shown

    def _title_appeared(self, before, after):
        start = 0
        for block in self._blocks():
            if block[0] == "title" and before <= start < after:
                return True
            start += len(block[1])
        return False

    # -- drawing -------------------------------------------------------------
    def draw(self, surface):
        surface.fill((5, 6, 11))
        self._draw_page_dots(surface)
        number = f"PART {self.index + 1} OF {len(comic.PANELS)}"
        draw_text(surface, "GRAND THEFT ALGORITHM", get_font(26, False, "display"), COLORS["dim"],
                  (FRAME.x, 18))
        draw_text(surface, number + "   " + comic.PANELS[self.index]["name"],
                  get_font(26, False, "comic"), COLORS["gold"], (FRAME.right, 18), "topright")

        # paint the current page on its own canvas, then slide it into the frame
        whole = self.canvas.get_rect()
        comic.draw_panel_art(self.canvas, whole, self.index, self.page_time)
        self.canvas.blit(fx.vignette(FRAME.size, 120), (0, 0))
        if self.turn >= 1.0:
            self._draw_text_blocks(self.canvas)

        pygame.draw.rect(surface, (0, 0, 0), FRAME.move(8, 9))               # a hard shadow
        old_clip = surface.get_clip()
        surface.set_clip(FRAME)
        if self.turn < 1.0 and self.old_page is not None:
            slide = fx.ease_in_out(self.turn)
            shift = int(FRAME.width * slide) * self.turn_direction
            surface.blit(self.old_page, (FRAME.x - shift, FRAME.y))
            surface.blit(self.canvas, (FRAME.x - shift + FRAME.width * self.turn_direction, FRAME.y))
            seam = FRAME.x - shift + (FRAME.width if self.turn_direction > 0 else 0)
            pygame.draw.rect(surface, INK, (seam - 5, FRAME.y, 10, FRAME.height))
        else:
            surface.blit(self.canvas, FRAME.topleft)
        surface.set_clip(old_clip)
        pygame.draw.rect(surface, (236, 240, 248), FRAME.inflate(6, 6), 3)   # the white edge
        pygame.draw.rect(surface, INK, FRAME.inflate(14, 14), 4)             # the inked border

        self.draw_buttons_row(surface)

    def draw_buttons_row(self, surface):
        for index, button in enumerate(self.buttons):
            button.draw(surface, selected=index == self.selected and button.enabled,
                        primary=button.action == "continue")
        x = draw_key_hint(surface, "LEFT", "previous", (460, 642))
        x = draw_key_hint(surface, "RIGHT / ENTER", "continue", (x, 642))
        draw_key_hint(surface, "ESC", "skip", (x, 642))
        if self.turn >= 1.0 and self.text_finished() and int(self.time * 2) % 2 == 0:
            button = self.buttons[2].rect                       # a nudge once the text is done
            pygame.draw.polygon(surface, COLORS["accent"], [(button.right + 8, button.centery - 8),
                                                            (button.right + 18, button.centery),
                                                            (button.right + 8, button.centery + 8)])

    def _draw_page_dots(self, surface):
        count = len(comic.PANELS)
        left = WINDOW_WIDTH // 2 - (count - 1) * 13
        for index in range(count):
            center = (left + index * 26, 574)
            if index == self.index:
                fx.blit_glow(surface, center, 14, COLORS["gold"], 120)
                pygame.draw.circle(surface, COLORS["gold"], center, 6)
            else:
                pygame.draw.circle(surface, (60, 70, 96) if index > self.index else (130, 110, 60),
                                   center, 4)

    # -- the lettering ---------------------------------------------------------
    def _layout(self, block):
        """Lines and box of one text block (worked out once per block)."""
        key = (self.index, block[1])
        if key not in self._layout_cache:
            kind, text, position, width = block[0], block[1], block[2], block[3]
            if kind == "machine":
                font = get_font(17, True)
            else:
                font = get_font(19, True, "bubble")
            lines = wrap_text(text, font, width - 28) if width else [text]
            height = len(lines) * (font.get_linesize() + 1) + 22
            widest = max(font.size(line)[0] for line in lines) + 28
            self._layout_cache[key] = (font, lines, pygame.Rect(position[0], position[1],
                                                                 widest, height))
        return self._layout_cache[key]

    def _draw_text_blocks(self, surface):
        left = self.letters
        for block in self._blocks():
            if left <= 0:
                break
            shown = int(min(len(block[1]), left))
            done = shown >= len(block[1])
            if block[0] == "title":
                self._draw_title(surface, block, left / max(1, len(block[1])))
            else:
                self._draw_box(surface, block, shown, done)
            left -= len(block[1]) + BLOCK_PAUSE * LETTERS_PER_SECOND

    def _draw_box(self, surface, block, shown, done):
        kind = block[0]
        font, lines, box = self._layout(block)
        tail = block[4] if len(block) > 4 else None
        if kind == "caption":
            pygame.draw.rect(surface, INK, box.move(5, 5))
            pygame.draw.rect(surface, PAPER, box)
            pygame.draw.rect(surface, INK, box, 3)
            color = INK
        elif kind == "speech":
            pygame.draw.rect(surface, INK, box.move(4, 5), border_radius=22)
            if tail:
                base = (box.x + 46, box.bottom - 4)
                pygame.draw.polygon(surface, INK, [(base[0] - 4, base[1]), (base[0] + 32, base[1]),
                                                   (tail[0] - 2, tail[1] + 4)])
                pygame.draw.polygon(surface, (255, 255, 255), [base, (base[0] + 24, base[1]), tail])
            pygame.draw.rect(surface, (255, 255, 255), box, border_radius=22)
            pygame.draw.rect(surface, INK, box, 3, border_radius=22)
            if tail:                                            # hide the border where the tail joins
                pygame.draw.line(surface, (255, 255, 255), (box.x + 50, box.bottom - 2),
                                 (box.x + 66, box.bottom - 2), 4)
            color = INK
        else:                                                   # the machine speaks
            if tail:
                pygame.draw.lines(surface, COLORS["red"], False,
                                  [(box.x + 30, box.y), (box.x + 10, box.y - 20),
                                   (box.x + 26, box.y - 24), tail], 3)
            pygame.draw.rect(surface, (10, 4, 8), box)
            pygame.draw.rect(surface, COLORS["red"], box, 2)
            pygame.draw.rect(surface, COLORS["red"], (box.x, box.y, 6, box.height))
            color = (255, 120, 110)
        y = box.y + 11
        left = shown
        for line in lines:
            if left <= 0:
                break
            piece = line[:left]
            draw_text(surface, piece, font, color, (box.x + 14, y))
            if kind == "machine" and not done and left <= len(line):
                width = font.size(piece)[0]
                pygame.draw.rect(surface, color, (box.x + 16 + width, y + 3, 9, 16))
            left -= len(line) + 1
            y += font.get_linesize() + 1

    def _draw_title(self, surface, block, progress):
        """Big slanted lettering that pops in."""
        pop = fx.ease_out_back(min(1.0, progress * 1.6))
        size = max(12, int(92 * pop))
        font = get_font(size, False, "comic")
        text = block[1]
        center = block[2]
        key = ("story_title", text, size)

        def build():
            face = font.render(text, True, COLORS["gold"])
            edge = font.render(text, True, INK)
            red = font.render(text, True, (200, 30, 36))
            picture = pygame.Surface((face.get_width() + 24, face.get_height() + 24), pygame.SRCALPHA)
            picture.blit(red, (18, 18))
            for dx in range(-4, 5, 2):
                for dy in range(-4, 5, 2):
                    picture.blit(edge, (10 + dx, 10 + dy))
            picture.blit(face, (10, 10))
            return pygame.transform.rotozoom(picture, 5, 1.0)

        picture = fx.remember(key, build)
        surface.blit(picture, picture.get_rect(center=center))
