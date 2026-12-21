# Snake Game

A minimal Python 3 Snake game project skeleton structured according to the
[Google Python Style Guide](https://google.github.io/styleguide/pyguide.html)
and modern `src`-layout packaging practices.

## Project Structure

```text
.
├── .editorconfig
├── .gitignore
├── README.md
├── pyproject.toml
├── src/
│   └── snake_game/
│       ├── __init__.py      # Public package exports
│       ├── __main__.py      # Support for `python3 -m snake_game`
│       ├── config.py        # Immutable configuration & defaults
│       ├── game.py          # Core game logic and state transitions
│       ├── main.py          # CLI entry point
│       ├── models.py        # Domain data structures (Direction, Position, Snake)
│       ├── renderer.py      # Renderer protocol and terminal stub
│       └── scoring.py       # Configurable per-snake score calculation
└── tests/
    ├── __init__.py
    ├── game_test.py         # Unit tests for game orchestration
    ├── models_test.py       # Unit tests for domain models
    ├── renderer_test.py     # Unit tests for ASCII rendering
    └── scoring_test.py      # Unit tests for score calculation
```

## Conventions Applied

- **`src/` layout** to prevent accidental imports from the repository root.
- **Google Python Style Guide**: 4-space indentation, 80-character line limit,
  module-level imports, Google-style docstrings, and `*_test.py` test modules.
- **Separation of concerns**: pure game state/logic in `models.py` and `game.py`,
  decoupled from rendering/input via a `Renderer` protocol in `renderer.py`.
- **Zero runtime dependencies**: uses only the Python standard library.

## Quick Start

Play the ASCII Snake game in an interactive terminal:

```bash
PYTHONPATH=src python3 -m snake_game
```

Preview the ASCII board without entering interactive mode:

```bash
PYTHONPATH=src python3 -m snake_game --ascii-preview
```

Optional CLI flags: `--width`, `--height`, `--tick-rate`, `--food-count`,
`--food-evolve-seconds`, `--max-running-food`,
`--running-food-kamikaze-seconds`, `--kamikaze-lifetime-seconds`,
`--kamikaze-freeze-seconds`, `--win-score`, `--points-per-food`,
`--running-food-multiplier`, `--length-bonus`, `--streak-bonus`,
`--streak-window`, `--poison-penalty`, `--poison-slow-seconds`,
`--ai-mistake-rate`, `--seed`, `--ascii-preview`.
The game ends as soon as either snake reaches `win_score` (default `1000`
points) or the snakes fill the board. The board starts with static food split
evenly between you (`*`) and the AI (`$`), with no running food. Any static
food left uneaten for 15 seconds evolves into a shared running food (`@`)
worth 10x base points that flees from both snakes at half speed and can be
safely eaten by either snake (capped at `max_running_food`, default `5`; any
excess evolving food is removed from the map). If a running food (`@`) is not
eaten for 30 seconds, it mutates into an attacking kamikaze (`!`) that chases
snake heads: hitting a snake's head halves its score and freezes it for 3
seconds, and any kamikaze that fails to hit before its lifetime ends (default
15 seconds) disappears from the map. Eating an opponent's static food
is poisonous: it shrinks the snake by 1 segment (minimum 1), deducts score,
breaks streaks, and slows that snake 2x for 5 seconds (eating its own food
clears the slowdown immediately). The AI snake intentionally makes occasional
mistakes (`ai_mistake_rate`, default `0.3`), taking wrong turns or wandering
onto poisoned food. The snakes are immortal: they automatically turn to a safe
direction when blocked, and swap head and tail to continue if trapped with no
way to turn.

### Score Calculation

Each snake's score is tracked independently using `scoring.ScoreConfig`:

- **Food points**: `points_per_food` (default `10`) per static food eaten;
  shared running food (`@`) is worth `running_food_multiplier` times as much
  (default `10x` = `100` points).
- **Length bonus**: `length_bonus_per_segment` (default `2`) per segment grown
  beyond `initial_length`.
- **Streak bonus**: `streak_bonus * (streak - 1)` (default `5` per step) for
  eating own food again within `streak_window_ticks` (default `10`) ticks.
- **Poison penalty**: `-poison_penalty` (default `10`) per opponent food eaten,
  total clamped at `0`.

### Controls

- **Arrows / WASD**: Steer the snake (pressing the opposite direction swaps
  head and tail to reverse movement)
- **P**: Pause / resume
- **R**: Restart
- **Q / Esc**: Quit

### ASCII Legend

- `^`, `v`, `<`, `>` / `o` (**Blue**): Your snake head and body
- `X` / `x` (**Purple**): Computer snake head and body (hunts `$` and `@`,
  avoids `*` and `!`)
- `*` (**Green**): Your static food (poison for AI)
- `$` (**Yellow**): Computer static food (poison for you)
- `@` (**Bright Cyan**): Shared running food (edible by both snakes, flees
  both, 10x points)
- `!` (**Bright Red**): Kamikaze food (mutated `@` after 30s; attacks heads,
  halves score, freezes 3s)
- `+`, `-`, `|`: Board border (use `--no-color` to disable terminal colors)

Run the unit tests (stdlib `unittest`):

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -p '*_test.py' -v
```

### Optional Development Setup

Create a virtual environment and install in editable mode with dev tools:

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -e ".[dev]"
```

Then you can run:

```bash
snake-game
pytest
ruff check .
mypy src tests
```
