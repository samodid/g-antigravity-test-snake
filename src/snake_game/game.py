"""Core game orchestration for the Snake game."""

import random
import time

from snake_game import config
from snake_game import models
from snake_game import renderer as renderer_lib

_CLOCKWISE_DIRECTIONS = (
    models.Direction.UP,
    models.Direction.RIGHT,
    models.Direction.DOWN,
    models.Direction.LEFT,
)


def _opposite_direction(direction: models.Direction) -> models.Direction:
    """Return the direction directly opposite to `direction`."""
    index = _CLOCKWISE_DIRECTIONS.index(direction)
    return _CLOCKWISE_DIRECTIONS[(index + 2) % 4]


def _turn_candidates(
    direction: models.Direction,
) -> tuple[models.Direction, ...]:
    """Return perpendicular and opposite directions for auto-turning."""
    index = _CLOCKWISE_DIRECTIONS.index(direction)
    return (
        _CLOCKWISE_DIRECTIONS[(index + 1) % 4],
        _CLOCKWISE_DIRECTIONS[(index - 1) % 4],
        _CLOCKWISE_DIRECTIONS[(index + 2) % 4],
    )


def _reverse_snake(snake: models.Snake) -> models.Snake:
    """Swap a snake's head and tail and point it outward from the neck."""
    reversed_body = tuple(reversed(snake.body))
    if len(reversed_body) >= 2:
        new_head, new_neck = reversed_body[0], reversed_body[1]
        delta = (new_head.x - new_neck.x, new_head.y - new_neck.y)
        new_direction = models.Direction(delta)
    else:
        new_direction = _opposite_direction(snake.direction)
    return models.Snake(body=reversed_body, direction=new_direction)


class SnakeGame:
    """Coordinates game state transitions independently of the UI.

    Attributes:
        config: Immutable configuration for this game session.
        state: Latest game state snapshot.
    """

    def __init__(
        self,
        game_config: config.GameConfig | None = None,
        rng: random.Random | None = None,
    ) -> None:
        """Initialize a new Snake game instance.

        Args:
            game_config: Optional game configuration; uses defaults if omitted.
            rng: Optional random number generator for deterministic tests.
        """
        self.config = game_config or config.GameConfig()
        self._rng = rng or random.Random()
        self._pending_direction: models.Direction | None = None
        self.state = self.reset()

    def reset(self) -> models.GameState:
        """Reset the game to its initial state and populate food points.

        Returns:
            The freshly initialized game state.
        """
        start_x = max(
            self.config.board_width // 2,
            self.config.initial_length - 1,
        )
        center_y = self.config.board_height // 2
        body = tuple(
            models.Position(x=start_x - offset, y=center_y)
            for offset in range(self.config.initial_length)
        )
        snake = models.Snake(body=body, direction=models.Direction.RIGHT)
        self._pending_direction = None
        foods = self._spawn_foods(
            occupied=set(body),
            existing_foods=frozenset(),
            target_count=self.config.food_count,
        )
        self.state = models.GameState(
            board_width=self.config.board_width,
            board_height=self.config.board_height,
            snake=snake,
            foods=foods,
            score=0,
            status=models.GameStatus.READY,
        )
        return self.state

    def set_direction(self, direction: models.Direction) -> None:
        """Queue a direction change for the next simulation tick.

        Ignores directions that would immediately reverse the snake.

        Args:
            direction: Requested movement direction.
        """
        if not self.state.snake.direction.is_opposite(direction):
            self._pending_direction = direction

    def toggle_pause(self) -> None:
        """Toggle pause state when the game is active."""
        if self.state.status is models.GameStatus.RUNNING:
            self.state = models.GameState(
                board_width=self.state.board_width,
                board_height=self.state.board_height,
                snake=self.state.snake,
                foods=self.state.foods,
                score=self.state.score,
                status=models.GameStatus.PAUSED,
            )
        elif self.state.status is models.GameStatus.PAUSED:
            self.state = models.GameState(
                board_width=self.state.board_width,
                board_height=self.state.board_height,
                snake=self.state.snake,
                foods=self.state.foods,
                score=self.state.score,
                status=models.GameStatus.RUNNING,
            )

    def step(self) -> models.GameState:
        """Advance the game simulation by one tick.

        Returns:
            Updated game state after movement, food, and collision checks.
        """
        if self.state.status in (
            models.GameStatus.GAME_OVER,
            models.GameStatus.WON,
            models.GameStatus.PAUSED,
        ):
            return self.state

        snake = self.state.snake
        desired_direction = self._pending_direction or snake.direction
        self._pending_direction = None

        next_direction = self._resolve_direction(desired_direction, snake)
        if next_direction is None:
            snake = _reverse_snake(snake)
            next_direction = self._resolve_direction(snake.direction, snake)
            if next_direction is None:
                self.state = models.GameState(
                    board_width=self.state.board_width,
                    board_height=self.state.board_height,
                    snake=snake,
                    foods=self.state.foods,
                    score=self.state.score,
                    status=models.GameStatus.RUNNING,
                )
                return self.state

        new_head = snake.head.moved(next_direction)
        ate_food = new_head in self.state.foods

        if ate_food:
            new_body = (new_head, *snake.body)
            new_score = self.state.score + 1
            remaining_foods = self.state.foods - {new_head}
            new_foods = self._spawn_foods(
                occupied=set(new_body),
                existing_foods=remaining_foods,
                target_count=self.config.food_count,
            )
            board_cells = self.state.board_width * self.state.board_height
            new_status = (
                models.GameStatus.WON
                if len(new_body) >= board_cells
                else models.GameStatus.RUNNING
            )
        else:
            new_body = (new_head, *snake.body[:-1])
            new_score = self.state.score
            new_foods = self.state.foods
            new_status = models.GameStatus.RUNNING

        self.state = models.GameState(
            board_width=self.state.board_width,
            board_height=self.state.board_height,
            snake=models.Snake(body=new_body, direction=next_direction),
            foods=new_foods,
            score=new_score,
            status=new_status,
        )
        return self.state

    def run(
        self,
        ui: renderer_lib.Renderer,
        *,
        max_ticks: int | None = None,
    ) -> None:
        """Run the interactive game loop using the supplied renderer.

        Args:
            ui: Renderer implementation handling display and input.
            max_ticks: Optional cap on loop iterations (useful for tests).
        """
        tick_interval = 1.0 / self.config.tick_rate_hz
        next_tick = time.monotonic() + tick_interval
        ticks = 0

        try:
            ui.render(self.state)
            while max_ticks is None or ticks < max_ticks:
                event = ui.poll_input()
                if event.quit_requested:
                    break
                if event.restart_requested:
                    self.reset()
                elif event.pause_toggled:
                    self.toggle_pause()
                elif event.direction is not None:
                    self.set_direction(event.direction)

                if self.state.status in (
                    models.GameStatus.READY,
                    models.GameStatus.RUNNING,
                ):
                    self.step()

                ui.render(self.state)
                ticks += 1

                if max_ticks is not None and ticks >= max_ticks:
                    break

                sleep_seconds = next_tick - time.monotonic()
                if sleep_seconds > 0:
                    time.sleep(sleep_seconds)
                next_tick = max(next_tick + tick_interval, time.monotonic())
        finally:
            ui.close()

    def _resolve_direction(
        self,
        desired: models.Direction,
        snake: models.Snake,
    ) -> models.Direction | None:
        """Return a safe direction, turning away from walls or self.

        Args:
            desired: Direction the snake intends to move next.
            snake: Snake state to evaluate moves from.

        Returns:
            `desired` if safe, otherwise the first safe fallback direction, or
            None if every direction is blocked.
        """
        candidates = (desired, *_turn_candidates(desired))
        for candidate in candidates:
            if self._is_safe_move(candidate, snake):
                return candidate
        return None

    def _is_safe_move(
        self,
        direction: models.Direction,
        snake: models.Snake,
    ) -> bool:
        """Return whether moving one step in `direction` avoids collisions."""
        new_head = snake.head.moved(direction)
        if (
            new_head.x < 0
            or new_head.x >= self.state.board_width
            or new_head.y < 0
            or new_head.y >= self.state.board_height
        ):
            return False
        ate_food = new_head in self.state.foods
        collision_body = snake.body if ate_food else snake.body[:-1]
        return new_head not in collision_body

    def _spawn_foods(
        self,
        occupied: set[models.Position],
        existing_foods: frozenset[models.Position],
        target_count: int,
    ) -> frozenset[models.Position]:
        """Replenish food points up to `target_count` on empty cells."""
        needed = target_count - len(existing_foods)
        if needed <= 0:
            return existing_foods

        blocked = occupied | existing_foods
        empty_cells = [
            models.Position(x=x, y=y)
            for y in range(self.config.board_height)
            for x in range(self.config.board_width)
            if models.Position(x=x, y=y) not in blocked
        ]
        if not empty_cells:
            return existing_foods

        chosen = self._rng.sample(empty_cells, k=min(needed, len(empty_cells)))
        return existing_foods | frozenset(chosen)
