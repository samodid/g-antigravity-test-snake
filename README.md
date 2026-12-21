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
`--points-per-food`, `--length-bonus`, `--streak-bonus`, `--streak-window`,
`--seed`, `--ascii-preview`. By default, 10 food points (`*`) are kept on the
map simultaneously. The snake is immortal: it automatically turns to a safe
direction when blocked, and swaps its head and tail to continue if trapped with
no way to turn.

### Score Calculation

Each snake's score is tracked independently using `scoring.ScoreConfig`:

- **Food points**: `points_per_food` (default `10`) per food eaten.
- **Length bonus**: `length_bonus_per_segment` (default `2`) per segment grown
  beyond `initial_length`.
- **Streak bonus**: `streak_bonus * (streak - 1)` (default `5` per step) for
  eating food again within `streak_window_ticks` (default `10`) ticks.

### Controls

- **Arrows / WASD**: Steer the snake
- **P**: Pause / resume
- **R**: Restart
- **Q / Esc**: Quit

### ASCII Legend

- `^`, `v`, `<`, `>`: Your snake head facing direction
- `o`: Your snake body segment
- `X`: Computer snake head (hunts food automatically)
- `x`: Computer snake body segment
- `*`: Food
- `+`, `-`, `|`: Board border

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
