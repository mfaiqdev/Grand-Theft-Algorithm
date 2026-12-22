# Cache Me If You Can: the campaign edition

This document describes the campaign that was built on top of the original
DSA + AI project: what was studied, what was added, how it is wired to the
existing code, and what was measured.

Run it exactly as before:

```
pip install -r requirements.txt
python main.py
```

No new dependency was added. The save file is `save_game.json` next to
`main.py` (not in git).

## 1. Design assessment

**What the project already did well.** Real algorithms behind every moving
part: own Queue / Stack / MinHeap, four searches on one interface, guards that
chase with A*, a learning thief and a learning security side, a seeded vault
generator with a validator, and a Trap Detector.

**Why it felt like a demonstration.** You chose a "mode", not a mission. There
was no character, no reason to play twice, no way to recover from one mistake,
nothing to unlock, and the algorithms were shown as panels instead of being
something the player uses.

**What was studied.** Reviews and store pages of recent top-down heist and
stealth games (Monaco 2 and its critic round-ups, 2025), and several
"best stealth games" lists for 2026, plus the reference art pack supplied by
the team (comic story, three crew members, toolkit animations, ten vault
layouts, menu mock-ups).

**What was learned.**

* The chase is part of the fun. Reviewers praise heists that go wrong and can
  be rescued; generous checkpoints are seen as a strength, not a weakness.
* Good stealth shows its rules: sight lines, alert state and risk must be
  readable at a glance.
* Character classes with one clear job each give replay value cheaply.
* Short sessions and visible ratings bring players back.
* Stealth games are almost always grim. A funny one is rare.

**Opportunities taken.**

| Idea | Kind | Why it fits this project |
|---|---|---|
| Three lives, carry on from the capture tile | market standard | makes failure recoverable |
| Beams drawn from the real `visible_tiles` sets | market standard | what you see is exactly the rule |
| Three thieves with a trait and a signature move | market inspired | cheap variety, no change to the rules |
| Six gadgets unlocked job by job | market inspired | a reason to continue |
| Stars, route grade, trophies, save file | market standard | a reason to replay |
| **Par is computed by the project's A*** | original | the academic core becomes the scoreboard |
| **"Need a hand?": the trained Thief AI plays your job, you can take over** | original | reinforcement learning as a feature |
| **A building run by the trained Security AI** (jobs 6 and 8) | original | the second agent becomes a level mechanic |
| **Keypad locks that ask DSA questions** | original | humour for the audience this game has |
| **Click to walk with A*, press G for the live route** | original | players use A* without being taught it |
| **Daily Heist from the seeded generator** | original | endless content with no server |
| Rejection e-mails on every briefing and game-over card | original | the story continues between jobs |

## 2. What is in the game now

* **Story.** "The Career Plan", a ten-page comic with its own soundtrack,
  plays on first launch and from the home screen.
* **Crew.** Laibah "The Silent Compiler" (guards notice her later; Heel Toss),
  Sarah "The Bug Bounty Bandit" (25 % less energy per step; Rolling Thunder
  stuns everyone nearby), Faiq "The Unemployed Engineer" (four gadget pockets;
  long-range Bubble Trouble).
* **Eight jobs**, each with something new:

| # | Job | New |
|---|---|---|
| 1 | Payday | moving, key, lock, loot, exit; guided tips |
| 2 | Paper Trail | cameras; first gadget (Smoke); the first power cut |
| 3 | Red Tape | restricted zones and the alert meter; Mouse |
| 4 | The Night Shift | three guards and A* chases; Jammer |
| 5 | Cold Cash | keypad lock with DSA riddles; Drink |
| 6 | The Exchange | the trained Security AI runs the building; Keycard |
| 7 | Blackout | darkness; EMP |
| 8 | The Last Cache | Security AI + keypad + four guards + power cuts: everything at once |

* **Lives and checkpoints** (rules in `heist/game.py`):

| Kept after a capture | Reset after a capture |
|---|---|
| position (the checkpoint is the capture tile) | alert level (back to CALM) and the last sighting |
| key, loot, opened doors, collected items | every chase: guards walk home |
| gadget charges, step count | guards are dazed for 20 ticks (2.5 s) |
| energy (topped up to 25 if lower) | the thief cannot be caught for 10 ticks |

  The third capture ends the job. Retry restarts the job from the beginning.
* **Gadgets** (one use each per job): Smoke, Mouse, Jammer, Drink, Keycard, EMP, UV Torch, Decoy.
  A new gadget packs itself if a pocket is free; otherwise the kit is exactly
  what was packed on the Toolkit screen.
* **Lock puzzles.** The red lock takes the key and a quick code. The key's tag
  carries a random four-digit code and each job's lock wants it typed its own
  way: as written (jobs 1, 2), backwards (3, 4), sorted (5, 6), every digit
  plus one (7, 8). A wrong code raises the alert. The dialog has a clickable
  keypad. The AI coach opens the lock with the key alone
  (`auto_locks`), because an agent cannot type.
* **Lockdown** (jobs 3, 4, 5, 7 and the Daily Heist; on jobs 6 and 8 the
  Security AI decides for itself). While a guard is chasing during an alarm,
  security shuts the door the thief opened. This is the original
  `SECURITY_LOCK_DOOR` action with the original timers: the door shows a
  countdown, opens again by itself after 20 ticks (2.5 s) and cannot be shut
  again for 40 ticks (5 s), shown as a green ring on the door.
* **Two more gadgets**: UV Torch (unlocked by job 7) and Decoy (a hologram
  that nearby guards go to; unlocked by job 8). Once the torch is used, the
  answer every red lock is waiting for is written over that lock for the rest
  of the job, in the dark too: the code from the key's tag changed the way the
  job's lock wants it, or the keypad riddle's answer while the thief has no
  key. `HeistGame.answer_for(door)` is the one rule behind what the torch
  shows and what `solve_lock` and `try_pin` accept. Doors shut by a lockdown
  have no code and are left out, and with no lock left to read the torch is
  not used up.
* **GlassBrain in a job** (`G`): `algorithms/glassbrain.py` runs the real A*
  generator to the current objective and the board shows its path. Only the
  path: the tiles A* expanded on the way are not drawn on the floor, in a job
  or in the Lab, because they read as places to walk. The tech notes (`T`) give
  the path cost, the number expanded and the next MinHeap entries with g, h
  and f; the Search Comparison screen is where expansions are shown side by side.
* **Risk map and risk-aware A\*** (`H`): the Random Forest's tile risk drawn on
  the floor. While it is on, A* plans with cost 1 + 20 x risk per tile, for
  GlassBrain and for click-to-walk. It is the rule `ai/risk_aware.py` uses for
  "A* Risk" in the Algorithm Race, with the same weight.
* **Power cuts** (jobs 2, 4, 5, 6, 8 and the Daily Heist). The first cut
  comes 5 to 8 seconds into the job, sooner than a perfect run can finish;
  the lights stay off for 5 to 7 seconds after a short flicker, and go again
  10 to 15 seconds after they return. The thief then sees
  only itself, the guards with about two tiles of floor around them, the
  cameras, and whatever the torch and camera beams fall on. `G` still draws
  the route. Only the picture changes: a test plays the same moves with and
  without the cut and compares guards, cameras and alert level tick by tick.
  The times are in `heist/levels.py` (`power_cut=(first, length, every)`).
* **Progress.** Jobs unlock in order, stars and best steps are kept, thirteen
  trophies (all on one screen), gadgets unlock by finishing jobs.
* **AI & DSA Lab.** The original Human vs AI, AI vs AI and Algorithm Race
  screens, unchanged. Campaign maps can be raced there by typing their seed
  (900001 to 900008). In a job, `T` opens the tech notes and `G` the A* route.

## 3. How it is built

```
heist/            campaign rules, no Pygame
  levels.py       eight maps + install(): campaign seeds for Vault(seed=...)
  crew.py         thieves and gadgets (all numbers in one place)
  game.py         HeistGame(Game), HeistSecurity(SecuritySystem)
  coach.py        the AI walkthrough (wraps LearnedThiefController)
  rating.py       par and the planner table (uses RouteFollower)
  progress.py     save file, unlocks, trophies
  writing.py      the words
gui/product/      campaign screens
  kit.py board.py play.py screens.py
```

**Nothing in `environment/`, `algorithms/`, `ai/`, `ml/` or `tools/` was
edited** (`git diff main -- environment algorithms ai ml tools` is empty).
The campaign uses them through subclasses and their public functions:

* `HeistGame` subclasses `Game`. It overrides `_check_caught` (lives) and adds
  methods; movement, doors, items, energy, alerts and rewards are inherited.
* `HeistSecurity` subclasses `SecuritySystem`. Before the original
  `Guard.update` / `Camera.update` runs it asks two questions: is this one
  switched off (stun, jammer), and can it notice the thief (smoke, Laibah).
* The Thief AI, the Trap Detector and the route follower rebuild the map from
  the seed in the state. `levels.install()` wraps one function,
  `vault_generator.generate_vault_data`, so the eight campaign seeds return the
  hand-built maps; every other seed is passed through untouched. That is why
  all three work on campaign maps without modification.
* Lures (Mouse) call the original `Guard.send_to`, so the guard walks there
  with the original A* chase.

## 4. The AI walkthrough, measured

The coach is `ai.controllers.LearnedThiefController` with the saved Q-table,
`explore=False`. It adds one rule, shown on screen: press the signature move
when a guard is in reach and chasing or within 3 tiles. No model was retrained
and `ai/models/` is unchanged.

Measured by `tests/test_the_campaign.py` (deterministic, 24 runs):

| | Plain original `Game`, 1 life | Campaign rules, 3 lives, no coach rule | With the coach |
|---|---|---|---|
| Jobs won (Faiq) | 2 of 8 | 2 of 8 | 8 of 8 |
| (measured before lock puzzles and lockdown were added) | | | re-measured after: 8 of 8 |
| All three thieves | | | 24 of 24 |

Without the signature-move rule the agent is caught on six of the eight maps
(traced on job 1: it meets the hallway guard head-on in a corridor two tiles
wide). It was trained on generated vaults, before stuns existed. The
coach therefore does not pretend the bare model can do it; the table above is
the honest picture. A coached win earns one star at most.

Par (A* walking key, lock, loot, exit with no security): 75, 84, 64, 53, 65,
66, 65, 79 steps for jobs 1 to 8. BFS gives the same length on all eight;
Greedy is longer on five of them.

## 5. Tests

`python -m unittest discover -s tests` runs 546 tests: the 439 that existed and
107 new ones in `tests/test_the_campaign.py` (levels pass the project's validator,
generated vaults are unchanged, lives and checkpoints, each gadget, traits,
keypad, lock puzzles, lockdown timing, power cuts, save file, ratings, the coach on every job with every
thief, and the screens headless). A random-input run over every campaign
screen (28,000 frames) raised no error.

The campaign tests are named so that they run after `tests/test_ml.py`. That
test starts worker processes with `multiprocessing`, and twice a full run
stalled there while the campaign tests ran just before it. With the new order
three full runs in a row finished normally. If a run ever hangs at that
point, stop it and run it again.

## 6. Known limitations

* Balance was tuned by rule and by the AI's runs, not by a human play-test
  group. Stun lengths and cooldowns are in `heist/crew.py`.
* The picture is top-down with raised blocks and depth-sorted actors. It is
  not isometric.
* The comic pages are pictures; their text cannot be edited in code. (The
  caption on page 4 was repainted in the picture: "Doston, supply aa gayi.")
* In the game the shortest-route number is called "shortest route"; in this
  document and in the code it is "par".
* Frame rate, sound and mouse feel were checked headless (screenshots and
  tests), not on a physical display.
* Job 8 used to run a second, AI-controlled thief on its own copy of the job
  and draw it as a blue ghost. On the board it looked like a fault (a thief
  moving by itself beside the player, or beside the AI walkthrough), so it was
  removed. The trophy "Human in the Loop" is now for finishing job 8 by hand.
* The Daily Heist gives no stars and no unlocks.
* The older Lab screens keep their dark "Midnight Heist" look.

## 7. Next-generation polish (branch `feature/next-generation-game-polish`)

**References studied.** The second ZIP is a complete alternative build of this
game (the "Chit Heist edition": `campaign/world.py`, `campaign/ui.py`, ten
jobs). Its `environment/`, `algorithms/`, `ai/` and `ml/` folders are
byte-for-byte the same as ours, and its art is the pack already in use. The
video is the same recording that was studied before. Ideas taken from it:
the Search Comparison of all four searches, the key-plus-code lock, the kit
screen, and keeping the Lab one click from the home screen.

**One look for the whole game.**

* `gui/theme.py` holds one palette (plum, cream, yellow, mint, peach floor,
  teal and pink walls). The Lab screens and the campaign both draw with it.
* The Lab's buttons, panels and backdrop (`gui/widgets.py`) are the comic
  ones: paper buttons with an ink outline, plum panels, the sunburst.
  Headings use Bangers everywhere.
* The Lab's vault views (Human vs AI, AI vs AI, the four race panels, the
  setup preview) are drawn by the campaign board through
  `gui/product/labview.py`. `ComicRenderer` subclasses the original
  `Renderer` and replaces one method, `draw_view`; controls, GlassBrain, the
  risk map and the race logic are inherited unchanged.
* The old main menu is replaced, inside the game, by the **AI & DSA Lab** hub
  (`gui/product/lab.py`), and the old settings screen by a new one.
* Still in the older layout, recoloured: the Lab's side panels (Sentinel,
  GlassBrain, Trap Detector text panels) and its key-help screen.

**Reset Progress** (Settings). A dialog says what is erased and what is kept;
the RESET button stays locked until the word RESET is typed, and Cancel is
the default. It calls `Progress.reset()`, which rewrites `save_game.json` at
once, and sets the intro to play again. Volumes and the other settings are in
a different file and are not touched. Restarting one job is a different
button, in the pause menu.

**Career board.** Jobs cleared, stars, medals, trophies, heists attempted,
escapes, lives lost, jobs lost, loot carried out and its value, gadgets and
signature moves used, times spotted, wrong codes, average job time, favourite
thief, a row per job (stars, best steps against the shortest route, medals)
and a card per thief. Every number is counted by `Progress.record_run` when a
job ends; nothing is estimated. Runs before this version are not included.

**Challenges.** Three per job (24 medals): no lives lost, never spotted, all
loot, no gadgets, at most 1.3 times the shortest route, no wrong code. Shown
on the briefing, the debrief, the job cards and the career board. A coached
run earns none. A thirteenth trophy rewards all 24.

**Search Comparison** (Lab). BFS, DFS, Greedy and A* search the same campaign
job from the start to the key through GlassBrain, in step, with their real
expansion counts and paths. A test compares each panel with the search run
directly.

**Settings.** Master, music and effects volume, mute, screen shake,
fullscreen, and reduced effects (no flashes, no pre-cut flicker, no pulsing
beams). All are saved at once and applied at start-up.

**Vents** (jobs 2 to 8). Two grates in each vault are joined under the floor.
Stand on one and press `V` to come out of the other. It costs 2 energy and the
vent then rests for 5 seconds. Both ends are always on the thief's side of the
red lock (a test walks every job to check), so a vent can shorten a walk or
shake off a chase but never skips the key. Guards cannot use them. The AI
coach does not use them either: the agent was trained without vents.

**Six kinds of guard** (Home > The Guards). Each has his own uniform colour
(the drawing's uniform is dyed in code, `dye_uniform` in `gui/product/board.py`),
his own physique and a letter above his head; the nervous one sweats. The
physique is not an even stretch: `reshape` in the same file widens or narrows
the drawing row by row from a profile kept with each kind in `heist/crew.py`,
so the heavy guard gets a real belly, the slim one thin legs on a taller body,
the veteran broad shoulders, the nervous one is small. It is a look only; the
rules in the table below are what change the game.

**How guards are drawn moving.** The original rules move a guard one whole tile
and then leave him standing: a step every 3 ticks on patrol, every 2 in a chase.
Drawn straight from that, every guard jumped a tile and stood still for 56 to
79 percent of the pictures, which looked like the game lagging (worst for the
heavy guard, who also sits out one tick in three). `Walker` in
`gui/product/board.py` is given the tiles as the guard steps on them and walks
them at one even pace, worked out from the same intervals the rules use and
the guard's kind. Measured over 170 ticks of patrol on every job
(8 pictures a tick): the drawing now never stands still while the guard is on
his rounds, and is never drawn more than 1.3 tiles from his real tile (1.5 for
the sleepy guard in the moment he gets up). The
guards in the AI & DSA Lab go through the same code. It
is drawing only: beams, catches and locks still use the real tile, and when
the game stops (pause, capture) every guard is drawn on his real tile.

**What guards are seen doing** (`draw_guard`, used by the board and by the
Guards screen, so the card shows what the game shows):

| Guard | What you see |
|---|---|
| Neend Nawab (sleepy) | nods on his feet for two seconds, then lies down on his back and sleeps with Z's rising; gets up when the nap ends |
| Ghabra Gaya (nervous) | a small tremble that comes and goes (about one pixel), a shake mark each side and a bead of sweat; a little more in a chase |
| Bhari Bhai (heavy) | waddles from foot to foot with slow steps; puffs and sweats in a chase |
| Tez Raftaar (slim) | leans into the run and kicks up dust; speed lines in a chase |
| Ustad Jee (veteran) | walks level, no bounce; his badge glints |

The walk drawing is picked from the distance walked, so feet keep time with
the floor and a slower guard takes slower steps. "Reduced effects" stops the
tremble and drops the glint and the speed lines.

**Guards that found nobody go back to their rounds.** Two things made a guard
look as if he never stopped searching. Both are fixed in `HeistSecurity`
(`heist/game.py`); the original `Guard` and `SecuritySystem` are unchanged.

1. *The same empty spot was checked again and again.* While the alarm is on,
   the original rules send a patrolling guard to the last sighting whenever
   nobody is on the way. On jobs 6 and 8 the learning Security AI raises the
   alarm again each time it dies down, so the sighting never expired: with the
   thief hidden and never seen, guards were still walking to the same spot
   after 800 ticks (one guard made 67 trips). Now, when a guard has walked to
   a sighting, looked and given up, that sighting is used up
   (`last_known_pos` is cleared) and nobody is sent there again until the
   thief is really seen. Same test after the change: one trip each, everybody
   back on patrol within 211 ticks on every job.
2. *The walk home retraced the whole chase.* The original guard returns along
   every tile he stepped on while chasing. After a long chase that was up to
   96 tiles of loops, walked backwards for up to 288 ticks (36 seconds) with a
   "?" over his head. A guard who gives up now takes the shortest way back to
   the tile where he left his route, found with the project's A*
   (`_straight_home`); the original guard then walks it as before. In long
   random plays of every job the longest a guard stayed off patrol with the
   thief unseen fell from 288 ticks to 141, and that case is one walk there
   and one walk back by the heavy guard.

The trained thief still finishes all 24 job and thief combinations, losing the
same 21 lives in total as before. The alarm banner on jobs 6 and 8 can still
come back on by itself: that is the Security AI's own RAISE ALERT action and
is left as it is; the guards no longer act on it without a sighting.

| Guard | What is different |
|---|---|
| Guard Sahib | the original guard |
| Bhari Bhai (heavy) | a third slower: he stands still on every third tick |
| Tez Raftaar (slim) | a third faster: a second turn on every third tick; sees 4 tiles |
| Neend Nawab (sleepy) | naps 4 seconds in every 15 on patrol; asleep he sees and catches nobody; an alarm keeps him awake |
| Ghabra Gaya (nervous) | when he sees the thief he sends every other guard there |
| Ustad Jee (veteran) | sees 7 tiles instead of 5 |

The original `Guard` class is not edited. `HeistSecurity` calls its `update`
more or less often, recomputes the beam at the guard's real range with the
original `compute_visible_tiles`, and uses the original `send_to` for backup.
The beam drawn on the floor is always the range that counts. With these
guards in place the AI coach still clears all eight jobs with all three
thieves.

**A sharp picture** (`gui/hires.py`, `gui/window.py`, `assets/art/`). Every
position in the game is written for a 1280 x 720 picture. On a 1920 x 1080
laptop that picture has to be enlarged about one and a half times, and an
enlarged picture is soft: text and button edges most of all. Four things
were done.

| Cause | What was done |
|---|---|
| A 1280 x 720 picture enlarged to the screen | The game is drawn on a 1920 x 1080 picture instead (below). The graphics card fits that picture to the window; in fullscreen on a 1920 x 1080 screen it is shown pixel for pixel |
| The character pictures were stored 150 pixels high and drawn up to 330 high | Rebuilt from the full-size drawings: walk frames 356 to 474 pixels high, poses about 460, the padlock 178 (it was 22). A test checks the largest use of each |
| Windows stretches a program that does not declare itself DPI-aware (125 % and 150 % display scaling) | `stay_sharp_on_windows()` declares it before the window opens |
| Rounded corners and text outlines made of whole-pixel steps | See "Smooth edges" below |

*Drawing 1.5 times larger without rewriting the screens* (`gui/hires.py`).
A `Layer` is a surface that is measured in game pixels while its real
picture is 1.5 times larger: `blit`, `fill` and the `pygame.draw` functions
are given game pixels and paint at the real size. The window, the board's
floor, its wall pieces and its other layers are Layers. A `Picture` is an
ordinary game-size surface that also carries a full-size version of itself;
text (`kit.text`, `theme.render_text`), sprites (`kit.picture`) and rounded
boxes (`fx.smooth_box`) are Pictures, each built by a small function that can
draw itself at any size. Painted on a Layer the full-size version is used.
Anything else, a plain surface from code that knows nothing of this, is
enlarged on the spot: as soft as before, but in the right place, so no screen
had to be rewritten and none can break by being forgotten. While the scale is
not 1, `pygame.draw` and five `pygame.transform` functions are wrapped so
that they understand Layers and Pictures; at scale 1 (the tests, small
screens, "Sharp picture" off in Settings) nothing is wrapped and the game is
ordinary Pygame. The mouse arrives in picture pixels and `App.handle_event`
turns it into game pixels, so no screen notices.

*The window* (`SharpWindow` in `gui/window.py`) hands the finished picture to
the graphics card as a texture through `pygame._sdl2`, with vsync, and the
card fits it to whatever size the window has. It is used on screens 900
pixels high or more. On smaller screens, with "Sharp picture" switched off,
or if that window cannot be opened, the game opens the plain 1280 x 720
window as before (whole-number enlargement only, so never smeared).

*What was checked, and what was not.* Every screen test was also run on the
large picture (all pass apart from two that click in game pixels), a test
walks every screen, four jobs, the keypad and the Lab on it, and the game was
started on virtual 1920 x 1080 and 1366 x 768 screens and photographed in
both modes. Not tried: a real Windows laptop, its display scaling, a real
graphics card. Frame times without a graphics card, on two slow cores, for
drawing alone: menus 5 to 12 ms, a job 4 to 11 ms, the dark job 14 ms, and a
job with GlassBrain, the risk map and the tech notes all on 6 to 25 ms (60
pictures a second need 16.7 ms; at 1280 x 720 the same scenes take 3 to 11 ms). Three
things keep that down: only the lit tiles of the beam layer and only the runs
of wall blocks are copied to the screen, wall pieces are key-coloured so they
copy fast, and a large card is painted as two curved bands and a flat middle.
If a laptop cannot keep up, "Sharp picture" in Settings switches it off.

The running shoe that was cut off flat at the edge of Faiq's and Sarah's third
walk picture is whole again (the full running drawing is used for that frame),
and the three walk pictures of a figure now share one height, so a figure does
not change size from one step to the next.

**Vault tiles** (`Board._draw_floor_tile`, `_draw_block` in
`gui/product/board.py`). The floor, the walls and the outer frame are drawn
the way the team's reference build draws them: peach tiles with a thin seam,
a few worn tiles, a dashed warning tape around restricted rooms, a soft shadow
under and beside every wall, teal and pink slabs with a lit top, a darker
front and a line of shine, and a navy frame with two rivets on every block and
a brass plate on every fourth. The blocks keep their extra height, so figures
are still hidden behind them and overlap them in front. The hand-built maps
already matched the reference vaults wall for wall and paint for paint (a test
compares them with the reference rule); generated vaults in the Lab and the
Daily Heist now use that rule too (`generated_paint` in `heist/levels.py`).
The small maps on Pick a Job and in the Search Comparison are the board's own
picture made smaller, so they show the same tiles.

**Credits.** One centred column that rolls between two lines and fades at
both; long lines wrap. The crew and the guard run below the text, never
through it. Two things used to look like a box drawn round the text. The
headings had an ink outline, and in the narrow heading font an outline closes
the gaps between the letters, so every heading sat on a dark bar; they have a
drop shadow now and no outline. And four ray edges of the striped backdrop lay
exactly level and upright through the middle of the screen; the rays are
turned by half a ray (`kit.sunburst`), on every screen.

**Smooth edges** (`fx.smooth_box`, `kit.text`). Rounded corners drawn by
`pygame.draw.rect` are a staircase of whole pixels. Buttons, cards, the
settings switches and the Lab's buttons are now pictures drawn four times
larger and reduced, built once for each size and colour. A text outline is
stamped round a circle (sixteen places, not eight on a square), and a title's
shadow is one solid block instead of a second copy with notches.

**Words stay in their place** (`kit.fitted`, `kit.fit_picture`,
`PlayScreen._draw_debrief`). On the card at the end of a job the "UNLOCKED"
line ran past the card's edge and the thief's hand covered a medal's name.
The card now has two parts that never meet: figures on the left
(`RESULT_STAGE`), words on the right (`RESULT_WORDS`). Every line there is
drawn with `kit.fitted`, which makes the type a little smaller when the words
are wider than their room, and each prize (a new gadget, a trophy) has a row
of its own: picture, heading, one line under it. The same was done wherever
the words change and the room does not: the timers on top of the vault are
laid out by their real width and move down a row while the "AI is playing"
banner is shown, the tech notes box grows with its longest line, the speech
bubble stops before the hints beside it, shouted words stay on the board and
take a line each when two appear at once, the side labels are fitted to
their strip, the keycard is fitted to its slot, and the medals count on a job
card sits inside its frame. A script (not in the repository) drew every
screen in every state it could reach and listed words outside their card,
off the window, or on a picture; the result cards and menus come out clean.
What it still lists is by design: words that float over the vault (a
guard's letter, a shout) can pass over a timer or a figure for a moment.

**A 1 that is not a 7** (`assets/fonts/Bangers-ClearDigits.ttf`). In Bangers
the two digits are the same slanted stroke, which is no good for a door
code. The heading font is now a copy of Bangers with two glyphs redrawn: the
1 stands on a foot and the 7 has a bar through it. It is one font file, so
the change shows everywhere a heading has a number (keypad, key tag, UV
answer, step counts, job numbers). The untouched font is kept beside it;
the licence (SIL OFL) allows modified copies.

**Considered and deferred.**

| Idea | Why not now |
|---|---|
| Jobs 9 and 10 (the two unused layouts) | Each needs placing, balancing and a coach check; better done with human play-testing |
| Different main objectives (data theft, rescue, no-alarm jobs) | The coach follows the original win rule; a new rule needs changes it understands |
| Guards talking to each other, adaptive patrols | Would change `environment/security.py`, which is kept untouched |
| Random guard routes on replay | Breaks the fixed, tested solvability of the hand-built jobs |
| Outfits and cosmetic unlocks | Needs new art |
| Key remapping, resolution list | The window already scales; remapping touches every screen's input code |
| Drawing at resolutions above 1920 x 1080 | Four times the pixels of 1280 x 720 is too slow without a graphics card doing the drawing; the 1920 x 1080 picture is enlarged by the card on larger screens |
| Player route against the AI route on one map | Needs a recorded-route format; the debrief already compares steps with A*, BFS and Greedy |
| Rebuilding the Lab's side panels in the comic layout | They are recoloured and readable; a rebuild risks the demonstrations for little gain |
| Retraining either agent | Not needed: the coach clears all eight jobs with the saved Q-table |
