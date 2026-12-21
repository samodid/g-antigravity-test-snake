"""Configurable per-snake score calculation helpers."""

import dataclasses

DEFAULT_POINTS_PER_FOOD = 10
DEFAULT_LENGTH_BONUS_PER_SEGMENT = 2
DEFAULT_STREAK_BONUS = 5
DEFAULT_STREAK_WINDOW_TICKS = 10


@dataclasses.dataclass(frozen=True)
class ScoreConfig:
    """Configuration controlling how snake scores are calculated.

    Attributes:
        points_per_food: Base points awarded for each food point eaten.
        length_bonus_per_segment: Bonus points per body segment beyond the
            snake's initial length.
        streak_bonus: Additional points per consecutive streak step when eating
            food within `streak_window_ticks` ticks of the previous food.
        streak_window_ticks: Maximum ticks between foods to keep a streak alive.
    """

    points_per_food: int = DEFAULT_POINTS_PER_FOOD
    length_bonus_per_segment: int = DEFAULT_LENGTH_BONUS_PER_SEGMENT
    streak_bonus: int = DEFAULT_STREAK_BONUS
    streak_window_ticks: int = DEFAULT_STREAK_WINDOW_TICKS

    def __post_init__(self) -> None:
        """Validate scoring parameters.

        Raises:
            ValueError: If any scoring parameter is out of range.
        """
        if self.points_per_food < 1:
            raise ValueError("points_per_food must be at least 1.")
        if self.length_bonus_per_segment < 0:
            raise ValueError("length_bonus_per_segment cannot be negative.")
        if self.streak_bonus < 0:
            raise ValueError("streak_bonus cannot be negative.")
        if self.streak_window_ticks < 1:
            raise ValueError("streak_window_ticks must be at least 1.")


@dataclasses.dataclass(frozen=True)
class SnakeScore:
    """Detailed score breakdown for a single snake.

    Attributes:
        food_eaten: Total number of food points eaten.
        streak: Active food-eating streak count.
        max_streak: Highest streak achieved in this session.
        ticks_since_food: Ticks elapsed since the last food point was eaten.
        food_points: Base points earned from food eaten.
        streak_points: Cumulative bonus points earned from streaks.
        length_bonus: Bonus points from growth beyond initial length.
        total: Total calculated score.
    """

    food_eaten: int = 0
    streak: int = 0
    max_streak: int = 0
    ticks_since_food: int = 0
    food_points: int = 0
    streak_points: int = 0
    length_bonus: int = 0
    total: int = 0


def _build_score(
    *,
    food_eaten: int,
    streak: int,
    max_streak: int,
    ticks_since_food: int,
    streak_points: int,
    snake_length: int,
    initial_length: int,
    score_config: ScoreConfig,
) -> SnakeScore:
    """Compute a complete SnakeScore snapshot from raw counters."""
    food_points = food_eaten * score_config.points_per_food
    extra_segments = max(0, snake_length - initial_length)
    length_bonus = extra_segments * score_config.length_bonus_per_segment
    total = food_points + streak_points + length_bonus
    return SnakeScore(
        food_eaten=food_eaten,
        streak=streak,
        max_streak=max_streak,
        ticks_since_food=ticks_since_food,
        food_points=food_points,
        streak_points=streak_points,
        length_bonus=length_bonus,
        total=total,
    )


def record_food_eaten(
    current: SnakeScore,
    *,
    snake_length: int,
    initial_length: int,
    score_config: ScoreConfig,
) -> SnakeScore:
    """Return an updated score after a snake eats one food point.

    Args:
        current: Previous score breakdown for the snake.
        snake_length: Snake body length after growing.
        initial_length: Configured starting length of snakes.
        score_config: Scoring rules to apply.

    Returns:
        Updated SnakeScore including base, streak, and length points.
    """
    if (
        current.food_eaten > 0
        and current.ticks_since_food <= score_config.streak_window_ticks
    ):
        streak = current.streak + 1
        earned_streak = score_config.streak_bonus * (streak - 1)
    else:
        streak = 1
        earned_streak = 0

    return _build_score(
        food_eaten=current.food_eaten + 1,
        streak=streak,
        max_streak=max(current.max_streak, streak),
        ticks_since_food=0,
        streak_points=current.streak_points + earned_streak,
        snake_length=snake_length,
        initial_length=initial_length,
        score_config=score_config,
    )


def record_tick_without_food(
    current: SnakeScore,
    *,
    snake_length: int,
    initial_length: int,
    score_config: ScoreConfig,
) -> SnakeScore:
    """Return an updated score after a tick where no food was eaten.

    Expires the active streak if `streak_window_ticks` has passed without
    eating food, while preserving all points already earned.

    Args:
        current: Previous score breakdown for the snake.
        snake_length: Current snake body length.
        initial_length: Configured starting length of snakes.
        score_config: Scoring rules to apply.

    Returns:
        Updated SnakeScore with incremented tick timer and streak state.
    """
    ticks_since_food = current.ticks_since_food + 1
    streak = (
        0
        if ticks_since_food > score_config.streak_window_ticks
        else current.streak
    )
    return _build_score(
        food_eaten=current.food_eaten,
        streak=streak,
        max_streak=current.max_streak,
        ticks_since_food=ticks_since_food,
        streak_points=current.streak_points,
        snake_length=snake_length,
        initial_length=initial_length,
        score_config=score_config,
    )


def leader_label(player_total: int, ai_total: int) -> str:
    """Return a concise label describing who currently leads."""
    if player_total > ai_total:
        return "You lead"
    if ai_total > player_total:
        return "AI leads"
    return "Tie"
