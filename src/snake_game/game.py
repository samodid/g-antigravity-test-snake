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


def _consume_slow_tick(
    slow_remaining: float,
    skip_next_tick: bool,
    elapsed: float,
) -> tuple[bool, float, bool]:
    """Advance poison slowdown state and report whether the snake moves.

    When slowed, a snake moves on every second tick (2x slower).

    Returns:
        Tuple of (should_move, new_slow_remaining, new_skip_next_tick).
    """
    if slow_remaining <= 0.0:
        return True, 0.0, False
    new_remaining = max(0.0, slow_remaining - elapsed)
    if skip_next_tick:
        return False, new_remaining, False
    return True, new_remaining, new_remaining > 0.0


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
        self._pending_directions: collections.deque[models.Direction] = (
            collections.deque(maxlen=2)
        )
        self.state = self.reset()

    def reset(self) -> models.GameState:
        """Reset the game to its initial state with two snakes and split food.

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

        player_target, ai_target = self._food_targets(has_ai=True)
        snakes_occupied = set(player_body) | set(ai_body)
        player_foods = self._spawn_foods(
            occupied=snakes_occupied,
            existing_foods=frozenset(),
            target_count=player_target,
        )
        ai_foods = self._spawn_foods(
            occupied=snakes_occupied | player_foods,
            existing_foods=frozenset(),
            target_count=ai_target,
        )
        initial_ages = tuple(
            (pos, 0.0)
            for pos in sorted(
                player_foods | ai_foods,
                key=lambda p: (p.y, p.x),
            )
        )

        self._pending_directions.clear()
        self.state = models.GameState(
            board_width=self.config.board_width,
            board_height=self.config.board_height,
            snake=snake,
            foods=player_foods,
            score=0,
            status=models.GameStatus.READY,
            ai_snake=ai_snake,
            ai_score=0,
            player_score=scoring.SnakeScore(),
            ai_score_details=scoring.SnakeScore(),
            ai_foods=ai_foods,
            alive_foods=frozenset(),
            kamikaze_foods=frozenset(),
            food_ages=initial_ages,
            alive_food_ages=(),
            kamikaze_ages=(),
            food_move_tick=False,
            player_slow_remaining=0.0,
            ai_slow_remaining=0.0,
            player_skip_next_tick=False,
            ai_skip_next_tick=False,
            player_freeze_remaining=0.0,
            ai_freeze_remaining=0.0,
        )
        return self.state

    def set_direction(self, direction: models.Direction) -> None:
        """Queue a direction change for the next player movement tick.

        Preserves inputs received while slowed down. Pressing the direction
        opposite to the current heading queues a head-and-tail reversal;
        duplicate inputs and reversals of an already-queued turn are ignored.

        Args:
            direction: Requested movement direction.
        """
        if not self._pending_directions:
            if direction is self.state.snake.direction:
                return
            self._pending_directions.append(direction)
            return

        reference = self._pending_directions[-1]
        if direction is reference or reference.is_opposite(direction):
            return
        if len(self._pending_directions) < 2:
            self._pending_directions.append(direction)
        else:
            self._pending_directions[-1] = direction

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

    def step(self, *, dt: float | None = None) -> models.GameState:
        """Advance the game simulation by one tick for all active snakes.

        Args:
            dt: Elapsed time in seconds for poison slowdown timers. Defaults to
                one configured tick interval (`1.0 / tick_rate_hz`).

        Returns:
            Updated game state after movement, food, poison, and collisions.
        """
        if self.state.status in (
            models.GameStatus.GAME_OVER,
            models.GameStatus.WON,
            models.GameStatus.PAUSED,
        ):
            return self.state

        elapsed = (
            1.0 / self.config.tick_rate_hz if dt is None else max(0.0, dt)
        )
        player = self.state.snake
        ai_snake = self.state.ai_snake
        player_foods = self.state.foods
        ai_foods = self.state.ai_foods
        alive_foods = self.state.alive_foods
        kamikaze_foods = self.state.kamikaze_foods
        prior_ages = dict(self.state.food_ages)
        aged_static = {
            pos: prior_ages.get(pos, 0.0) + elapsed
            for pos in (player_foods | ai_foods)
        }
        prior_alive_ages = dict(self.state.alive_food_ages)
        aged_alive = {
            pos: prior_alive_ages.get(pos, 0.0) + elapsed
            for pos in alive_foods
        }
        prior_kamikaze_ages = dict(self.state.kamikaze_ages)
        aged_kamikaze = {
            pos: prior_kamikaze_ages.get(pos, 0.0) + elapsed
            for pos in kamikaze_foods
        }
        food_move_tick = self.state.food_move_tick
        player_score = self.state.player_score
        ai_score_details = self.state.ai_score_details
        player_slow = self.state.player_slow_remaining
        player_skip = self.state.player_skip_next_tick
        ai_slow = self.state.ai_slow_remaining
        ai_skip = self.state.ai_skip_next_tick
        player_freeze = self.state.player_freeze_remaining
        ai_freeze = self.state.ai_freeze_remaining

        has_ai = ai_snake is not None
        player_target, ai_target = self._food_targets(has_ai=has_ai)
        board_cells = self.state.board_width * self.state.board_height

        if player_freeze > 0.0:
            player_freeze = max(0.0, player_freeze - elapsed)
            player_moves = False
        else:
            player_moves, player_slow, player_skip = _consume_slow_tick(
                player_slow,
                player_skip,
                elapsed,
            )
        ai_body = set(ai_snake.body) if ai_snake is not None else set()
        new_player = player
        ate_food = False
        if player_moves:
            desired_direction = (
                self._pending_directions.popleft()
                if self._pending_directions
                else player.direction
            )
            (
                new_player,
                player_foods,
                ai_foods,
                alive_foods,
                ate_food,
                ate_running_food,
                ate_poison,
            ) = self._advance_snake(
                snake=player,
                desired_direction=desired_direction,
                own_foods=player_foods,
                opponent_foods=ai_foods,
                shared_foods=alive_foods,
                hazard_cells=kamikaze_foods,
                own_target=player_target,
                opponent_target=ai_target,
                other_body=ai_body,
            )
            player_score = self._update_score(
                current=player_score,
                ate_food=ate_food,
                ate_running_food=ate_running_food,
                ate_poison=ate_poison,
                snake_length=len(new_player.body),
            )
            if ate_food:
                player_slow = 0.0
                player_skip = False
            elif ate_poison:
                player_slow = self.config.poison_slow_seconds
                player_skip = player_slow > 0.0
            if new_player.head in kamikaze_foods:
                kamikaze_foods = kamikaze_foods - {new_player.head}
                aged_kamikaze.pop(new_player.head, None)
                player_score = scoring.record_kamikaze_hit(
                    player_score,
                    snake_length=len(new_player.body),
                    initial_length=self.config.initial_length,
                    score_config=self.config.scoring,
                )
                player_freeze = self.config.kamikaze_freeze_seconds

        new_status = (
            models.GameStatus.WON
            if player_score.total >= self.config.win_score
            or (
                ate_food
                and len(new_player.body) + len(ai_body) >= board_cells
            )
            else models.GameStatus.RUNNING
        )

        new_ai = ai_snake
        if ai_snake is not None and new_status is models.GameStatus.RUNNING:
            if ai_freeze > 0.0:
                ai_freeze = max(0.0, ai_freeze - elapsed)
                ai_moves = False
            else:
                ai_moves, ai_slow, ai_skip = _consume_slow_tick(
                    ai_slow,
                    ai_skip,
                    elapsed,
                )
            if ai_moves:
                player_body = set(new_player.body)
                ai_desired = self._choose_ai_direction(
                    ai_snake=ai_snake,
                    own_foods=ai_foods | alive_foods,
                    poison_foods=player_foods | kamikaze_foods,
                    other_body=player_body,
                )
                (
                    new_ai,
                    ai_foods,
                    player_foods,
                    alive_foods,
                    ai_ate_food,
                    ai_ate_running_food,
                    ai_ate_poison,
                ) = self._advance_snake(
                    snake=ai_snake,
                    desired_direction=ai_desired,
                    own_foods=ai_foods,
                    opponent_foods=player_foods,
                    shared_foods=alive_foods,
                    hazard_cells=kamikaze_foods,
                    own_target=ai_target,
                    opponent_target=player_target,
                    other_body=player_body,
                )
                ai_score_details = self._update_score(
                    current=ai_score_details,
                    ate_food=ai_ate_food,
                    ate_running_food=ai_ate_running_food,
                    ate_poison=ai_ate_poison,
                    snake_length=len(new_ai.body),
                )
                if ai_ate_food:
                    ai_slow = 0.0
                    ai_skip = False
                elif ai_ate_poison:
                    ai_slow = self.config.poison_slow_seconds
                    ai_skip = ai_slow > 0.0
                if new_ai.head in kamikaze_foods:
                    kamikaze_foods = kamikaze_foods - {new_ai.head}
                    aged_kamikaze.pop(new_ai.head, None)
                    ai_score_details = scoring.record_kamikaze_hit(
                        ai_score_details,
                        snake_length=len(new_ai.body),
                        initial_length=self.config.initial_length,
                        score_config=self.config.scoring,
                    )
                    ai_freeze = self.config.kamikaze_freeze_seconds
                if ai_score_details.total >= self.config.win_score or (
                    ai_ate_food
                    and len(new_player.body) + len(new_ai.body) >= board_cells
                ):
                    new_status = models.GameStatus.WON

        next_food_ages: tuple[tuple[models.Position, float], ...] = ()
        next_alive_ages: tuple[tuple[models.Position, float], ...] = ()
        next_kamikaze_ages: tuple[tuple[models.Position, float], ...] = ()
        if new_status is models.GameStatus.RUNNING:
            alive_foods, kamikaze_foods, alive_age_map, kamikaze_age_map = (
                self._evolve_running_and_expire_kamikaze(
                    alive_foods=alive_foods,
                    kamikaze_foods=kamikaze_foods,
                    aged_alive=aged_alive,
                    aged_kamikaze=aged_kamikaze,
                )
            )
            player_foods, ai_foods, alive_foods, next_food_ages = (
                self._evolve_aged_foods(
                    player_foods=player_foods,
                    ai_foods=ai_foods,
                    alive_foods=alive_foods,
                    aged_static=aged_static,
                )
            )
            for pos in alive_foods:
                alive_age_map.setdefault(pos, 0.0)
            if food_move_tick and alive_foods:
                alive_foods, alive_age_map = self._move_alive_foods(
                    player=new_player,
                    ai_snake=new_ai,
                    player_foods=player_foods,
                    ai_foods=ai_foods,
                    alive_foods=alive_foods,
                    kamikaze_foods=kamikaze_foods,
                    alive_ages=alive_age_map,
                )
            if kamikaze_foods:
                (
                    kamikaze_foods,
                    kamikaze_age_map,
                    hit_player,
                    hit_ai,
                ) = self._move_kamikaze_foods(
                    player=new_player,
                    ai_snake=new_ai,
                    player_foods=player_foods,
                    ai_foods=ai_foods,
                    alive_foods=alive_foods,
                    kamikaze_foods=kamikaze_foods,
                    kamikaze_ages=kamikaze_age_map,
                )
                for _ in range(hit_player):
                    player_score = scoring.record_kamikaze_hit(
                        player_score,
                        snake_length=len(new_player.body),
                        initial_length=self.config.initial_length,
                        score_config=self.config.scoring,
                    )
                    player_freeze = self.config.kamikaze_freeze_seconds
                if new_ai is not None:
                    for _ in range(hit_ai):
                        ai_score_details = scoring.record_kamikaze_hit(
                            ai_score_details,
                            snake_length=len(new_ai.body),
                            initial_length=self.config.initial_length,
                            score_config=self.config.scoring,
                        )
                        ai_freeze = self.config.kamikaze_freeze_seconds

            next_alive_ages = tuple(
                sorted(
                    (
                        (pos, alive_age_map.get(pos, 0.0))
                        for pos in alive_foods
                    ),
                    key=lambda item: (item[0].y, item[0].x),
                )
            )
            next_kamikaze_ages = tuple(
                sorted(
                    (
                        (pos, kamikaze_age_map.get(pos, 0.0))
                        for pos in kamikaze_foods
                    ),
                    key=lambda item: (item[0].y, item[0].x),
                )
            )

        self.state = models.GameState(
            board_width=self.state.board_width,
            board_height=self.state.board_height,
            snake=new_player,
            foods=player_foods,
            score=player_score.total,
            status=new_status,
            ai_snake=new_ai,
            ai_score=ai_score_details.total,
            player_score=player_score,
            ai_score_details=ai_score_details,
            ai_foods=ai_foods,
            alive_foods=alive_foods,
            kamikaze_foods=kamikaze_foods,
            food_ages=next_food_ages,
            alive_food_ages=next_alive_ages,
            kamikaze_ages=next_kamikaze_ages,
            food_move_tick=not food_move_tick,
            player_slow_remaining=player_slow,
            ai_slow_remaining=ai_slow,
            player_skip_next_tick=player_skip,
            ai_skip_next_tick=ai_skip,
            player_freeze_remaining=player_freeze,
            ai_freeze_remaining=ai_freeze,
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
        last_tick = time.monotonic()
        next_tick = last_tick + tick_interval
        ticks = 0

        try:
            ui.render(self.state)
            while max_ticks is None or ticks < max_ticks:
                if self._apply_input_event(ui.poll_input()):
                    break

                now = time.monotonic()
                dt = now - last_tick
                last_tick = now
                if self.state.status in (
                    models.GameStatus.READY,
                    models.GameStatus.RUNNING,
                ):
                    self.step(dt=dt)

                ui.render(self.state)
                ticks += 1

                if max_ticks is not None and ticks >= max_ticks:
                    break

                stop_requested = False
                while True:
                    remaining = next_tick - time.monotonic()
                    if remaining <= 0:
                        break
                    if remaining <= 0.015:
                        time.sleep(remaining)
                        break
                    time.sleep(0.015)
                    if self._apply_input_event(ui.poll_input()):
                        stop_requested = True
                        break
                if stop_requested:
                    break
                next_tick = max(next_tick + tick_interval, time.monotonic())
        finally:
            ui.close()

    def _apply_input_event(self, event: models.InputEvent) -> bool:
        """Apply one polled input event and return True if quit requested."""
        if event.quit_requested:
            return True
        if event.restart_requested:
            self.reset()
        elif event.pause_toggled:
            self.toggle_pause()
        else:
            directions = (
                event.directions
                if event.directions
                else (
                    (event.direction,) if event.direction is not None else ()
                )
            )
            for direction in directions:
                self.set_direction(direction)
        return False

    def _food_targets(self, *, has_ai: bool) -> tuple[int, int]:
        """Return target (player_static, ai_static) food counts."""
        if not has_ai:
            return self.config.food_count, 0
        return (self.config.food_count + 1) // 2, self.config.food_count // 2

    def _evolve_running_and_expire_kamikaze(
        self,
        alive_foods: frozenset[models.Position],
        kamikaze_foods: frozenset[models.Position],
        aged_alive: dict[models.Position, float],
        aged_kamikaze: dict[models.Position, float],
    ) -> tuple[
        frozenset[models.Position],
        frozenset[models.Position],
        dict[models.Position, float],
        dict[models.Position, float],
    ]:
        """Promote old `@` to `!` after 30s and remove expired `!` items."""
        next_alive: set[models.Position] = set()
        alive_age_map: dict[models.Position, float] = {}
        next_kamikaze: set[models.Position] = set()
        kamikaze_age_map: dict[models.Position, float] = {}

        for pos in kamikaze_foods:
            age = aged_kamikaze.get(pos, 0.0)
            if age < self.config.kamikaze_lifetime_seconds:
                next_kamikaze.add(pos)
                kamikaze_age_map[pos] = age

        for pos in alive_foods:
            age = aged_alive.get(pos, 0.0)
            if age >= self.config.running_food_kamikaze_seconds:
                next_kamikaze.add(pos)
                kamikaze_age_map[pos] = 0.0
            else:
                next_alive.add(pos)
                alive_age_map[pos] = age

        return (
            frozenset(next_alive),
            frozenset(next_kamikaze),
            alive_age_map,
            kamikaze_age_map,
        )

    def _evolve_aged_foods(
        self,
        player_foods: frozenset[models.Position],
        ai_foods: frozenset[models.Position],
        alive_foods: frozenset[models.Position],
        aged_static: dict[models.Position, float],
    ) -> tuple[
        frozenset[models.Position],
        frozenset[models.Position],
        frozenset[models.Position],
        tuple[tuple[models.Position, float], ...],
    ]:
        """Evolve aged static foods into `@` up to `max_running_food`."""
        player_set = set(player_foods)
        ai_set = set(ai_foods)
        alive_ordered = sorted(alive_foods, key=lambda p: (p.y, p.x))
        alive_set = set(alive_ordered[: self.config.max_running_food])
        next_ages: dict[models.Position, float] = {}

        static_ordered = sorted(
            player_set | ai_set,
            key=lambda p: (-aged_static.get(p, 0.0), p.y, p.x),
        )
        for pos in static_ordered:
            age = aged_static.get(pos, 0.0)
            if age >= self.config.food_evolve_seconds:
                player_set.discard(pos)
                ai_set.discard(pos)
                if len(alive_set) < self.config.max_running_food:
                    alive_set.add(pos)
            else:
                next_ages[pos] = age

        ordered_ages = tuple(
            sorted(
                next_ages.items(),
                key=lambda item: (item[0].y, item[0].x),
            )
        )
        return (
            frozenset(player_set),
            frozenset(ai_set),
            frozenset(alive_set),
            ordered_ages,
        )

    def _move_alive_foods(
        self,
        player: models.Snake,
        ai_snake: models.Snake | None,
        player_foods: frozenset[models.Position],
        ai_foods: frozenset[models.Position],
        alive_foods: frozenset[models.Position],
        kamikaze_foods: frozenset[models.Position],
        alive_ages: dict[models.Position, float],
    ) -> tuple[frozenset[models.Position], dict[models.Position, float]]:
        """Move each shared running food one cell away from nearby snakes."""
        alive_set = set(alive_foods)
        age_map = dict(alive_ages)
        snake_cells = set(player.body)
        threats = [player.head]
        if ai_snake is not None:
            snake_cells |= set(ai_snake.body)
            threats.append(ai_snake.head)

        blocked_items = player_foods | ai_foods | kamikaze_foods
        for pos in sorted(alive_set, key=lambda p: (p.y, p.x)):
            occupied = snake_cells | blocked_items | alive_set
            new_pos = self._choose_escape_cell(pos, threats, occupied)
            if new_pos != pos:
                alive_set.remove(pos)
                alive_set.add(new_pos)
                age_map[new_pos] = age_map.pop(pos, 0.0)

        return frozenset(alive_set), age_map

    def _move_kamikaze_foods(
        self,
        player: models.Snake,
        ai_snake: models.Snake | None,
        player_foods: frozenset[models.Position],
        ai_foods: frozenset[models.Position],
        alive_foods: frozenset[models.Position],
        kamikaze_foods: frozenset[models.Position],
        kamikaze_ages: dict[models.Position, float],
    ) -> tuple[
        frozenset[models.Position],
        dict[models.Position, float],
        int,
        int,
    ]:
        """Move each kamikaze toward the nearest snake head; detonate on hit."""
        kamikaze_set = set(kamikaze_foods)
        age_map = dict(kamikaze_ages)
        hit_player = 0
        hit_ai = 0

        body_obstacles = set(player.body[1:])
        targets = [player.head]
        if ai_snake is not None:
            body_obstacles |= set(ai_snake.body[1:])
            targets.append(ai_snake.head)
        other_foods = player_foods | ai_foods | alive_foods

        for pos in sorted(kamikaze_set, key=lambda p: (p.y, p.x)):
            occupied = body_obstacles | other_foods | kamikaze_set
            new_pos = self._choose_attack_cell(pos, targets, occupied)
            age = age_map.pop(pos, 0.0)
            kamikaze_set.remove(pos)

            if new_pos == player.head:
                hit_player += 1
                continue
            if ai_snake is not None and new_pos == ai_snake.head:
                hit_ai += 1
                continue

            kamikaze_set.add(new_pos)
            age_map[new_pos] = age

        return frozenset(kamikaze_set), age_map, hit_player, hit_ai

    def _choose_attack_cell(
        self,
        pos: models.Position,
        targets: list[models.Position],
        occupied: set[models.Position],
    ) -> models.Position:
        """Choose an adjacent cell moving closest to the nearest snake head."""
        valid = [
            pos.moved(direction)
            for direction in _CLOCKWISE_DIRECTIONS
            if self._in_bounds(pos.moved(direction))
            and pos.moved(direction) not in occupied
        ]
        if not valid:
            return pos
        best_dist = min(
            min(abs(cell.x - t.x) + abs(cell.y - t.y) for t in targets)
            for cell in valid
        )
        closest = [
            cell
            for cell in valid
            if min(abs(cell.x - t.x) + abs(cell.y - t.y) for t in targets)
            == best_dist
        ]
        return self._rng.choice(closest)

    def _choose_escape_cell(
        self,
        pos: models.Position,
        threats: list[models.Position],
        occupied: set[models.Position],
    ) -> models.Position:
        """Choose an adjacent free cell maximizing clearance from snakes."""

        def _score(cell: models.Position) -> tuple[int, int, int]:
            dists = [abs(cell.x - t.x) + abs(cell.y - t.y) for t in threats]
            return (min(dists), sum(dists), self._wall_margin(cell))

        current_min_dist = min(
            abs(pos.x - t.x) + abs(pos.y - t.y) for t in threats
        )
        valid_neighbors = [
            pos.moved(direction)
            for direction in _CLOCKWISE_DIRECTIONS
            if self._in_bounds(pos.moved(direction))
            and pos.moved(direction) not in occupied
        ]
        escaping = [
            cell
            for cell in valid_neighbors
            if min(abs(cell.x - t.x) + abs(cell.y - t.y) for t in threats)
            >= current_min_dist
        ]
        if not escaping:
            return pos

        best_score = max(_score(cell) for cell in escaping)
        top_cells = [cell for cell in escaping if _score(cell) == best_score]
        return self._rng.choice(top_cells)

    def _wall_margin(self, pos: models.Position) -> int:
        """Return minimum distance from `pos` to any board wall."""
        return min(
            pos.x,
            self.state.board_width - 1 - pos.x,
            pos.y,
            self.state.board_height - 1 - pos.y,
        )

    def _update_score(
        self,
        current: scoring.SnakeScore,
        *,
        ate_food: bool,
        ate_running_food: bool,
        ate_poison: bool,
        snake_length: int,
    ) -> scoring.SnakeScore:
        """Compute a snake's updated score after a single move."""
        if ate_food:
            return scoring.record_food_eaten(
                current,
                snake_length=snake_length,
                initial_length=self.config.initial_length,
                score_config=self.config.scoring,
                is_running_food=ate_running_food,
            )
        if ate_poison:
            return scoring.record_poison_eaten(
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
        own_foods: frozenset[models.Position],
        opponent_foods: frozenset[models.Position],
        shared_foods: frozenset[models.Position],
        hazard_cells: frozenset[models.Position],
        own_target: int,
        opponent_target: int,
        other_body: set[models.Position],
    ) -> tuple[
        models.Snake,
        frozenset[models.Position],
        frozenset[models.Position],
        frozenset[models.Position],
        bool,
        bool,
        bool,
    ]:
        """Advance one snake with reversal, auto-turn, swap, and poison."""
        edible_foods = own_foods | shared_foods
        if snake.direction.is_opposite(desired_direction):
            snake = _reverse_snake(snake)
            desired_direction = snake.direction

        next_direction = self._resolve_direction(
            desired=desired_direction,
            snake=snake,
            own_foods=edible_foods,
            other_body=other_body,
        )
        if next_direction is None:
            snake = _reverse_snake(snake)
            next_direction = self._resolve_direction(
                desired=snake.direction,
                snake=snake,
                own_foods=edible_foods,
                other_body=other_body,
            )
            if next_direction is None:
                return (
                    snake,
                    own_foods,
                    opponent_foods,
                    shared_foods,
                    False,
                    False,
                    False,
                )

        new_head = snake.head.moved(next_direction)
        ate_own = new_head in own_foods
        ate_shared = (not ate_own) and (new_head in shared_foods)
        ate_edible = ate_own or ate_shared
        ate_poison = (not ate_edible) and (new_head in opponent_foods)
        new_own_foods = own_foods
        new_opponent_foods = opponent_foods
        new_shared_foods = shared_foods

        if ate_own:
            new_body = (new_head, *snake.body)
            remaining_own = own_foods - {new_head}
            slots = max(
                0,
                self.config.food_count
                - len(remaining_own)
                - len(opponent_foods)
                - len(shared_foods),
            )
            new_own_foods = self._spawn_foods(
                occupied=(
                    set(new_body)
                    | other_body
                    | opponent_foods
                    | shared_foods
                    | hazard_cells
                ),
                existing_foods=remaining_own,
                target_count=min(own_target, len(remaining_own) + slots),
            )
        elif ate_shared:
            new_body = (new_head, *snake.body)
            new_shared_foods = shared_foods - {new_head}
            slots = max(
                0,
                self.config.food_count
                - len(own_foods)
                - len(opponent_foods)
                - len(new_shared_foods),
            )
            if slots > 0:
                own_deficit = max(0, own_target - len(own_foods))
                opp_deficit = max(0, opponent_target - len(opponent_foods))
                if own_deficit >= opp_deficit and own_deficit > 0:
                    new_own_foods = self._spawn_foods(
                        occupied=(
                            set(new_body)
                            | other_body
                            | opponent_foods
                            | new_shared_foods
                            | hazard_cells
                        ),
                        existing_foods=own_foods,
                        target_count=len(own_foods) + 1,
                    )
                elif opp_deficit > 0:
                    new_opponent_foods = self._spawn_foods(
                        occupied=(
                            set(new_body)
                            | other_body
                            | own_foods
                            | new_shared_foods
                            | hazard_cells
                        ),
                        existing_foods=opponent_foods,
                        target_count=len(opponent_foods) + 1,
                    )
        elif ate_poison:
            if len(snake.body) >= 2:
                new_body = (new_head, *snake.body[:-2])
            else:
                new_body = (new_head,)
            remaining_opp = opponent_foods - {new_head}
            slots = max(
                0,
                self.config.food_count
                - len(own_foods)
                - len(remaining_opp)
                - len(shared_foods),
            )
            new_opponent_foods = self._spawn_foods(
                occupied=(
                    set(new_body)
                    | other_body
                    | own_foods
                    | shared_foods
                    | hazard_cells
                ),
                existing_foods=remaining_opp,
                target_count=min(opponent_target, len(remaining_opp) + slots),
            )
        else:
            new_body = (new_head, *snake.body[:-1])

        return (
            models.Snake(body=new_body, direction=next_direction),
            new_own_foods,
            new_opponent_foods,
            new_shared_foods,
            ate_edible,
            ate_shared,
            ate_poison,
        )

    def _choose_ai_direction(
        self,
        ai_snake: models.Snake,
        own_foods: frozenset[models.Position],
        poison_foods: frozenset[models.Position],
        other_body: set[models.Position],
    ) -> models.Direction:
        """Choose the AI snake's next direction to hunt only its own food."""
        ordered_dirs = (
            ai_snake.direction,
            *_turn_candidates(ai_snake.direction),
        )
        safe_dirs = [
            direction
            for direction in ordered_dirs
            if self._is_safe_move(direction, ai_snake, own_foods, other_body)
        ]
        if not safe_dirs:
            return ai_snake.direction

        clean_dirs = [
            direction
            for direction in safe_dirs
            if ai_snake.head.moved(direction) not in poison_foods
        ]
        preferred_dirs = clean_dirs or safe_dirs
        if not own_foods:
            optimal_dir = preferred_dirs[0]
        elif clean_dirs:
            bfs_dir = self._bfs_direction_to_food(
                ai_snake=ai_snake,
                foods=own_foods,
                poison_foods=poison_foods,
                other_body=other_body,
                ordered_dirs=ordered_dirs,
                safe_dirs=clean_dirs,
            )
            optimal_dir = (
                bfs_dir
                if bfs_dir is not None
                else min(
                    preferred_dirs,
                    key=lambda d: self._nearest_food_distance(
                        ai_snake.head.moved(d),
                        own_foods,
                    ),
                )
            )
        else:
            optimal_dir = min(
                preferred_dirs,
                key=lambda d: self._nearest_food_distance(
                    ai_snake.head.moved(d),
                    own_foods,
                ),
            )

        if self._rng.random() < self.config.ai_mistake_rate:
            alternatives = [d for d in safe_dirs if d is not optimal_dir]
            if alternatives:
                return self._rng.choice(alternatives)

        return optimal_dir

    def _bfs_direction_to_food(
        self,
        ai_snake: models.Snake,
        foods: frozenset[models.Position],
        poison_foods: frozenset[models.Position],
        other_body: set[models.Position],
        ordered_dirs: tuple[models.Direction, ...],
        safe_dirs: list[models.Direction],
    ) -> models.Direction | None:
        """Return first step of a shortest safe, poison-free path to food."""
        blocked = other_body | set(ai_snake.body[:-1]) | poison_foods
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
        own_foods: frozenset[models.Position],
        other_body: set[models.Position],
    ) -> models.Direction | None:
        """Return a safe direction, turning away from walls or snakes."""
        candidates = (desired, *_turn_candidates(desired))
        for candidate in candidates:
            if self._is_safe_move(candidate, snake, own_foods, other_body):
                return candidate
        return None

    def _is_safe_move(
        self,
        direction: models.Direction,
        snake: models.Snake,
        own_foods: frozenset[models.Position],
        other_body: set[models.Position],
    ) -> bool:
        """Return whether moving one step in `direction` avoids collisions."""
        new_head = snake.head.moved(direction)
        if not self._in_bounds(new_head) or new_head in other_body:
            return False
        ate_food = new_head in own_foods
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
        occupied: set[models.Position] | frozenset[models.Position],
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
