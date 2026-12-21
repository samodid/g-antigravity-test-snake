"""Core game orchestration for the Snake game."""

import collections
import dataclasses
import random
import time

from snake_game import config
from snake_game import models
from snake_game import renderer as renderer_lib
from snake_game import scoring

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
        """Reset the game to its initial state with player and AI snakes.

        Returns:
            The freshly initialized game state.
        """
        player_y = self.config.board_height // 3
        player_head_x = max(
            self.config.board_width // 2,
            self.config.initial_length - 1,
        )
        player_body = tuple(
            models.Position(x=player_head_x - offset, y=player_y)
            for offset in range(self.config.initial_length)
        )
        snake = models.Snake(
            body=player_body,
            direction=models.Direction.RIGHT,
        )

        ai_y = (2 * self.config.board_height) // 3
        ai_head_x = min(
            self.config.board_width // 2,
            self.config.board_width - self.config.initial_length,
        )
        ai_body = tuple(
            models.Position(x=ai_head_x + offset, y=ai_y)
            for offset in range(self.config.initial_length)
        )
        ai_snake = models.Snake(
            body=ai_body,
            direction=models.Direction.LEFT,
        )

        self._pending_direction = None
        foods = self._spawn_foods(
            occupied=set(player_body) | set(ai_body),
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
            ai_snake=ai_snake,
            ai_score=0,
            player_score=scoring.SnakeScore(),
            ai_score_details=scoring.SnakeScore(),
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
            self.state = dataclasses.replace(
                self.state,
                status=models.GameStatus.PAUSED,
            )
        elif self.state.status is models.GameStatus.PAUSED:
            self.state = dataclasses.replace(
                self.state,
                status=models.GameStatus.RUNNING,
            )

    def step(self) -> models.GameState:
        """Advance the game simulation by one tick for all active snakes.

        Returns:
            Updated game state after movement, food, and collision checks.
        """
        if self.state.status in (
            models.GameStatus.GAME_OVER,
            models.GameStatus.WON,
            models.GameStatus.PAUSED,
        ):
            return self.state

        player = self.state.snake
        ai_snake = self.state.ai_snake
        foods = self.state.foods
        player_score = self.state.player_score
        ai_score_details = self.state.ai_score_details
        board_cells = self.state.board_width * self.state.board_height

        desired_direction = self._pending_direction or player.direction
        self._pending_direction = None

        ai_body = set(ai_snake.body) if ai_snake is not None else set()
        new_player, foods, ate_food = self._advance_snake(
            snake=player,
            desired_direction=desired_direction,
            foods=foods,
            other_body=ai_body,
        )
        player_score = self._update_score(
            current=player_score,
            ate_food=ate_food,
            snake_length=len(new_player.body),
        )

        new_status = (
            models.GameStatus.WON
            if ate_food and len(new_player.body) + len(ai_body) >= board_cells
            else models.GameStatus.RUNNING
        )

        new_ai = ai_snake
        if ai_snake is not None and new_status is models.GameStatus.RUNNING:
            player_body = set(new_player.body)
            ai_desired = self._choose_ai_direction(
                ai_snake=ai_snake,
                foods=foods,
                other_body=player_body,
            )
            new_ai, foods, ai_ate_food = self._advance_snake(
                snake=ai_snake,
                desired_direction=ai_desired,
                foods=foods,
                other_body=player_body,
            )
            ai_score_details = self._update_score(
                current=ai_score_details,
                ate_food=ai_ate_food,
                snake_length=len(new_ai.body),
            )
            if (
                ai_ate_food
                and len(new_player.body) + len(new_ai.body) >= board_cells
            ):
                new_status = models.GameStatus.WON

        self.state = models.GameState(
            board_width=self.state.board_width,
            board_height=self.state.board_height,
            snake=new_player,
            foods=foods,
            score=player_score.total,
            status=new_status,
            ai_snake=new_ai,
            ai_score=ai_score_details.total,
            player_score=player_score,
            ai_score_details=ai_score_details,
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

    def _update_score(
        self,
        current: scoring.SnakeScore,
        *,
        ate_food: bool,
        snake_length: int,
    ) -> scoring.SnakeScore:
        """Compute a snake's updated score after a single simulation tick."""
        if ate_food:
            return scoring.record_food_eaten(
                current,
                snake_length=snake_length,
                initial_length=self.config.initial_length,
                score_config=self.config.scoring,
            )
        return scoring.record_tick_without_food(
            current,
            snake_length=snake_length,
            initial_length=self.config.initial_length,
            score_config=self.config.scoring,
        )

    def _advance_snake(
        self,
        snake: models.Snake,
        desired_direction: models.Direction,
        foods: frozenset[models.Position],
        other_body: set[models.Position],
    ) -> tuple[models.Snake, frozenset[models.Position], bool]:
        """Advance one snake using immortal auto-turn and head/tail swap."""
        next_direction = self._resolve_direction(
            desired=desired_direction,
            snake=snake,
            foods=foods,
            other_body=other_body,
        )
        if next_direction is None:
            snake = _reverse_snake(snake)
            next_direction = self._resolve_direction(
                desired=snake.direction,
                snake=snake,
                foods=foods,
                other_body=other_body,
            )
            if next_direction is None:
                return snake, foods, False

        new_head = snake.head.moved(next_direction)
        ate_food = new_head in foods
        if ate_food:
            new_body = (new_head, *snake.body)
            new_foods = self._spawn_foods(
                occupied=set(new_body) | other_body,
                existing_foods=foods - {new_head},
                target_count=self.config.food_count,
            )
        else:
            new_body = (new_head, *snake.body[:-1])
            new_foods = foods

        return (
            models.Snake(body=new_body, direction=next_direction),
            new_foods,
            ate_food,
        )

    def _choose_ai_direction(
        self,
        ai_snake: models.Snake,
        foods: frozenset[models.Position],
        other_body: set[models.Position],
    ) -> models.Direction:
        """Choose the AI snake's next direction to hunt the nearest food."""
        ordered_dirs = (
            ai_snake.direction,
            *_turn_candidates(ai_snake.direction),
        )
        safe_dirs = [
            direction
            for direction in ordered_dirs
            if self._is_safe_move(direction, ai_snake, foods, other_body)
        ]
        if not safe_dirs or not foods:
            return ai_snake.direction

        bfs_dir = self._bfs_direction_to_food(
            ai_snake=ai_snake,
            foods=foods,
            other_body=other_body,
            ordered_dirs=ordered_dirs,
            safe_dirs=safe_dirs,
        )
        if bfs_dir is not None:
            return bfs_dir

        return min(
            safe_dirs,
            key=lambda d: self._nearest_food_distance(
                ai_snake.head.moved(d),
                foods,
            ),
        )

    def _bfs_direction_to_food(
        self,
        ai_snake: models.Snake,
        foods: frozenset[models.Position],
        other_body: set[models.Position],
        ordered_dirs: tuple[models.Direction, ...],
        safe_dirs: list[models.Direction],
    ) -> models.Direction | None:
        """Return the first step of a shortest safe path to any food point."""
        blocked = other_body | set(ai_snake.body[:-1])
        visited = {ai_snake.head}
        queue: collections.deque[tuple[models.Position, models.Direction]] = (
            collections.deque()
        )

        for direction in safe_dirs:
            next_pos = ai_snake.head.moved(direction)
            if next_pos in foods:
                return direction
            visited.add(next_pos)
            queue.append((next_pos, direction))

        while queue:
            pos, first_dir = queue.popleft()
            for direction in ordered_dirs:
                neighbor = pos.moved(direction)
                if (
                    neighbor in visited
                    or neighbor in blocked
                    or not self._in_bounds(neighbor)
                ):
                    continue
                if neighbor in foods:
                    return first_dir
                visited.add(neighbor)
                queue.append((neighbor, first_dir))

        return None

    def _nearest_food_distance(
        self,
        pos: models.Position,
        foods: frozenset[models.Position],
    ) -> int:
        """Return Manhattan distance from `pos` to the closest food point."""
        return min(
            abs(pos.x - food.x) + abs(pos.y - food.y) for food in foods
        )

    def _resolve_direction(
        self,
        desired: models.Direction,
        snake: models.Snake,
        foods: frozenset[models.Position],
        other_body: set[models.Position],
    ) -> models.Direction | None:
        """Return a safe direction, turning away from walls or snakes."""
        candidates = (desired, *_turn_candidates(desired))
        for candidate in candidates:
            if self._is_safe_move(candidate, snake, foods, other_body):
                return candidate
        return None

    def _is_safe_move(
        self,
        direction: models.Direction,
        snake: models.Snake,
        foods: frozenset[models.Position],
        other_body: set[models.Position],
    ) -> bool:
        """Return whether moving one step in `direction` avoids collisions."""
        new_head = snake.head.moved(direction)
        if not self._in_bounds(new_head) or new_head in other_body:
            return False
        ate_food = new_head in foods
        collision_body = snake.body if ate_food else snake.body[:-1]
        return new_head not in collision_body

    def _in_bounds(self, pos: models.Position) -> bool:
        """Return whether `pos` lies inside the playable board."""
        return (
            0 <= pos.x < self.state.board_width
            and 0 <= pos.y < self.state.board_height
        )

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
