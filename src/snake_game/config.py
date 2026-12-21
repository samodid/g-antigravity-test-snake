"""Configuration defaults and validation for the Snake game."""

import dataclasses

from snake_game import scoring

DEFAULT_BOARD_WIDTH = 40
DEFAULT_BOARD_HEIGHT = 30
DEFAULT_INITIAL_LENGTH = 3
DEFAULT_TICK_RATE_HZ = 8.0
DEFAULT_FOOD_COUNT = 20
DEFAULT_FOOD_EVOLVE_SECONDS = 15.0
DEFAULT_MAX_RUNNING_FOOD = 5
DEFAULT_RUNNING_FOOD_KAMIKAZE_SECONDS = 30.0
DEFAULT_KAMIKAZE_LIFETIME_SECONDS = 15.0
DEFAULT_KAMIKAZE_FREEZE_SECONDS = 3.0
DEFAULT_WIN_SCORE = 1000
DEFAULT_POISON_SLOW_SECONDS = 5.0
DEFAULT_AI_MISTAKE_RATE = 0.4


@dataclasses.dataclass(frozen=True)
class GameConfig:
    """Immutable configuration for a Snake game session.

    Attributes:
        board_width: Number of playable columns on the board.
        board_height: Number of playable rows on the board.
        initial_length: Starting number of segments in the snake body.
        tick_rate_hz: Simulation updates per second.
        food_count: Target total number of food points on the board (starts as
            static food split between player and AI snakes).
        food_evolve_seconds: Seconds a static food point can remain uneaten
            before evolving into shared running food (`@`).
        max_running_food: Maximum number of running food points (`@`) allowed
            on the map at once; any additional evolving food is removed.
        running_food_kamikaze_seconds: Seconds a running food (`@`) survives
            uneaten before turning into an attacking kamikaze (`!`).
        kamikaze_lifetime_seconds: Seconds a kamikaze (`!`) hunts snake heads
            before expiring and being removed from the map.
        kamikaze_freeze_seconds: Duration a snake is frozen when hit in the
            head by a kamikaze (`!`).
        win_score: Score threshold at which the game ends in a win.
        poison_slow_seconds: Duration a snake moves at half speed after eating
            an opponent's food point.
        ai_mistake_rate: Probability (0.0 to 1.0) that the AI picks a
            suboptimal safe move instead of the best path to its food.
        scoring: Score calculation rules applied independently to each snake.
    """

    board_width: int = DEFAULT_BOARD_WIDTH
    board_height: int = DEFAULT_BOARD_HEIGHT
    initial_length: int = DEFAULT_INITIAL_LENGTH
    tick_rate_hz: float = DEFAULT_TICK_RATE_HZ
    food_count: int = DEFAULT_FOOD_COUNT
    food_evolve_seconds: float = DEFAULT_FOOD_EVOLVE_SECONDS
    max_running_food: int = DEFAULT_MAX_RUNNING_FOOD
    running_food_kamikaze_seconds: float = (
        DEFAULT_RUNNING_FOOD_KAMIKAZE_SECONDS
    )
    kamikaze_lifetime_seconds: float = DEFAULT_KAMIKAZE_LIFETIME_SECONDS
    kamikaze_freeze_seconds: float = DEFAULT_KAMIKAZE_FREEZE_SECONDS
    win_score: int = DEFAULT_WIN_SCORE
    poison_slow_seconds: float = DEFAULT_POISON_SLOW_SECONDS
    ai_mistake_rate: float = DEFAULT_AI_MISTAKE_RATE
    scoring: scoring.ScoreConfig = dataclasses.field(
        default_factory=scoring.ScoreConfig
    )

    def __post_init__(self) -> None:
        """Validate configuration invariants.

        Raises:
            ValueError: If any dimension, length, rate, count, duration, or
                probability is invalid.
        """
        if self.board_width < 4 or self.board_height < 4:
            raise ValueError("Board dimensions must be at least 4x4.")
        if self.initial_length < 1 or self.initial_length >= self.board_width:
            raise ValueError(
                "initial_length must be >= 1 and smaller than board_width."
            )
        if self.tick_rate_hz <= 0:
            raise ValueError("tick_rate_hz must be positive.")
        if self.food_count < 1:
            raise ValueError("food_count must be at least 1.")
        if self.food_evolve_seconds <= 0:
            raise ValueError("food_evolve_seconds must be positive.")
        if self.max_running_food < 0:
            raise ValueError("max_running_food cannot be negative.")
        if self.running_food_kamikaze_seconds <= 0:
            raise ValueError(
                "running_food_kamikaze_seconds must be positive."
            )
        if self.kamikaze_lifetime_seconds <= 0:
            raise ValueError("kamikaze_lifetime_seconds must be positive.")
        if self.kamikaze_freeze_seconds < 0:
            raise ValueError("kamikaze_freeze_seconds cannot be negative.")
        if self.win_score < 1:
            raise ValueError("win_score must be at least 1.")
        if self.poison_slow_seconds < 0:
            raise ValueError("poison_slow_seconds cannot be negative.")
        if not 0.0 <= self.ai_mistake_rate <= 1.0:
            raise ValueError("ai_mistake_rate must be between 0.0 and 1.0.")
