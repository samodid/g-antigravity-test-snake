"""Domain models for the Snake game."""

import dataclasses
import enum

from snake_game import scoring


class Direction(enum.Enum):
    """Cardinal movement directions on the game grid."""

    UP = (0, -1)
    DOWN = (0, 1)
    LEFT = (-1, 0)
    RIGHT = (1, 0)

    @property
    def delta(self) -> tuple[int, int]:
        """Return the (dx, dy) grid offset for this direction."""
        return self.value

    def is_opposite(self, other: "Direction") -> bool:
        """Return whether another direction is directly opposite to this one.

        Args:
            other: Direction to compare against.

        Returns:
            True if moving in `other` reverses this direction.
        """
        dx, dy = self.value
        odx, ody = other.value
        return dx == -odx and dy == -ody


@dataclasses.dataclass(frozen=True)
class Position:
    """An immutable grid coordinate.

    Attributes:
        x: Zero-based column index.
        y: Zero-based row index.
    """

    x: int
    y: int

    def moved(self, direction: Direction) -> "Position":
        """Return a new position shifted by one step in `direction`.

        Args:
            direction: Cardinal direction to move.

        Returns:
            The adjacent grid position.
        """
        dx, dy = direction.delta
        return Position(x=self.x + dx, y=self.y + dy)


@dataclasses.dataclass(frozen=True)
class Snake:
    """Represents the snake body and heading.

    Attributes:
        body: Ordered segment positions with the head at index 0.
        direction: Current movement direction.
    """

    body: tuple[Position, ...]
    direction: Direction

    @property
    def head(self) -> Position:
        """Return the position of the snake's head."""
        return self.body[0]


class GameStatus(enum.Enum):
    """Lifecycle states for a game session."""

    READY = "ready"
    RUNNING = "running"
    PAUSED = "paused"
    GAME_OVER = "game_over"
    WON = "won"


@dataclasses.dataclass(frozen=True)
class GameState:
    """Complete snapshot of a game tick.

    Attributes:
        board_width: Number of columns on the board.
        board_height: Number of rows on the board.
        snake: Current player snake state.
        foods: Active static food positions belonging to the player snake.
        score: Current player total score.
        status: Lifecycle status of the game.
        ai_snake: Optional computer-controlled snake state.
        ai_score: Current computer snake total score.
        player_score: Detailed score breakdown for the player snake.
        ai_score_details: Detailed score breakdown for the computer snake.
        ai_foods: Active static food positions belonging to the computer snake.
        alive_foods: Shared running food positions evolved from uneaten food.
        kamikaze_foods: Attacking kamikaze positions evolved from `@`.
        food_ages: Elapsed seconds each static food has remained uneaten.
        alive_food_ages: Elapsed seconds each `@` has remained uneaten.
        kamikaze_ages: Elapsed seconds each `!` has hunted snake heads.
        food_move_tick: Alternates each tick so alive food moves at half speed.
        player_slow_remaining: Remaining poison slowdown seconds for player.
        ai_slow_remaining: Remaining poison slowdown seconds for computer.
        player_skip_next_tick: Whether player skips the next move while slowed.
        ai_skip_next_tick: Whether computer skips the next move while slowed.
        player_freeze_remaining: Remaining kamikaze freeze seconds for player.
        ai_freeze_remaining: Remaining kamikaze freeze seconds for computer.
    """

    board_width: int
    board_height: int
    snake: Snake
    foods: frozenset[Position] = dataclasses.field(default_factory=frozenset)
    score: int = 0
    status: GameStatus = GameStatus.READY
    ai_snake: Snake | None = None
    ai_score: int = 0
    player_score: scoring.SnakeScore = dataclasses.field(
        default_factory=scoring.SnakeScore
    )
    ai_score_details: scoring.SnakeScore = dataclasses.field(
        default_factory=scoring.SnakeScore
    )
    ai_foods: frozenset[Position] = dataclasses.field(default_factory=frozenset)
    alive_foods: frozenset[Position] = dataclasses.field(
        default_factory=frozenset
    )
    kamikaze_foods: frozenset[Position] = dataclasses.field(
        default_factory=frozenset
    )
    food_ages: tuple[tuple[Position, float], ...] = ()
    alive_food_ages: tuple[tuple[Position, float], ...] = ()
    kamikaze_ages: tuple[tuple[Position, float], ...] = ()
    food_move_tick: bool = False
    player_slow_remaining: float = 0.0
    ai_slow_remaining: float = 0.0
    player_skip_next_tick: bool = False
    ai_skip_next_tick: bool = False
    player_freeze_remaining: float = 0.0
    ai_freeze_remaining: float = 0.0


@dataclasses.dataclass(frozen=True)
class InputEvent:
    """Aggregated player inputs polled for a single tick.

    Attributes:
        direction: Latest requested movement direction, if any.
        quit_requested: True if the player asked to quit.
        restart_requested: True if the player asked to restart.
        pause_toggled: True if the player asked to toggle pause.
        directions: Ordered sequence of all direction keys pressed this poll.
    """

    direction: Direction | None = None
    quit_requested: bool = False
    restart_requested: bool = False
    pause_toggled: bool = False
    directions: tuple[Direction, ...] = ()
