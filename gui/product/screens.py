"""
screens.py - Everything around the jobs: home, the comic, crew, jobs, kit,
how to play, trophies and credits.
"""

import math

import pygame

from gui import hires
from gui.audio import audio
from gui.product import kit
from gui.product.kit import Button, Screen
from gui.theme import WINDOW_WIDTH, WINDOW_HEIGHT
from heist import rating, writing
from heist.crew import CREW, CREW_BY_KEY, GADGETS, GUARD_KINDS
from heist.levels import LEVELS, LEVELS_BY_NUMBER
from heist.progress import ACHIEVEMENTS

CX = WINDOW_WIDTH // 2
PAGES = 10
PAGE_SECONDS = 5.5          # the comic turns its own pages at this pace


class HomeScreen(Screen):
    def __init__(self, app):
        super().__init__(app)
        progress = app.progress
        done = progress.cleared_count()
        if done == 0:
            play = "START YOUR CAREER"
        elif done == len(LEVELS):
            play = "REPLAY THE LAST CACHE"
        else:
            play = f"CONTINUE:  JOB {progress.next_job():02d}"
        entries = [(play, "play"), ("PICK A JOB", "jobs"), ("THE CREW", "crew"), ("THE GUARDS", "guards"),
                   ("AI & DSA LAB", "lab"), ("THE CAREER PLAN", "story"), ("HOW TO PLAY", "how")]
        self.buttons = [Button(label, action, (CX - 190, 282 + index * 47, 380, 39), size=24, primary=index == 0)
                        for index, (label, action) in enumerate(entries)]
        self.buttons += [Button("CAREER", "career", (40, 650, 140, 40), size=20),
                         Button("TROPHIES", "trophies", (190, 650, 140, 40), size=20),
                         Button("SETTINGS", "settings", (WINDOW_WIDTH - 480, 650, 140, 40), size=20),
                         Button("CREDITS", "credits", (WINDOW_WIDTH - 330, 650, 140, 40), size=20),
                         Button("QUIT", "quit", (WINDOW_WIDTH - 180, 650, 140, 40), size=20)]

    def on_action(self, action):
        app = self.app
        if action == "play":
            app.play_job(app.progress.next_job())
        elif action == "jobs":
            app.show_jobs()
        elif action == "crew":
            app.show_crew()
        elif action == "guards":
            app.show_guards()
        elif action == "lab":
            app.show_main_menu()
        elif action == "story":
            app.show_comic()
        elif action == "how":
            app.show_how(self)
        elif action == "trophies":
            app.show_trophies()
        elif action == "career":
            app.show_career()
        elif action == "settings":
            app.show_settings(self)
        elif action == "credits":
            app.show_credits()
        elif action == "quit":
            app.exit_game()

    def on_escape(self):
        pass

    def draw(self, surface):
        surface.blit(kit.sunburst(kit.TEAL), (0, 0))
        bob = math.sin(self.time * 2.2) * 6
        kit.title(surface, "GRAND THEFT", 92, (CX, 86), kit.CREAM)
        kit.title(surface, "ALGORITHM", 124, (CX, 176 + bob * 0.3), kit.YELLOW)
        kit.text(surface, "CACHE ME IF YOU CAN", 30, kit.CREAM, (CX, 250), family="comic", outline=kit.INK)
        frame = int(self.time * 7) % 3
        thief = kit.picture(f"crew/{self.app.progress.thief}_walk{frame}", 330)
        surface.blit(thief, thief.get_rect(midbottom=(250, 600 + bob)))
        guard = kit.picture(f"guard/walk{frame}", 330, flip=True)
        surface.blit(guard, guard.get_rect(midbottom=(WINDOW_WIDTH - 250, 600 - bob)))
        self.draw_buttons(surface)
        kit.text(surface, writing.TAGLINE, 18, kit.CREAM, (CX, 622), family="bubble")
        stars = self.app.progress.total_stars()
        kit.text(surface, f"{self.app.progress.cleared_count()} of {len(LEVELS)} jobs done   /   {stars} of "
                 f"{len(LEVELS) * 3} stars", 15, kit.MINT, (CX, 668))
        kit.text(surface, "Current occupation: " + writing.CAREER_TITLE, 12, (190, 226, 214), (CX, 696), bold=False)


class ComicScreen(Screen):
    """The opening comic, "The Career Plan": ten pages with their own soundtrack."""
    music = "comic"

    def __init__(self, app, then=None):
        super().__init__(app)
        self.page = 1
        self.page_time = 0.0
        self.turn = 1.0             # 0 = the turn just started, 1 = done
        self.then = then or app.show_home

    def handle_event(self, event):
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.finish()
        elif event.type == pygame.KEYDOWN and event.key in (pygame.K_LEFT, pygame.K_a, pygame.K_BACKSPACE):
            self.go(-1)
        elif event.type == pygame.KEYDOWN or (event.type == pygame.MOUSEBUTTONDOWN and event.button == 1):
            self.go(1)

    def go(self, step):
        page = self.page + step
        if page > PAGES:
            self.finish()
        elif page >= 1:
            self.page = page
            self.page_time = 0.0
            self.turn = 0.0
            audio.play("page_turn")

    def finish(self):
        self.app.settings.set("story_seen", True)
        self.then()

    def update(self, dt):
        super().update(dt)
        self.page_time += dt
        self.turn = min(1.0, self.turn + dt * 4)
        if self.page_time > PAGE_SECONDS:
            self.go(1)

    def draw(self, surface):
        image = kit.picture(f"story/page{self.page:02d}.jpg")
        if self.turn < 1.0 and self.page > 1:
            surface.blit(kit.picture(f"story/page{self.page - 1:02d}.jpg"), (0, 0))
            slide = int((1 - (1 - self.turn) ** 3) * WINDOW_WIDTH)
            surface.blit(image, (WINDOW_WIDTH - slide, 0))
        else:
            surface.blit(image, (0, 0))
        share = (self.page - 1 + min(1.0, self.page_time / PAGE_SECONDS)) / PAGES
        pygame.draw.rect(surface, kit.INK, (0, WINDOW_HEIGHT - 6, WINDOW_WIDTH, 6))
        pygame.draw.rect(surface, kit.YELLOW, (0, WINDOW_HEIGHT - 6, int(WINDOW_WIDTH * share), 6))
        kit.text(surface, "ENTER next   /   ESC skip", 14, kit.CREAM, (WINDOW_WIDTH - 20, WINDOW_HEIGHT - 22),
                 "midright", outline=kit.INK)


class CrewScreen(Screen):
    backdrop = kit.TEAL

    def __init__(self, app, then=None):
        super().__init__(app)
        self.then = then or app.show_jobs
        self.cards = [pygame.Rect(70 + index * 390, 110, 360, 520) for index in range(len(CREW))]
        self.buttons = [Button("PICK  " + thief.name.upper(), thief.key,
                               (card.x + 40, card.bottom - 62, card.width - 80, 46), size=24)
                        for thief, card in zip(CREW, self.cards)]
        self.buttons.append(self.back_button())
        keys = [thief.key for thief in CREW]
        self.selected = keys.index(app.progress.thief)

    def on_action(self, action):
        if action == "back":
            self.app.show_home()
        else:
            self.app.progress.choose_thief(action)
            self.then()

    def draw(self, surface):
        surface.blit(kit.sunburst(kit.TEAL), (0, 0))
        kit.title(surface, "PICK YOUR THIEF", 64, (CX, 56))
        for index, (thief, card) in enumerate(zip(CREW, self.cards)):
            chosen = index == self.selected
            kit.panel(surface, card.move(0, -8 if chosen else 0), kit.CREAM if chosen else kit.PAPER, radius=20)
            top = card.y - (8 if chosen else 0)
            pose = kit.picture(f"crew/{thief.key}_pose", 200)
            bob = math.sin(self.time * 3 + index) * 4 if chosen else 0
            surface.blit(pose, pose.get_rect(midbottom=(card.x + 100, top + 222 + bob)))
            x = card.x + 196
            kit.text(surface, thief.name.upper(), 34, kit.INK, (x, top + 40), "midleft", family="comic")
            for row, line in enumerate(kit.wrap(thief.title, 15, 150)):
                kit.text(surface, line, 15, kit.RED, (x, top + 72 + row * 18), "midleft")
            for row, (label, value) in enumerate(thief.stats.items()):
                y = top + 122 + row * 24
                kit.text(surface, label, 12, kit.PLUM, (x, y), "midleft")
                for pip in range(5):
                    colour = kit.TEAL if pip < value else (206, 190, 160)
                    pygame.draw.rect(surface, colour, (x + 62 + pip * 17, y - 6, 13, 12), border_radius=3)
            y = kit.paragraph(surface, '"' + thief.quote + '"', 15, kit.PLUM, (card.x + 24, top + 240, card.width - 48, 60),
                              family="bubble", line_gap=5)
            kit.text(surface, "ALWAYS ON:  " + thief.passive_name.upper(), 15, kit.TEAL, (card.x + 24, y + 14), "midleft", family="comic")
            y = kit.paragraph(surface, thief.passive_text, 13, kit.INK, (card.x + 24, y + 28, card.width - 48, 40), line_gap=4, bold=False)
            kit.text(surface, "Q:  " + thief.move_name.upper(), 15, kit.RED, (card.x + 24, y + 14), "midleft", family="comic")
            kit.paragraph(surface, thief.move_text, 13, kit.INK, (card.x + 24, y + 28, card.width - 48, 60), line_gap=4, bold=False)
        self.draw_buttons(surface)


class GuardsScreen(Screen):
    """Know your enemy: the six sorts of guard, what each does and how to get past him."""
    backdrop = kit.PLUM

    def __init__(self, app):
        super().__init__(app)
        self.buttons = [self.back_button()]

    def on_action(self, action):
        self.app.show_home()

    # What each guard does on his card: (tiles walked a second, is he chasing).
    SHOW = {"regular": (2.7, False), "heavy": (1.8, False), "slim": (4.0, True), "sleepy": (2.2, False),
            "nervous": (2.7, False), "veteran": (2.7, False)}
    NAP_EVERY, NAP_FOR, LIE_DOWN = 7.0, 3.5, 0.35       # seconds: the sleepy guard's card

    def draw(self, surface):
        from gui.product.board import draw_guard, guard_picture
        surface.blit(kit.sunburst(kit.PLUM), (0, 0))
        kit.title(surface, "THE GUARDS", 64, (CX, 52))
        kit.text(surface, "Each has his own uniform, his own build and his own way of going about the job.", 16,
                 kit.CREAM, (CX, 100))
        for index, kind in enumerate(GUARD_KINDS):
            card = pygame.Rect(40 + (index % 3) * 405, 124 + (index // 3) * 292, 390, 278)
            kit.panel(surface, card, kit.CREAM, radius=18)
            speed, chasing = self.SHOW.get(kind.key, (2.7, False))
            lying, drowsy = 0.0, False
            if kind.nap is not None:            # he walks, nods, lies down, sleeps, gets up again
                phase = self.time % self.NAP_EVERY
                awake_for = self.NAP_EVERY - self.NAP_FOR
                lying = min(1.0, max(0.0, (phase - awake_for) / self.LIE_DOWN),
                            max(0.0, (self.NAP_EVERY - phase) / self.LIE_DOWN))
                drowsy = awake_for - 1.6 < phase < awake_for
            height = 150
            width, tall = guard_picture("guard/walk0", kind, height=height).get_size()
            if width > 190 or tall > 160:       # the widest and the tallest are drawn a touch smaller to stay in the box
                height = int(150 * min(190.0 / width, 160.0 / tall))
            draw_guard(surface, (card.x + 100, card.y + 188), kind, self.time, self.time * speed, lying <= 0.0,
                       height=height, lying=lying, drowsy=drowsy, chasing=chasing, shadow=(226, 206, 160))
            x = card.x + 204
            pygame.draw.circle(surface, kit.INK, (x + 12, card.y + 36), 14)
            pygame.draw.circle(surface, kind.colour, (x + 12, card.y + 36), 11)
            kit.text(surface, kind.badge, 15, kit.INK, (x + 12, card.y + 36))
            kit.text(surface, kind.name.upper(), 25, kit.INK, (x + 32, card.y + 36), "midleft", family="comic")
            kit.text(surface, kind.title, 13, kit.RED, (x, card.y + 62), "midleft")
            kit.paragraph(surface, kind.text, 13, kit.INK, (x, card.y + 76, card.right - x - 14, 120), line_gap=5, bold=False)
            kit.text(surface, "HOW TO BEAT HIM", 13, kit.TEAL, (card.x + 20, card.y + 204), "midleft", family="comic")
            kit.paragraph(surface, kind.counter, 14, kit.INK, (card.x + 20, card.y + 216, card.width - 40, 56), line_gap=5)
        self.draw_buttons(surface)


class JobsScreen(Screen):
    backdrop = kit.PLUM

    def __init__(self, app):
        super().__init__(app)
        self.cards = [pygame.Rect(72 + (index % 4) * 290, 112 + (index // 4) * 214, 266, 196)
                      for index in range(len(LEVELS))]
        self.buttons = [Button("", ("job", level.number), card, enabled=app.progress.is_unlocked(level.number))
                        for level, card in zip(LEVELS, self.cards)]
        self.buttons += [Button("PACK KIT", "kit", (CX - 300, 642, 190, 44), size=22),
                         Button("CHANGE THIEF", "crew", (CX - 95, 642, 190, 44), size=22),
                         Button("DAILY HEIST", "daily", (CX + 110, 642, 190, 44), size=22),
                         self.back_button()]
        self.selected = min(app.progress.next_job(), len(LEVELS)) - 1

    def on_action(self, action):
        if action == "back":
            self.app.show_home()
        elif action == "kit":
            self.app.show_kit()
        elif action == "crew":
            self.app.show_crew()
        elif action == "daily":
            self.app.show_daily()
        else:
            self.app.play_job(action[1])

    @staticmethod
    def _thumbnail(level):
        """The job's vault in small: the same floor, walls and frame the board draws."""
        def build():
            from gui.product.board import Board
            return pygame.transform.smoothscale(Board(level, level.build_vault()).still(), (238, 136))
        return kit.remember(("thumb", level.number), build)

    def draw(self, surface):
        surface.blit(kit.sunburst(kit.PLUM), (0, 0))
        kit.title(surface, "PICK A JOB", 64, (CX, 56))
        progress = self.app.progress
        for index, (level, card) in enumerate(zip(LEVELS, self.cards)):
            chosen = index == self.selected
            open_job = progress.is_unlocked(level.number)
            kit.panel(surface, card, kit.YELLOW if chosen and open_job else kit.CREAM, radius=16)
            thumb = self._thumbnail(level)
            surface.blit(thumb, (card.x + 14, card.y + 12))
            pygame.draw.rect(surface, kit.INK, (card.x + 14, card.y + 12, 238, 136), 3, border_radius=4)
            if not open_job:
                veil = kit.remember("locked_job_veil", lambda: hires.Layer((238, 136), pygame.SRCALPHA))
                veil.fill((30, 18, 38, 215))
                surface.blit(veil, (card.x + 14, card.y + 12))
                lock = kit.picture("props/padlock", 40)
                surface.blit(lock, lock.get_rect(center=(card.centerx, card.y + 66)))
                kit.text(surface, f"Finish job {level.number - 1:02d} first", 14, kit.CREAM, (card.centerx, card.y + 108))
            pygame.draw.circle(surface, kit.INK, (card.x + 30, card.y + 28), 17)
            kit.text(surface, f"{level.number:02d}", 17, kit.YELLOW, (card.x + 30, card.y + 28), family="comic")
            if progress.is_cleared(level.number):
                kit.stars(surface, progress.stars(level.number), (card.right - 52, card.y + 30), 10, 2)
                medals = progress.medal_count(level.number)
                kit.text(surface, f"{medals}/3 medals", 12, kit.CREAM, (card.right - 52, card.y + 132), outline=kit.INK)
            kit.text(surface, level.name.upper(), 23, kit.INK if open_job else (120, 104, 110),
                     (card.centerx, card.bottom - 24), family="comic")
        level = LEVELS[self.selected] if self.selected < len(LEVELS) else None
        if level is not None:
            if progress.is_unlocked(level.number):
                best = progress.best_steps(level.number)
                extra = f"shortest route {rating.par_steps(level)} steps" + (f"   /   your best {best}" if best else "")
                kit.text(surface, level.tagline, 19, kit.CREAM, (CX, 556), family="bubble")
                kit.text(surface, "New here: " + level.teaches + "   /   " + extra, 15, kit.MINT, (CX, 586))
            else:
                kit.text(surface, "Locked. Banks are robbed in order here, like a proper queue.", 18, kit.CREAM,
                         (CX, 566), family="bubble")
        thief = CREW_BY_KEY[progress.thief]
        kit.text(surface, f"{thief.name}   /   {progress.cleared_count()} of {len(LEVELS)} cleared   /   "
                 f"{progress.total_stars()} stars", 15, kit.CREAM, (CX, 612))
        for button in self.buttons[len(LEVELS):]:
            button.draw(surface, self.buttons.index(button) == self.selected)


class KitScreen(Screen):
    backdrop = kit.PLUM

    def __init__(self, app):
        super().__init__(app)
        self.thief = CREW_BY_KEY[app.progress.thief]
        self.cards = [pygame.Rect(58 + (index % 4) * 294, 146 + (index // 4) * 222, 280, 204)
                      for index in range(len(GADGETS))]
        self.buttons = [Button("", gadget.key, card, enabled=gadget.key in app.progress.gadgets)
                        for gadget, card in zip(GADGETS, self.cards)]
        self.buttons += [Button("DONE", "back", (CX - 110, 646, 220, 46), size=24), self.back_button()]
        self.unlock_job = {level.unlocks: level.number for level in LEVELS if level.unlocks}

    def on_action(self, action):
        if action == "back":
            self.app.show_jobs()
            return
        progress = self.app.progress
        full = action not in progress.kit and len(progress.packed_kit(self.thief)) >= self.thief.gadget_slots
        progress.toggle_gadget(action, self.thief.gadget_slots)
        if full:
            audio.play("door_denied")               # no pocket left: unpack something first

    def draw(self, surface):
        surface.blit(kit.sunburst(kit.PLUM), (0, 0))
        kit.title(surface, "TOOLKIT", 64, (CX, 56))
        progress = self.app.progress
        packed = progress.packed_kit(self.thief)
        kit.text(surface, f"{self.thief.name} carries {self.thief.gadget_slots} gadgets   /   each works once per job   /   "
                 f"click to pack or unpack   /   {len(packed)} of {self.thief.gadget_slots} packed", 16, kit.CREAM, (CX, 112))
        for index, (gadget, card) in enumerate(zip(GADGETS, self.cards)):
            owned = gadget.key in progress.gadgets
            is_packed = owned and gadget.key in packed
            fill = kit.YELLOW if is_packed else (kit.CREAM if owned else (150, 136, 140))
            kit.panel(surface, card, fill, radius=16, width=6 if index == self.selected else 4)
            size = 64 if kit.picture(f"props/{gadget.key}", 64).get_width() <= 72 else 44     # wide pictures: smaller
            icon = kit.picture(f"props/{gadget.key}", size) if owned else kit.dimmed(f"props/{gadget.key}", size)
            surface.blit(icon, icon.get_rect(center=(card.x + 52, card.y + 50)))
            kit.text(surface, gadget.name.upper(), 26, kit.INK, (card.x + 96, card.y + 50), "midleft", family="comic")
            if owned:
                kit.paragraph(surface, gadget.text, 15, kit.INK, (card.x + 20, card.y + 96, card.width - 40, 70), line_gap=5)
                slot = packed.index(gadget.key) + 1 if is_packed else 0
                kit.text(surface, f"PACKED  /  KEY {slot}" if is_packed else "IN THE CUPBOARD", 15,
                         kit.TEAL if is_packed else kit.PLUM, (card.centerx, card.bottom - 24), family="comic")
            else:
                kit.paragraph(surface, f"Finish job {self.unlock_job.get(gadget.key, 0):02d} to unlock.", 15,
                              (70, 58, 68), (card.x + 20, card.y + 100, card.width - 40, 60))
        kit.text(surface, f"Signature move (Q):  {self.thief.move_name}  -  always with you", 16, kit.MINT, (CX, 616))
        for button in self.buttons[len(GADGETS):]:
            button.draw(surface, self.buttons.index(button) == self.selected)


HOW_ROWS = [
    ("MOVE", "WASD or arrows, or click a tile and A* walks you. On a vent grate, press V to crawl to its twin."),
    ("THE JOB", "Gold key, red lock, loot, green exit. One piece of loot is enough."),
    ("STAY HIDDEN", "Purple tiles are camera beams, yellow tiles are what a guard sees. Do not stand in them."),
    ("LIVES", "Three per job. Caught? You lose one and carry on from that very tile while the guards are dazed."),
    ("Q  /  1 - 4", "Q is your signature stun (needs a guard in reach, then cools down). 1-4 use your packed gadgets."),
    ("LOCKS", "The key's tag has a code; the red lock asks for it its own way. No key? Some locks take a PIN riddle (E)."),
    ("LOCKDOWN", "In an alarm, security can shut the door you opened. It reopens by itself and then needs a rest."),
    ("G  H  T", "G: GlassBrain, the A* route to your next objective. H: learned risk map, and A* avoids it. T: tech notes."),
    ("POWER CUT", "Bijli gayi! For a few seconds you see only guards, cameras and their beams. It comes back."),
    ("STUCK?", "Pause (P) and pick 'Need a hand?'. The trained Thief AI plays the job. Space takes over."),
    ("STARS", "Escape. Escape without losing a life. Do it in at most 1.6 times the shortest route."),
]


class HowScreen(Screen):
    def __init__(self, app, previous):
        super().__init__(app)
        self.previous = previous
        self.buttons = [self.back_button()]

    def on_action(self, action):
        if hasattr(self.previous, "phase"):         # came from a paused job: go straight back to it
            self.app.resume(self.previous)
        else:
            self.app.show(self.previous)

    def draw(self, surface):
        surface.blit(kit.sunburst(kit.TEAL), (0, 0))
        kit.title(surface, "HOW TO PLAY", 60, (CX, 50))
        for index, (name, words) in enumerate(HOW_ROWS):
            row = pygame.Rect(90, 96 + index * 54, 1100, 46)
            kit.panel(surface, row, kit.TEAL_DARK, radius=10, drop=0, width=2)
            kit.text(surface, name, 21, kit.YELLOW, (row.x + 100, row.centery), family="comic")
            kit.text(surface, words, 15 if len(words) < 96 else 14, kit.CREAM, (row.x + 210, row.centery), "midleft")
        self.draw_buttons(surface)


class TrophiesScreen(Screen):
    """Every trophy on one screen: two columns, as many rows as it takes, sized to fit."""
    backdrop = kit.PLUM
    TOP, BOTTOM = 124, 704      # the cards are laid out between these two lines

    def __init__(self, app):
        super().__init__(app)
        self.buttons = [self.back_button()]

    def on_action(self, action):
        self.app.show_home()

    def cards(self):
        """[(trophy, rectangle)]: the row height shrinks until all of them fit on the screen."""
        rows = (len(ACHIEVEMENTS) + 1) // 2
        step = min(94, (self.BOTTOM - self.TOP) // rows)
        placed = []
        for index, trophy in enumerate(ACHIEVEMENTS):
            card = pygame.Rect(70 + (index % 2) * 580, self.TOP + (index // 2) * step, 560, step - 12)
            if index == len(ACHIEVEMENTS) - 1 and index % 2 == 0:
                card.centerx = CX               # an odd one out sits in the middle of the last row
            placed.append((trophy, card))
        return placed

    def draw(self, surface):
        surface.blit(kit.sunburst(kit.PLUM), (0, 0))
        earned = self.app.progress.achievements
        kit.title(surface, "TROPHY CABINET", 60, (CX, 52))
        kit.text(surface, f"{len(earned)} of {len(ACHIEVEMENTS)} earned", 16, kit.CREAM, (CX, 100))
        for (key, name, words), card in self.cards():
            have = key in earned
            kit.panel(surface, card, kit.CREAM if have else (120, 104, 116), radius=14, drop=4)
            size = min(52, card.height - 20)
            icon = kit.picture("props/trophy", size) if have else kit.dimmed("props/trophy", size)
            surface.blit(icon, icon.get_rect(center=(card.x + 50, card.centery)))
            kit.text(surface, name.upper(), 23, kit.INK if have else (62, 50, 62), (card.x + 98, card.centery - 13),
                     "midleft", family="comic")
            kit.text(surface, words, 14, kit.PLUM if have else (62, 50, 62), (card.x + 98, card.centery + 14), "midleft")
        self.draw_buttons(surface)


class CreditsScreen(Screen):
    """The credits roll up the middle of the screen in one centred column and fade
    at both ends.  The crew runs along the bottom, below the text, with the guard after them."""
    TOP, BOTTOM = 76, 548       # the credits are shown between these two lines
    FADE = 56                   # ...and fade in and out over this many pixels
    SPEED = 46                  # pixels a second
    WIDTH = 820                 # a line of the smaller text wraps at this width
    GAP = 46                    # between two entries
    GROUND = 704                # where the runners' feet are

    def __init__(self, app):
        super().__init__(app)
        self.buttons = [self.back_button()]
        self.lines, self.height = self._lay_out()

    def _lay_out(self):
        """[(how far down, kind, words)] for every line, and the height of the whole roll."""
        lines, y = [], 0
        for index, (head, body) in enumerate(writing.CREDITS):
            lines.append((y, "title" if index == 0 else "head", head if index == 0 else head.upper()))
            y += 78 if index == 0 else 44
            for line in kit.wrap(body, 17, self.WIDTH, "bubble"):
                lines.append((y, "body", line))
                y += 24
            y += self.GAP
        return lines, y - self.GAP

    def on_action(self, action):
        self.app.show_home()

    def _fade(self):
        """White, clear at the top and bottom edge: multiplied onto the roll it fades the text there."""
        def build():
            tall = self.BOTTOM - self.TOP
            mask = hires.Layer((WINDOW_WIDTH, tall), pygame.SRCALPHA)
            mask.fill((255, 255, 255, 255))
            for row in range(self.FADE):
                shade = (255, 255, 255, int(255 * row / float(self.FADE)))
                pygame.draw.line(mask, shade, (0, row), (WINDOW_WIDTH, row))
                pygame.draw.line(mask, shade, (0, tall - 1 - row), (WINDOW_WIDTH, tall - 1 - row))
            return mask
        return kit.remember("credits_fade", build)

    def draw(self, surface):
        surface.blit(kit.sunburst(kit.TEAL), (0, 0))
        tall = self.BOTTOM - self.TOP
        roll = kit.remember("credits_roll", lambda: hires.Layer((WINDOW_WIDTH, tall), pygame.SRCALPHA))
        roll.fill((0, 0, 0, 0))
        top = tall - (self.time * self.SPEED) % (self.height + tall + 60)       # starts below, leaves at the top
        for down, kind, words in self.lines:
            y = top + down
            if not -90 < y < tall + 10:
                continue
            # Headings have a drop shadow and no outline.  In this narrow font an outline
            # closes the gaps between the letters and the line turns into a dark bar
            # that looks like a box drawn round the text.
            if kind == "title":
                kit.text(roll, words, 70, kit.YELLOW, (CX, y), "midtop", family="comic", shadow=kit.INK)
            elif kind == "head":
                kit.text(roll, words, 32, kit.YELLOW, (CX, y), "midtop", family="comic", shadow=kit.INK)
            else:
                kit.text(roll, words, 17, kit.CREAM, (CX, y), "midtop", family="bubble")
        roll.blit(self._fade(), (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        surface.blit(roll, (0, self.TOP))
        frame = int(self.time * 8) % 3
        guard_x = (self.time * 150) % (WINDOW_WIDTH + 900) - 160                # the guard, and the crew ahead of him
        guard = kit.picture(f"guard/walk{frame}", 124)
        surface.blit(guard, guard.get_rect(midbottom=(guard_x, self.GROUND)))
        for index, thief in enumerate(CREW):
            image = kit.picture(f"crew/{thief.key}_walk{frame}", 112)
            surface.blit(image, image.get_rect(midbottom=(guard_x + 300 + index * 150, self.GROUND)))
        self.draw_buttons(surface)
