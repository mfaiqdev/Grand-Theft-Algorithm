# GRAND THEFT ALGORITHM: Cache Me If You Can!

A 2D top-down heist game built with Python and Pygame. It is the **starter
foundation** for our Semester 3 *Data Structures & Algorithms* + *Artificial
Intelligence* project.

A thief breaks into a secured facility, steals the loot and escapes, while
guards and cameras try to stop them.

## What works today

| Part | State |
|---|---|
| Game rules, demo vault, human play | Working |
| Seeded procedural vault generator with validation | Working |
| BFS, DFS, Greedy, A* | Working |
| Guards chase with A* | Working |
| Screens for all three modes | Complete layout and navigation |
| Learned tile-risk model | Trained, evaluated, saved; not yet used by the planners |
| Q-learning table, thief agent, training loop | Working code; not yet connected to the screens |
| AI thief on screen, Security AI, Trap Detector | Not built: shown as "Awaiting AI Integration" |

## Quick start (Windows)

You need **Python 3.10 or newer** (https://www.python.org/downloads/).
Tick "Add Python to PATH" during installation.

Open PowerShell or Command Prompt in the project folder (the one containing
`main.py`) and run:

```powershell
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

Next time, only these two lines are needed:

```powershell
venv\Scripts\activate
python main.py
```

(macOS / Linux: use `python3 -m venv venv`, `source venv/bin/activate`, then
the same `pip` and `python` commands.)

### Run the tests

```powershell
python -m unittest discover -s tests -v
```

The tests need no window and no graphics.

---

## Screens and navigation

```
Main menu
 ├─ Human vs AI ───┐
 ├─ AI vs AI ──────┼─> Mission setup (demo / seed / random, security) ─> Mode screen
 ├─ Algorithm Race ┘
 ├─ How to Play
 └─ Quit
```

Every mode screen has **Pause, Restart, Setup, Main Menu**; the pause menu also
opens How to Play.

* **Human vs AI**: you play, a mission-end pop-up appears, *Continue to AI Turn*
  rebuilds the same vault, then *View Comparison* shows both results. With no AI
  connected, the AI column stays empty.
* **AI vs AI**: the vault, episode panel and one panel for each learning agent.
  *Run Episode* switches on when a thief controller is connected.
* **Algorithm Race**: four independent games (BFS, A*, Greedy, Learning Thief).
  *Preview Routes* runs the real searches from the start to the first objective
  and shows their paths and numbers. It ignores guards and moves nobody.
  *Start Race* switches on when a controller is connected.

| Key | Action |
|---|---|
| `W A S D` or arrow keys | Move the thief (Human vs AI) |
| `Space` | Stand still |
| `P` or `Esc` | Pause / resume |
| `R` | Restart |
| `G` | GlassBrain on / off: watch A* plan to the current objective |
| `F1` | Show the exact detection tiles |
| `F11` | Fullscreen |

**Rules:** find the key, open a locked door, take at least one piece of loot and
reach the exit. Being seen raises the alert (`CALM`, `SUSPICIOUS`, `ALARM`). A
guard on or next to your tile catches you. Moving costs energy, more while
carrying loot.

## Vaults and seeds

```python
from environment.vault import Vault
from environment.vault_generator import generate_vault
from environment.game import Game

Vault()                    # the fixed demo vault
Vault(seed=101)            # generated; seed 101 is always the same vault
vault = generate_vault()   # random; vault.seed lets you build it again

game = Game(seed=101)
game.reset()               # same vault again
game.reset(seed=202)       # switch vault
```

In the game, type a number on the setup screen to play that seed.

How the generator works (`environment/vault_generator.py`): rooms along a
corridor that runs left-right or top-bottom, random room sizes, doors, shelves,
one locked vault room, start / exit / key rooms, items, cameras and guard loops.
`environment/vault_validator.py` rejects bad layouts. Its main check is a
Breadth-First Search over *position + key + opened doors + loot*, so locked
doors are handled like in the game. After 200 rejected layouts a
`VaultGenerationError` is raised. Validation does **not** simulate guards.

**Splits for learning** (`environment/seeds.py`): `seed % 20` gives 0-13 train,
14-16 validation, 17-19 test.

```python
from environment.seeds import seeds_for_split
seeds_for_split("test", 20)       # 20 vaults to evaluate on
```

The same seed gives the same vault as long as the generator code is unchanged.
Changing the generator changes the vaults, so retrain afterwards.

## Training the Q-learning thief

```
python -m ai.train_thief                                   # demo vault
python -m ai.train_thief --seed 101 --episodes 500         # one vault
python -m ai.train_thief --split train --vaults 50         # many training vaults
python -m ai.train_thief --evaluate thief_q_table.pkl --split test --vaults 20 --episodes 100
```

A game is cut off after 5000 steps and counted as `timeout`. With the current
energy settings a thief runs out of energy before that, so such games end as
`out of energy`.

## Learned heuristic

```
python -m ml.generate_dataset
python -m ml.train_models
python -m ml.evaluate_models
```

```python
from ml.predictor import load_model
model = load_model()
risk = model.tile_risk(game, (5, 7))
extra = model.extra_cost(game, weight=10)     # for astar.find_path(extra_cost=extra)
```

Details: [docs/LEARNED_HEURISTIC.md](docs/LEARNED_HEURISTIC.md). Results:
[ml/reports/REPORT.md](ml/reports/REPORT.md).

## Connecting your AI

Edit `ai/controllers.py`. A controller is any object with
`choose_action(state) -> action`, optionally `describe() -> list of text lines`.
Return it from the matching `create_...` function and the screen starts using it.
In the Algorithm Race a controller may also offer a `stats` dictionary
(`states`, `path_length`, `path_cost`, `time_ms`, `path`, `status`).

Still to be built by us: the controllers, the Security AI (`Game.step()` only
accepts the thief's action today) and the Trap Detector.

## Project structure

```
main.py          opens the window and starts gui/app.py
environment/     game rules, vault, generator, validator, seeds, event log (no Pygame)
algorithms/      BFS, DFS, Greedy, A*, graph and data structures
ai/              Q-learning, thief agent, training, controller hooks
ml/              learned heuristic: data, models, reports
gui/             app.py, screens/, renderer, panels, widgets
tests/           unit tests (the GUI tests run without a window)
tools/           guard pathfinding demo
docs/            documentation
```

Design rule: `environment/`, `algorithms/`, `ai/` and `ml/` never import Pygame
or `gui/`.

### The environment interface

```python
from environment.game import Game, ACTION_UP

game = Game()
state = game.reset()
state, reward, done, info = game.step(ACTION_UP)
```

Actions: `0 WAIT, 1 UP, 2 DOWN, 3 LEFT, 4 RIGHT`. `info["events"]` lists what
happened.

## Known limitations

* The Q-learning thief's state key contains its x/y position and nothing about
  where the key or loot are, so it will not carry what it learns on one vault to
  another. The key needs relative features before training on many vaults.
* Guards now plan with A*, so they are harder to escape than before.
* Guards still decide *when* to chase with simple scripted rules.
* The advance of the game is real time (about 8 steps per second).
* There is no sound.
