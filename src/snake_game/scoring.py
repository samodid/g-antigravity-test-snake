"""Configurable per-snake score calculation helpers."""

import dataclasses

DEFAULT_POINTS_PER_FOOD = 10
DEFAULT_RUNNING_FOOD_MULTIPLIER = 10
DEFAULT_LENGTH_BONUS_PER_SEGMENT = 2
DEFAULT_STREAK_BONUS = 5
DEFAULT_STREAK_WINDOW_TICKS = 10
DEFAULT_POISON_PENALTY = 10


@dataclasses.dataclass(frozen=True)
class ScoreConfig:
    """Configuration controlling how snake scores are calculated.

    Attributes:
        points_per_food: Base points awarded for each own static food eaten.
        running_food_multiplier: Score multiplier applied to `points_per_food`
            when eating shared running food (`@`).
        length_bonus_per_segment: Bonus points per body segment beyond the
            snake's initial length.
        streak_bonus: Additional points per consecutive streak step when eating
            food within `streak_window_ticks` ticks of the previous food.
        streak_window_ticks: Maximum ticks between foods to keep a streak alive.
        poison_penalty: Points subtracted when eating an opponent's food point.
    """

    points_per_food: int = DEFAULT_POINTS_PER_FOOD
    running_food_multiplier: int = DEFAULT_RUNNING_FOOD_MULTIPLIER
    length_bonus_per_segment: int = DEFAULT_LENGTH_BONUS_PER_SEGMENT
    streak_bonus: int = DEFAULT_STREAK_BONUS
    streak_window_ticks: int = DEFAULT_STREAK_WINDOW_TICKS
    poison_penalty: int = DEFAULT_POISON_PENALTY

    def __post_init__(self) -> None:
        """Validate scoring parameters.

        Raises:
            ValueError: If any scoring parameter is out of range.
        """
        if self.points_per_food < 1:
            raise ValueError("points_per_food must be at least 1.")
        if self.running_food_multiplier < 1:
            raise ValueError("running_food_multiplier must be at least 1.")
        if self.length_bonus_per_segment < 0:
            raise ValueError("length_bonus_per_segment cannot be negative.")
        if self.streak_bonus < 0:
            raise ValueError("streak_bonus cannot be negative.")
        if self.streak_window_ticks < 1:
            raise ValueError("streak_window_ticks must be at least 1.")
        if self.poison_penalty < 0:
            raise ValueError("poison_penalty cannot be negative.")


@dataclasses.dataclass(frozen=True)
class SnakeScore:
    """Detailed score breakdown for a single snake.

    Attributes:
        food_eaten: Total number of edible food points eaten (static + running).
        running_food_eaten: Number of shared running food points eaten.
        poison_eaten: Total number of opponent (poisoned) food points eaten.
        kamikaze_hits: Total number of kamikaze food hits taken.
        streak: Active food-eating streak count.
        max_streak: Highest streak achieved in this session.
        ticks_since_food: Ticks elapsed since the last own food was eaten.
        food_points: Base points earned from own food eaten.
        streak_points: Cumulative bonus points earned from streaks.
        length_bonus: Bonus points from growth beyond initial length.
        poison_penalty: Cumulative points lost to opponent food.
        kamikaze_penalty: Cumulative points lost to kamikaze hits.
        total: Total calculated score (clamped at 0).
    """

    food_eaten: int = 0
    running_food_eaten: int = 0
    poison_eaten: int = 0
    kamikaze_hits: int = 0
    streak: int = 0
    max_streak: int = 0
    ticks_since_food: int = 0
    food_points: int = 0
    streak_points: int = 0
    length_bonus: int = 0
    poison_penalty: int = 0
    kamikaze_penalty: int = 0
    total: int = 0


def _build_score(
    *,
    food_eaten: int,
    running_food_eaten: int,
    poison_eaten: int,
    kamikaze_hits: int,
    streak: int,
    max_streak: int,
    ticks_since_food: int,
    streak_points: int,
    poison_penalty: int,
    kamikaze_penalty: int,
    snake_length: int,
    initial_length: int,
    score_config: ScoreConfig,
) -> SnakeScore:
    """Compute a complete SnakeScore snapshot from raw counters."""
    static_eaten = max(0, food_eaten - running_food_eaten)
    food_points = (
        static_eaten * score_config.points_per_food
        + running_food_eaten
        * score_config.points_per_food
        * score_config.running_food_multiplier
    )
    extra_segments = max(0, snake_length - initial_length)
    length_bonus = extra_segments * score_config.length_bonus_per_segment
    total = max(
        0,
        food_points
        + streak_points
        + length_bonus
        - poison_penalty
        - kamikaze_penalty,
    )
    return SnakeScore(
        food_eaten=food_eaten,
        running_food_eaten=running_food_eaten,
        poison_eaten=poison_eaten,
        kamikaze_hits=kamikaze_hits,
        streak=streak,
        max_streak=max_streak,
        ticks_since_food=ticks_since_food,
        food_points=food_points,
        streak_points=streak_points,
        length_bonus=length_bonus,
        poison_penalty=poison_penalty,
        kamikaze_penalty=kamikaze_penalty,
        total=total,
    )


def record_food_eaten(
    current: SnakeScore,
    *,
    snake_length: int,
    initial_length: int,
    score_config: ScoreConfig,
    is_running_food: bool = False,
) -> SnakeScore:
    """Return an updated score after a snake eats an edible food point.

    Args:
        current: Previous score breakdown for the snake.
        snake_length: Snake body length after growing.
        initial_length: Configured starting length of snakes.
        score_config: Scoring rules to apply.
        is_running_food: True if the eaten food was shared running food (`@`).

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
        running_food_eaten=(
            current.running_food_eaten + (1 if is_running_food else 0)
        ),
        poison_eaten=current.poison_eaten,
        kamikaze_hits=current.kamikaze_hits,
        streak=streak,
        max_streak=max(current.max_streak, streak),
        ticks_since_food=0,
        streak_points=current.streak_points + earned_streak,
        poison_penalty=current.poison_penalty,
        kamikaze_penalty=current.kamikaze_penalty,
        snake_length=snake_length,
        initial_length=initial_length,
        score_config=score_config,
    )


def record_kamikaze_hit(
    current: SnakeScore,
    *,
    snake_length: int,
    initial_length: int,
    score_config: ScoreConfig,
) -> SnakeScore:
    """Return an updated score after a kamikaze hits the snake's head.

    Halves the snake's current total score and breaks any active streak.

    Args:
        current: Previous score breakdown for the snake.
        snake_length: Current snake body length.
        initial_length: Configured starting length of snakes.
        score_config: Scoring rules to apply.

    Returns:
        Updated SnakeScore with total reduced by half.
    """
    baseline = _build_score(
        food_eaten=current.food_eaten,
        running_food_eaten=current.running_food_eaten,
        poison_eaten=current.poison_eaten,
        kamikaze_hits=current.kamikaze_hits,
        streak=0,
        max_streak=current.max_streak,
        ticks_since_food=current.ticks_since_food,
        streak_points=current.streak_points,
        poison_penalty=current.poison_penalty,
        kamikaze_penalty=current.kamikaze_penalty,
        snake_length=snake_length,
        initial_length=initial_length,
        score_config=score_config,
    )
    loss = baseline.total - (baseline.total // 2)
    return _build_score(
        food_eaten=current.food_eaten,
        running_food_eaten=current.running_food_eaten,
        poison_eaten=current.poison_eaten,
        kamikaze_hits=current.kamikaze_hits + 1,
        streak=0,
        max_streak=current.max_streak,
        ticks_since_food=current.ticks_since_food,
        streak_points=current.streak_points,
        poison_penalty=current.poison_penalty,
        kamikaze_penalty=current.kamikaze_penalty + loss,
        snake_length=snake_length,
        initial_length=initial_length,
        score_config=score_config,
    )


def record_poison_eaten(
    current: SnakeScore,
    *,
    snake_length: int,
    initial_length: int,
    score_config: ScoreConfig,
) -> SnakeScore:
    """Return an updated score after eating an opponent's poisoned food point.

    Breaks the active streak, applies `poison_penalty`, and updates the length
    bonus for the shrunk snake.

    Args:
        current: Previous score breakdown for the snake.
        snake_length: Snake body length after shrinking.
        initial_length: Configured starting length of snakes.
        score_config: Scoring rules to apply.

    Returns:
        Updated SnakeScore with penalty applied and total clamped at 0.
    """
    return _build_score(
        food_eaten=current.food_eaten,
        running_food_eaten=current.running_food_eaten,
        poison_eaten=current.poison_eaten + 1,
        kamikaze_hits=current.kamikaze_hits,
        streak=0,
        max_streak=current.max_streak,
        ticks_since_food=current.ticks_since_food + 1,
        streak_points=current.streak_points,
        poison_penalty=current.poison_penalty + score_config.poison_penalty,
        kamikaze_penalty=current.kamikaze_penalty,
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
        running_food_eaten=current.running_food_eaten,
        poison_eaten=current.poison_eaten,
        kamikaze_hits=current.kamikaze_hits,
        streak=streak,
        max_streak=current.max_streak,
        ticks_since_food=ticks_since_food,
        streak_points=current.streak_points,
        poison_penalty=current.poison_penalty,
        kamikaze_penalty=current.kamikaze_penalty,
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
