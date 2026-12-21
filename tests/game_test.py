"""Unit tests for game configuration and orchestration."""

import io
import random
import unittest
from unittest import mock

from snake_game import config
from snake_game import game
from snake_game import main
from snake_game import models
from snake_game import scoring


class _FakeRenderer:
    """In-memory Renderer double for testing SnakeGame.run()."""

    def __init__(self, events: list[models.InputEvent]) -> None:
        self._events = list(events)
        self.states: list[models.GameState] = []
        self.closed = False

    def render(self, state: models.GameState) -> None:
        self.states.append(state)

    def poll_input(self) -> models.InputEvent:
        if self._events:
            return self._events.pop(0)
        return models.InputEvent()

    def close(self) -> None:
        self.closed = True


class GameConfigTest(unittest.TestCase):
    """Tests for GameConfig validation."""

    def test_invalid_board_dimensions_raise(self) -> None:
        with self.assertRaises(ValueError):
            config.GameConfig(board_width=3, board_height=10)

    def test_invalid_initial_length_raises(self) -> None:
        with self.assertRaises(ValueError):
            config.GameConfig(board_width=6, initial_length=6)

    def test_non_positive_tick_rate_raises(self) -> None:
        with self.assertRaises(ValueError):
            config.GameConfig(tick_rate_hz=0)

    def test_non_positive_food_count_raises(self) -> None:
        with self.assertRaises(ValueError):
            config.GameConfig(food_count=0)

    def test_non_positive_food_evolve_seconds_raises(self) -> None:
        with self.assertRaises(ValueError):
            config.GameConfig(food_evolve_seconds=0)
        with self.assertRaises(ValueError):
            config.GameConfig(food_evolve_seconds=-1.0)

    def test_non_positive_win_score_raises(self) -> None:
        with self.assertRaises(ValueError):
            config.GameConfig(win_score=0)

    def test_negative_max_running_food_raises(self) -> None:
        with self.assertRaises(ValueError):
            config.GameConfig(max_running_food=-1)

    def test_invalid_kamikaze_config_raises(self) -> None:
        with self.assertRaises(ValueError):
            config.GameConfig(running_food_kamikaze_seconds=0)
        with self.assertRaises(ValueError):
            config.GameConfig(kamikaze_lifetime_seconds=0)
        with self.assertRaises(ValueError):
            config.GameConfig(kamikaze_freeze_seconds=-0.5)

    def test_negative_poison_slow_seconds_raises(self) -> None:
        with self.assertRaises(ValueError):
            config.GameConfig(poison_slow_seconds=-0.5)

    def test_invalid_ai_mistake_rate_raises(self) -> None:
        with self.assertRaises(ValueError):
            config.GameConfig(ai_mistake_rate=-0.1)
        with self.assertRaises(ValueError):
            config.GameConfig(ai_mistake_rate=1.1)


class SnakeGameTest(unittest.TestCase):
    """Tests for SnakeGame simulation and loop behavior."""

    def test_reset_places_snake_and_food_within_bounds(self) -> None:
        session = game.SnakeGame(
            config.GameConfig(
                board_width=5,
                board_height=5,
                initial_length=4,
                food_count=10,
            ),
            rng=random.Random(42),
        )
        state = session.state
        self.assertEqual(state.status, models.GameStatus.READY)
        self.assertEqual(len(state.snake.body), 4)
        self.assertIsNotNone(state.ai_snake)
        assert state.ai_snake is not None
        self.assertEqual(len(state.ai_snake.body), 4)
        self.assertTrue(
            set(state.snake.body).isdisjoint(set(state.ai_snake.body))
        )
        self.assertEqual(len(state.foods), 5)
        self.assertEqual(len(state.ai_foods), 5)
        self.assertEqual(state.alive_foods, frozenset())
        self.assertTrue(state.foods.isdisjoint(state.ai_foods))
        for food in state.foods | state.ai_foods:
            self.assertNotIn(food, state.snake.body)
            self.assertNotIn(food, state.ai_snake.body)
            self.assertGreaterEqual(food.x, 0)
            self.assertLess(food.x, state.board_width)
            self.assertGreaterEqual(food.y, 0)
            self.assertLess(food.y, state.board_height)
        for segment in (*state.snake.body, *state.ai_snake.body):
            self.assertGreaterEqual(segment.x, 0)
            self.assertLess(segment.x, state.board_width)
            self.assertGreaterEqual(segment.y, 0)
            self.assertLess(segment.y, state.board_height)

    def test_set_direction_queues_reversal_and_ignores_duplicates(self) -> None:
        session = game.SnakeGame(rng=random.Random(1))
        session.set_direction(models.Direction.RIGHT)
        self.assertEqual(list(session._pending_directions), [])

        session.set_direction(models.Direction.LEFT)
        self.assertEqual(
            list(session._pending_directions),
            [models.Direction.LEFT],
        )

        # Duplicate and immediate counter-reversal on queued turn are ignored.
        session.set_direction(models.Direction.LEFT)
        session.set_direction(models.Direction.RIGHT)
        self.assertEqual(
            list(session._pending_directions),
            [models.Direction.LEFT],
        )

    def test_opposite_direction_swaps_head_and_tail_and_reverses(self) -> None:
        session = game.SnakeGame(
            config.GameConfig(
                board_width=10,
                board_height=10,
                initial_length=3,
                food_count=2,
            ),
            rng=random.Random(0),
        )
        session.state = models.GameState(
            board_width=10,
            board_height=10,
            snake=models.Snake(
                body=(
                    models.Position(5, 4),
                    models.Position(4, 4),
                    models.Position(3, 4),
                ),
                direction=models.Direction.RIGHT,
            ),
            foods=frozenset({models.Position(9, 9)}),
            status=models.GameStatus.RUNNING,
        )
        session.set_direction(models.Direction.LEFT)
        state = session.step()
        self.assertEqual(state.snake.direction, models.Direction.LEFT)
        self.assertEqual(
            state.snake.body,
            (
                models.Position(2, 4),
                models.Position(3, 4),
                models.Position(4, 4),
            ),
        )

    def test_opposite_direction_on_bent_snake_exits_from_tail(self) -> None:
        session = game.SnakeGame(
            config.GameConfig(
                board_width=10,
                board_height=10,
                initial_length=4,
                food_count=2,
            ),
            rng=random.Random(0),
        )
        session.state = models.GameState(
            board_width=10,
            board_height=10,
            snake=models.Snake(
                body=(
                    models.Position(4, 3),
                    models.Position(4, 4),
                    models.Position(3, 4),
                    models.Position(2, 4),
                ),
                direction=models.Direction.UP,
            ),
            foods=frozenset({models.Position(9, 9)}),
            status=models.GameStatus.RUNNING,
        )
        session.set_direction(models.Direction.DOWN)
        state = session.step()
        self.assertEqual(state.snake.direction, models.Direction.LEFT)
        self.assertEqual(state.snake.head, models.Position(1, 4))
        self.assertEqual(len(state.snake.body), 4)

    def test_slowed_player_preserves_turns_across_skipped_ticks(self) -> None:
        session = game.SnakeGame(
            config.GameConfig(
                board_width=10,
                board_height=10,
                initial_length=3,
                food_count=2,
            ),
            rng=random.Random(0),
        )
        session.state = models.GameState(
            board_width=10,
            board_height=10,
            snake=models.Snake(
                body=(
                    models.Position(4, 4),
                    models.Position(3, 4),
                    models.Position(2, 4),
                ),
                direction=models.Direction.RIGHT,
            ),
            foods=frozenset({models.Position(9, 9)}),
            player_slow_remaining=4.0,
            player_skip_next_tick=True,
            status=models.GameStatus.RUNNING,
        )
        session.set_direction(models.Direction.UP)
        session.set_direction(models.Direction.LEFT)

        # Tick 1 is skipped: snake holds position and keeps both queued turns.
        state = session.step(dt=0.2)
        self.assertEqual(state.snake.head, models.Position(4, 4))
        self.assertEqual(
            list(session._pending_directions),
            [models.Direction.UP, models.Direction.LEFT],
        )

        # Tick 2 moves UP.
        state = session.step(dt=0.2)
        self.assertEqual(state.snake.direction, models.Direction.UP)
        self.assertEqual(state.snake.head, models.Position(4, 3))

        # Tick 3 is skipped: remaining LEFT turn is still preserved.
        state = session.step(dt=0.2)
        self.assertEqual(state.snake.head, models.Position(4, 3))

        # Tick 4 moves LEFT.
        state = session.step(dt=0.2)
        self.assertEqual(state.snake.direction, models.Direction.LEFT)
        self.assertEqual(state.snake.head, models.Position(3, 3))

    def test_step_moves_snake_and_starts_running(self) -> None:
        session = game.SnakeGame(
            config.GameConfig(
                board_width=10,
                board_height=10,
                initial_length=3,
            ),
            rng=random.Random(1),
        )
        start_head = session.state.snake.head
        state = session.step()
        self.assertEqual(state.status, models.GameStatus.RUNNING)
        self.assertEqual(
            state.snake.head,
            start_head.moved(models.Direction.RIGHT),
        )
        self.assertEqual(len(state.snake.body), 3)

    def test_step_eating_food_grows_snake_and_increments_score(self) -> None:
        session = game.SnakeGame(
            config.GameConfig(
                board_width=8,
                board_height=8,
                initial_length=3,
                food_count=10,
            ),
            rng=random.Random(0),
        )
        next_cell = session.state.snake.head.moved(models.Direction.RIGHT)
        other_foods = frozenset(
            models.Position(x=x, y=0) for x in range(8)
        ) | frozenset({models.Position(x=0, y=1)})
        starting_foods = other_foods | frozenset({next_cell})
        self.assertEqual(len(starting_foods), 10)
        session.state = models.GameState(
            board_width=8,
            board_height=8,
            snake=session.state.snake,
            foods=starting_foods,
            score=0,
            status=models.GameStatus.RUNNING,
        )
        state = session.step()
        self.assertEqual(state.score, 12)
        self.assertEqual(state.player_score.food_eaten, 1)
        self.assertEqual(state.player_score.food_points, 10)
        self.assertEqual(state.player_score.length_bonus, 2)
        self.assertEqual(len(state.snake.body), 4)
        self.assertEqual(state.snake.head, next_cell)
        self.assertEqual(len(state.foods), 10)
        self.assertTrue(other_foods.issubset(state.foods))
        self.assertFalse(any(food in state.snake.body for food in state.foods))

    def test_step_wall_collision_turns_and_continues(self) -> None:
        session = game.SnakeGame(
            config.GameConfig(board_width=4, board_height=4, initial_length=2),
            rng=random.Random(0),
        )
        session.state = models.GameState(
            board_width=4,
            board_height=4,
            snake=models.Snake(
                body=(models.Position(3, 1), models.Position(2, 1)),
                direction=models.Direction.RIGHT,
            ),
            foods=frozenset({models.Position(0, 0)}),
            score=0,
            status=models.GameStatus.RUNNING,
        )
        state = session.step()
        self.assertEqual(state.status, models.GameStatus.RUNNING)
        self.assertEqual(state.snake.direction, models.Direction.DOWN)
        self.assertEqual(state.snake.head, models.Position(3, 2))
        self.assertEqual(state.score, 0)

    def test_step_corner_wall_collision_picks_open_direction(self) -> None:
        session = game.SnakeGame(
            config.GameConfig(board_width=4, board_height=4, initial_length=2),
            rng=random.Random(0),
        )
        session.state = models.GameState(
            board_width=4,
            board_height=4,
            snake=models.Snake(
                body=(models.Position(3, 3), models.Position(2, 3)),
                direction=models.Direction.RIGHT,
            ),
            foods=frozenset({models.Position(0, 0)}),
            score=0,
            status=models.GameStatus.RUNNING,
        )
        state = session.step()
        self.assertEqual(state.status, models.GameStatus.RUNNING)
        self.assertEqual(state.snake.direction, models.Direction.UP)
        self.assertEqual(state.snake.head, models.Position(3, 2))

    def test_step_allows_moving_into_vacating_tail(self) -> None:
        session = game.SnakeGame(
            config.GameConfig(board_width=5, board_height=5, initial_length=4),
            rng=random.Random(0),
        )
        session.state = models.GameState(
            board_width=5,
            board_height=5,
            snake=models.Snake(
                body=(
                    models.Position(2, 2),
                    models.Position(3, 2),
                    models.Position(3, 3),
                    models.Position(2, 3),
                ),
                direction=models.Direction.LEFT,
            ),
            foods=frozenset({models.Position(0, 0)}),
            score=0,
            status=models.GameStatus.RUNNING,
        )
        session.set_direction(models.Direction.DOWN)
        state = session.step()
        self.assertEqual(state.status, models.GameStatus.RUNNING)
        self.assertEqual(state.snake.head, models.Position(2, 3))

    def test_step_self_collision_turns_and_continues(self) -> None:
        session = game.SnakeGame(
            config.GameConfig(board_width=6, board_height=6, initial_length=5),
            rng=random.Random(0),
        )
        session.state = models.GameState(
            board_width=6,
            board_height=6,
            snake=models.Snake(
                body=(
                    models.Position(2, 2),
                    models.Position(3, 2),
                    models.Position(3, 3),
                    models.Position(2, 3),
                    models.Position(1, 3),
                ),
                direction=models.Direction.LEFT,
            ),
            foods=frozenset({models.Position(0, 0)}),
            score=0,
            status=models.GameStatus.RUNNING,
        )
        session.set_direction(models.Direction.DOWN)
        state = session.step()
        self.assertEqual(state.status, models.GameStatus.RUNNING)
        self.assertEqual(state.snake.direction, models.Direction.LEFT)
        self.assertEqual(state.snake.head, models.Position(1, 2))

    def test_step_trapped_snake_swaps_head_and_tail_and_continues(self) -> None:
        session = game.SnakeGame(
            config.GameConfig(board_width=5, board_height=5, initial_length=3),
            rng=random.Random(0),
        )
        body = (
            models.Position(0, 0),
            models.Position(1, 0),
            models.Position(2, 0),
            models.Position(2, 1),
            models.Position(1, 1),
            models.Position(0, 1),
            models.Position(0, 2),
            models.Position(1, 2),
            models.Position(2, 2),
        )
        session.state = models.GameState(
            board_width=5,
            board_height=5,
            snake=models.Snake(body=body, direction=models.Direction.LEFT),
            foods=frozenset({models.Position(4, 4)}),
            score=1,
            status=models.GameStatus.RUNNING,
        )
        state = session.step()
        self.assertEqual(state.status, models.GameStatus.RUNNING)
        self.assertEqual(state.snake.direction, models.Direction.RIGHT)
        self.assertEqual(state.snake.head, models.Position(3, 2))
        self.assertEqual(state.snake.body[-1], models.Position(1, 0))
        self.assertEqual(len(state.snake.body), len(body))

    def test_step_swapped_tail_at_wall_auto_turns(self) -> None:
        session = game.SnakeGame(
            config.GameConfig(board_width=5, board_height=5, initial_length=3),
            rng=random.Random(0),
        )
        body = (
            models.Position(0, 0),
            models.Position(1, 0),
            models.Position(2, 0),
            models.Position(2, 1),
            models.Position(1, 1),
            models.Position(0, 1),
            models.Position(0, 2),
            models.Position(1, 2),
            models.Position(2, 2),
            models.Position(3, 2),
            models.Position(4, 2),
        )
        session.state = models.GameState(
            board_width=5,
            board_height=5,
            snake=models.Snake(body=body, direction=models.Direction.UP),
            foods=frozenset({models.Position(4, 4)}),
            score=0,
            status=models.GameStatus.RUNNING,
        )
        state = session.step()
        self.assertEqual(state.status, models.GameStatus.RUNNING)
        self.assertEqual(state.snake.direction, models.Direction.DOWN)
        self.assertEqual(state.snake.head, models.Position(4, 3))
        self.assertEqual(len(state.snake.body), len(body))

    def test_step_both_ends_trapped_swaps_and_stays_alive(self) -> None:
        session = game.SnakeGame(
            config.GameConfig(board_width=4, board_height=4, initial_length=3),
            rng=random.Random(0),
        )
        body = (
            models.Position(0, 0),
            models.Position(1, 0),
            models.Position(2, 0),
            models.Position(3, 0),
            models.Position(3, 1),
            models.Position(2, 1),
            models.Position(1, 1),
            models.Position(0, 1),
            models.Position(0, 2),
            models.Position(0, 3),
            models.Position(1, 3),
            models.Position(1, 2),
            models.Position(2, 2),
            models.Position(3, 2),
            models.Position(3, 3),
            models.Position(2, 3),
        )
        session.state = models.GameState(
            board_width=4,
            board_height=4,
            snake=models.Snake(body=body, direction=models.Direction.LEFT),
            foods=frozenset(),
            score=10,
            status=models.GameStatus.RUNNING,
        )
        state = session.step()
        self.assertEqual(state.status, models.GameStatus.RUNNING)
        self.assertEqual(state.snake.head, models.Position(2, 3))
        self.assertEqual(state.snake.direction, models.Direction.LEFT)
        self.assertEqual(state.snake.body, tuple(reversed(body)))

    def test_immortal_turn_can_eat_food(self) -> None:
        session = game.SnakeGame(
            config.GameConfig(
                board_width=4,
                board_height=4,
                initial_length=2,
                food_count=1,
            ),
            rng=random.Random(0),
        )
        session.state = models.GameState(
            board_width=4,
            board_height=4,
            snake=models.Snake(
                body=(models.Position(3, 1), models.Position(2, 1)),
                direction=models.Direction.RIGHT,
            ),
            foods=frozenset({models.Position(3, 2)}),
            score=0,
            status=models.GameStatus.RUNNING,
        )
        state = session.step()
        self.assertEqual(state.status, models.GameStatus.RUNNING)
        self.assertEqual(state.snake.direction, models.Direction.DOWN)
        self.assertEqual(state.snake.head, models.Position(3, 2))
        self.assertEqual(state.score, 12)
        self.assertEqual(state.player_score.food_eaten, 1)
        self.assertEqual(len(state.snake.body), 3)
        self.assertEqual(len(state.foods), 1)

    def test_player_reaching_win_score_ends_game(self) -> None:
        session = game.SnakeGame(
            config.GameConfig(
                board_width=10,
                board_height=10,
                initial_length=2,
                food_count=2,
                win_score=1000,
            ),
            rng=random.Random(0),
        )
        prior_score = scoring.SnakeScore(
            food_eaten=99,
            food_points=990,
            total=990,
        )
        target = models.Position(4, 2)
        session.state = models.GameState(
            board_width=10,
            board_height=10,
            snake=models.Snake(
                body=(models.Position(3, 2), models.Position(2, 2)),
                direction=models.Direction.RIGHT,
            ),
            ai_snake=models.Snake(
                body=(models.Position(7, 7), models.Position(8, 7)),
                direction=models.Direction.LEFT,
            ),
            foods=frozenset({target}),
            ai_foods=frozenset({models.Position(0, 9)}),
            score=prior_score.total,
            player_score=prior_score,
            status=models.GameStatus.RUNNING,
        )
        state = session.step()
        self.assertEqual(state.status, models.GameStatus.WON)
        self.assertGreaterEqual(state.score, 1000)
        # Subsequent ticks remain frozen once the game is won.
        self.assertEqual(session.step(), state)

    def test_ai_reaching_win_score_ends_game(self) -> None:
        session = game.SnakeGame(
            config.GameConfig(
                board_width=10,
                board_height=10,
                initial_length=2,
                food_count=2,
                win_score=1000,
                ai_mistake_rate=0.0,
            ),
            rng=random.Random(0),
        )
        ai_prior = scoring.SnakeScore(
            food_eaten=99,
            food_points=990,
            total=990,
        )
        ai_target = models.Position(5, 7)
        session.state = models.GameState(
            board_width=10,
            board_height=10,
            snake=models.Snake(
                body=(models.Position(1, 1), models.Position(0, 1)),
                direction=models.Direction.RIGHT,
            ),
            ai_snake=models.Snake(
                body=(models.Position(6, 7), models.Position(7, 7)),
                direction=models.Direction.LEFT,
            ),
            foods=frozenset({models.Position(9, 0)}),
            ai_foods=frozenset({ai_target}),
            ai_score=ai_prior.total,
            ai_score_details=ai_prior,
            status=models.GameStatus.RUNNING,
        )
        state = session.step()
        self.assertEqual(state.status, models.GameStatus.WON)
        self.assertGreaterEqual(state.ai_score, 1000)

    def test_filling_board_sets_won(self) -> None:
        body = tuple(
            models.Position(x=x, y=y)
            for y in range(4)
            for x in range(4)
            if not (x == 3 and y == 3)
        )
        session = game.SnakeGame(
            config.GameConfig(board_width=4, board_height=4, initial_length=2),
            rng=random.Random(0),
        )
        session.state = models.GameState(
            board_width=4,
            board_height=4,
            snake=models.Snake(
                body=tuple(reversed(body)),
                direction=models.Direction.RIGHT,
            ),
            foods=frozenset({models.Position(x=3, y=3)}),
            score=10,
            status=models.GameStatus.RUNNING,
        )
        state = session.step()
        self.assertEqual(state.status, models.GameStatus.WON)
        self.assertEqual(state.foods, frozenset())
        self.assertEqual(state.player_score.food_eaten, 1)
        self.assertEqual(state.score, 38)

    def test_toggle_pause_freezes_step(self) -> None:
        session = game.SnakeGame(rng=random.Random(0))
        running = session.step()
        self.assertEqual(running.status, models.GameStatus.RUNNING)

        session.toggle_pause()
        self.assertEqual(session.state.status, models.GameStatus.PAUSED)
        frozen = session.step()
        self.assertEqual(frozen, session.state)

        session.toggle_pause()
        self.assertEqual(session.state.status, models.GameStatus.RUNNING)

    def test_run_handles_events_and_closes_renderer(self) -> None:
        session = game.SnakeGame(
            config.GameConfig(
                board_width=10,
                board_height=10,
                tick_rate_hz=1000.0,
            ),
            rng=random.Random(0),
        )
        fake_ui = _FakeRenderer(
            events=[
                models.InputEvent(direction=models.Direction.UP),
                models.InputEvent(pause_toggled=True),
                models.InputEvent(restart_requested=True),
                models.InputEvent(quit_requested=True),
            ]
        )
        session.run(fake_ui, max_ticks=10)
        self.assertTrue(fake_ui.closed)
        self.assertGreaterEqual(len(fake_ui.states), 4)

    def test_ai_snake_hunts_food_and_scores(self) -> None:
        session = game.SnakeGame(
            config.GameConfig(
                board_width=8,
                board_height=8,
                initial_length=2,
                food_count=2,
                ai_mistake_rate=0.0,
            ),
            rng=random.Random(0),
        )
        session.state = models.GameState(
            board_width=8,
            board_height=8,
            snake=models.Snake(
                body=(models.Position(0, 0), models.Position(0, 1)),
                direction=models.Direction.RIGHT,
            ),
            ai_snake=models.Snake(
                body=(models.Position(4, 4), models.Position(5, 4)),
                direction=models.Direction.LEFT,
            ),
            foods=frozenset({models.Position(7, 7)}),
            ai_foods=frozenset({models.Position(4, 6)}),
            score=0,
            ai_score=0,
            status=models.GameStatus.RUNNING,
        )
        state = session.step()
        assert state.ai_snake is not None
        self.assertEqual(state.ai_snake.head, models.Position(4, 5))
        state = session.step()
        assert state.ai_snake is not None
        self.assertEqual(state.ai_snake.head, models.Position(4, 6))
        self.assertEqual(state.ai_score, 12)
        self.assertEqual(state.ai_score_details.food_eaten, 1)
        self.assertEqual(state.ai_score_details.food_points, 10)
        self.assertEqual(state.ai_score_details.length_bonus, 2)
        self.assertEqual(len(state.ai_snake.body), 3)
        self.assertEqual(len(state.ai_foods), 1)

    def test_ai_snake_avoids_player_poison_food(self) -> None:
        session = game.SnakeGame(
            config.GameConfig(
                board_width=8,
                board_height=8,
                initial_length=2,
                food_count=2,
                ai_mistake_rate=0.0,
            ),
            rng=random.Random(0),
        )
        poison = models.Position(3, 4)
        session.state = models.GameState(
            board_width=8,
            board_height=8,
            snake=models.Snake(
                body=(models.Position(0, 0), models.Position(0, 1)),
                direction=models.Direction.RIGHT,
            ),
            ai_snake=models.Snake(
                body=(models.Position(4, 4), models.Position(5, 4)),
                direction=models.Direction.LEFT,
            ),
            foods=frozenset({poison}),
            ai_foods=frozenset({models.Position(2, 4)}),
            status=models.GameStatus.RUNNING,
        )
        state = session.step()
        assert state.ai_snake is not None
        self.assertNotEqual(state.ai_snake.head, poison)
        self.assertEqual(state.ai_slow_remaining, 0.0)
        self.assertEqual(state.ai_score_details.poison_eaten, 0)

    def test_player_eating_opponent_food_is_poisoned_and_slowed(self) -> None:
        cfg = config.GameConfig(
            board_width=10,
            board_height=10,
            initial_length=3,
            tick_rate_hz=2.0,
            food_count=2,
            poison_slow_seconds=5.0,
        )
        session = game.SnakeGame(cfg, rng=random.Random(0))
        player_score = scoring.SnakeScore(
            food_eaten=2,
            streak=2,
            max_streak=2,
            ticks_since_food=0,
            food_points=20,
            streak_points=5,
            length_bonus=4,
            total=29,
        )
        poison = models.Position(4, 2)
        session.state = models.GameState(
            board_width=10,
            board_height=10,
            snake=models.Snake(
                body=(
                    models.Position(3, 2),
                    models.Position(2, 2),
                    models.Position(1, 2),
                    models.Position(0, 2),
                    models.Position(0, 3),
                ),
                direction=models.Direction.RIGHT,
            ),
            ai_snake=models.Snake(
                body=(models.Position(8, 8), models.Position(9, 8)),
                direction=models.Direction.LEFT,
            ),
            foods=frozenset({models.Position(0, 0)}),
            ai_foods=frozenset({poison}),
            score=player_score.total,
            player_score=player_score,
            status=models.GameStatus.RUNNING,
        )

        # Tick 0: player eats AI's food -> shrinks, loses score, slowed 5s.
        state = session.step(dt=0.5)
        self.assertEqual(state.snake.head, poison)
        self.assertEqual(len(state.snake.body), 4)
        self.assertEqual(state.player_score.poison_eaten, 1)
        self.assertEqual(state.player_score.streak, 0)
        self.assertEqual(state.score, 17)
        self.assertEqual(state.player_slow_remaining, 5.0)
        self.assertTrue(state.player_skip_next_tick)
        self.assertEqual(len(state.ai_foods), 1)

        # Over 5.0s (10 ticks at dt=0.5s), slowed player moves only 5 times.
        moves = 0
        prev_head = state.snake.head
        for _ in range(10):
            state = session.step(dt=0.5)
            if state.snake.head != prev_head:
                moves += 1
                prev_head = state.snake.head
        self.assertEqual(moves, 5)
        self.assertEqual(state.player_slow_remaining, 0.0)

        # After slowdown ends, player moves every tick again.
        state = session.step(dt=0.5)
        self.assertNotEqual(state.snake.head, prev_head)

    def test_eating_own_food_clears_slowdown_for_both_snakes(self) -> None:
        session = game.SnakeGame(
            config.GameConfig(
                board_width=10,
                board_height=10,
                initial_length=2,
                food_count=2,
                ai_mistake_rate=0.0,
            ),
            rng=random.Random(0),
        )
        session.state = models.GameState(
            board_width=10,
            board_height=10,
            snake=models.Snake(
                body=(models.Position(2, 2), models.Position(1, 2)),
                direction=models.Direction.RIGHT,
            ),
            ai_snake=models.Snake(
                body=(models.Position(6, 6), models.Position(7, 6)),
                direction=models.Direction.LEFT,
            ),
            foods=frozenset({models.Position(3, 2)}),
            ai_foods=frozenset({models.Position(5, 6)}),
            player_slow_remaining=4.0,
            player_skip_next_tick=False,
            ai_slow_remaining=3.5,
            ai_skip_next_tick=False,
            status=models.GameStatus.RUNNING,
        )
        state = session.step(dt=0.125)
        self.assertEqual(state.player_slow_remaining, 0.0)
        self.assertFalse(state.player_skip_next_tick)
        self.assertEqual(state.ai_slow_remaining, 0.0)
        self.assertFalse(state.ai_skip_next_tick)

        # Next tick moves immediately at full speed for both snakes.
        prev_player = state.snake.head
        assert state.ai_snake is not None
        prev_ai = state.ai_snake.head
        state = session.step(dt=0.125)
        assert state.ai_snake is not None
        self.assertNotEqual(state.snake.head, prev_player)
        self.assertNotEqual(state.ai_snake.head, prev_ai)

    def test_static_food_evolves_into_running_food_after_15_seconds(
        self,
    ) -> None:
        session = game.SnakeGame(
            config.GameConfig(
                board_width=10,
                board_height=10,
                initial_length=2,
                food_count=2,
                food_evolve_seconds=15.0,
            ),
            rng=random.Random(0),
        )
        p_food = models.Position(8, 8)
        ai_food = models.Position(8, 1)
        session.state = models.GameState(
            board_width=10,
            board_height=10,
            snake=models.Snake(
                body=(models.Position(2, 5), models.Position(1, 5)),
                direction=models.Direction.RIGHT,
            ),
            foods=frozenset({p_food}),
            ai_foods=frozenset({ai_food}),
            alive_foods=frozenset(),
            food_ages=((ai_food, 0.0), (p_food, 0.0)),
            food_move_tick=True,
            status=models.GameStatus.RUNNING,
        )
        # After 14.0s, both foods remain static.
        state = session.step(dt=14.0)
        self.assertEqual(state.foods, frozenset({p_food}))
        self.assertEqual(state.ai_foods, frozenset({ai_food}))
        self.assertEqual(state.alive_foods, frozenset())

        # After 1.0s more (total 15.0s), both evolve into shared running food.
        state = session.step(dt=1.0)
        self.assertEqual(state.foods, frozenset())
        self.assertEqual(state.ai_foods, frozenset())
        self.assertEqual(state.alive_foods, frozenset({p_food, ai_food}))

    def test_running_food_capped_at_five_and_excess_removed(self) -> None:
        session = game.SnakeGame(
            config.GameConfig(
                board_width=10,
                board_height=10,
                initial_length=2,
                food_count=8,
                food_evolve_seconds=15.0,
                max_running_food=5,
            ),
            rng=random.Random(0),
        )
        player_foods = frozenset(models.Position(x=x, y=0) for x in range(4))
        ai_foods = frozenset(models.Position(x=x, y=9) for x in range(3))
        all_static = player_foods | ai_foods
        session.state = models.GameState(
            board_width=10,
            board_height=10,
            snake=models.Snake(
                body=(models.Position(4, 5), models.Position(3, 5)),
                direction=models.Direction.RIGHT,
            ),
            foods=player_foods,
            ai_foods=ai_foods,
            alive_foods=frozenset(),
            food_ages=tuple((p, 0.0) for p in all_static),
            food_move_tick=False,
            status=models.GameStatus.RUNNING,
        )
        state = session.step(dt=15.0)
        self.assertEqual(len(state.alive_foods), 5)
        self.assertEqual(state.foods, frozenset())
        self.assertEqual(state.ai_foods, frozenset())
        self.assertTrue(state.alive_foods.issubset(all_static))

    def test_running_food_becomes_kamikaze_after_30_seconds(self) -> None:
        session = game.SnakeGame(
            config.GameConfig(
                board_width=10,
                board_height=10,
                initial_length=2,
                food_count=2,
                running_food_kamikaze_seconds=30.0,
            ),
            rng=random.Random(0),
        )
        runner = models.Position(8, 5)
        session.state = models.GameState(
            board_width=10,
            board_height=10,
            snake=models.Snake(
                body=(models.Position(1, 5), models.Position(0, 5)),
                direction=models.Direction.RIGHT,
            ),
            alive_foods=frozenset({runner}),
            alive_food_ages=((runner, 0.0),),
            food_move_tick=False,
            status=models.GameStatus.RUNNING,
        )
        # At 29.0s, still running food.
        state = session.step(dt=29.0)
        self.assertEqual(state.alive_foods, frozenset({runner}))
        self.assertEqual(state.kamikaze_foods, frozenset())

        # At 30.0s, mutates to kamikaze and attacks toward snake head at (3, 5).
        state = session.step(dt=1.0)
        self.assertEqual(state.alive_foods, frozenset())
        self.assertEqual(
            state.kamikaze_foods,
            frozenset({models.Position(7, 5)}),
        )

    def test_kamikaze_hits_head_halves_score_and_freezes_3_seconds(
        self,
    ) -> None:
        session = game.SnakeGame(
            config.GameConfig(
                board_width=10,
                board_height=10,
                initial_length=2,
                food_count=2,
                kamikaze_freeze_seconds=3.0,
            ),
            rng=random.Random(0),
        )
        prior_score = scoring.SnakeScore(
            food_eaten=2,
            running_food_eaten=2,
            food_points=200,
            total=200,
        )
        session.state = models.GameState(
            board_width=10,
            board_height=10,
            snake=models.Snake(
                body=(models.Position(3, 5), models.Position(2, 5)),
                direction=models.Direction.RIGHT,
            ),
            kamikaze_foods=frozenset({models.Position(5, 5)}),
            kamikaze_ages=((models.Position(5, 5), 0.0),),
            score=200,
            player_score=prior_score,
            status=models.GameStatus.RUNNING,
        )
        # Snake moves to (4, 5), kamikaze at (5, 5) attacks head at (4, 5).
        state = session.step(dt=0.5)
        self.assertEqual(state.snake.head, models.Position(4, 5))
        self.assertEqual(state.kamikaze_foods, frozenset())
        self.assertEqual(state.score, 100)
        self.assertEqual(state.player_score.kamikaze_hits, 1)
        self.assertEqual(state.player_freeze_remaining, 3.0)

        # Frozen for 3.0s: snake cannot move while freeze timer counts down.
        state = session.step(dt=1.5)
        self.assertEqual(state.snake.head, models.Position(4, 5))
        self.assertEqual(state.player_freeze_remaining, 1.5)
        state = session.step(dt=1.5)
        self.assertEqual(state.snake.head, models.Position(4, 5))
        self.assertEqual(state.player_freeze_remaining, 0.0)

        # Unfrozen on next tick: snake resumes moving.
        state = session.step(dt=0.5)
        self.assertEqual(state.snake.head, models.Position(5, 5))

    def test_kamikaze_removed_when_lifetime_expires(self) -> None:
        session = game.SnakeGame(
            config.GameConfig(
                board_width=10,
                board_height=10,
                initial_length=2,
                food_count=2,
                kamikaze_lifetime_seconds=15.0,
            ),
            rng=random.Random(0),
        )
        kamikaze = models.Position(9, 9)
        session.state = models.GameState(
            board_width=10,
            board_height=10,
            snake=models.Snake(
                body=(models.Position(1, 0), models.Position(0, 0)),
                direction=models.Direction.RIGHT,
            ),
            kamikaze_foods=frozenset({kamikaze}),
            kamikaze_ages=((kamikaze, 0.0),),
            status=models.GameStatus.RUNNING,
        )
        state = session.step(dt=15.0)
        self.assertEqual(state.kamikaze_foods, frozenset())
        self.assertEqual(state.player_freeze_remaining, 0.0)

    def test_alive_food_escapes_away_from_hunting_snake(self) -> None:
        session = game.SnakeGame(
            config.GameConfig(
                board_width=10,
                board_height=10,
                initial_length=2,
                food_count=2,
            ),
            rng=random.Random(0),
        )
        alive_food = models.Position(5, 5)
        session.state = models.GameState(
            board_width=10,
            board_height=10,
            snake=models.Snake(
                body=(models.Position(3, 5), models.Position(2, 5)),
                direction=models.Direction.RIGHT,
            ),
            foods=frozenset(),
            alive_foods=frozenset({alive_food}),
            food_move_tick=True,
            status=models.GameStatus.RUNNING,
        )
        state = session.step()
        # Snake moves to (4, 5); alive food escapes to distance 2 at (5, 4)
        # (highest wall margin among distance-2 cells).
        self.assertEqual(state.snake.head, models.Position(4, 5))
        self.assertEqual(state.foods, frozenset())
        self.assertEqual(state.alive_foods, frozenset({models.Position(5, 4)}))
        self.assertFalse(state.food_move_tick)

    def test_alive_food_is_shared_and_edible_by_both_snakes(self) -> None:
        session = game.SnakeGame(
            config.GameConfig(
                board_width=10,
                board_height=10,
                initial_length=2,
                food_count=4,
                ai_mistake_rate=0.0,
            ),
            rng=random.Random(0),
        )
        p_target = models.Position(4, 2)
        ai_target = models.Position(5, 7)
        session.state = models.GameState(
            board_width=10,
            board_height=10,
            snake=models.Snake(
                body=(models.Position(3, 2), models.Position(2, 2)),
                direction=models.Direction.RIGHT,
            ),
            ai_snake=models.Snake(
                body=(models.Position(6, 7), models.Position(7, 7)),
                direction=models.Direction.LEFT,
            ),
            foods=frozenset({models.Position(0, 0)}),
            ai_foods=frozenset({models.Position(9, 9)}),
            alive_foods=frozenset({p_target, ai_target}),
            food_move_tick=False,
            status=models.GameStatus.RUNNING,
        )
        state = session.step()
        assert state.ai_snake is not None
        self.assertEqual(state.snake.head, p_target)
        self.assertEqual(state.ai_snake.head, ai_target)
        self.assertEqual(state.player_score.food_eaten, 1)
        self.assertEqual(state.player_score.running_food_eaten, 1)
        self.assertEqual(state.player_score.poison_eaten, 0)
        self.assertEqual(state.ai_score_details.food_eaten, 1)
        self.assertEqual(state.ai_score_details.running_food_eaten, 1)
        self.assertEqual(state.ai_score_details.poison_eaten, 0)
        self.assertEqual(state.score, 102)
        self.assertEqual(state.ai_score, 102)
        self.assertEqual(state.player_slow_remaining, 0.0)
        self.assertEqual(state.ai_slow_remaining, 0.0)
        # Eaten running foods are replaced by fresh static foods (total 4).
        self.assertEqual(state.alive_foods, frozenset())
        self.assertEqual(len(state.foods) + len(state.ai_foods), 4)
        self.assertTrue(state.foods.isdisjoint(state.ai_foods))

    def test_poison_keeps_single_segment_snake_alive(self) -> None:
        session = game.SnakeGame(
            config.GameConfig(
                board_width=6,
                board_height=6,
                initial_length=1,
                food_count=2,
            ),
            rng=random.Random(0),
        )
        poison = models.Position(2, 1)
        session.state = models.GameState(
            board_width=6,
            board_height=6,
            snake=models.Snake(
                body=(models.Position(1, 1),),
                direction=models.Direction.RIGHT,
            ),
            ai_snake=models.Snake(
                body=(models.Position(5, 5),),
                direction=models.Direction.LEFT,
            ),
            foods=frozenset({models.Position(0, 0)}),
            ai_foods=frozenset({poison}),
            status=models.GameStatus.RUNNING,
        )
        state = session.step()
        self.assertEqual(len(state.snake.body), 1)
        self.assertEqual(state.snake.head, poison)
        self.assertEqual(state.player_slow_remaining, 5.0)

    def test_ai_snake_makes_mistakes_when_enabled(self) -> None:
        session = game.SnakeGame(
            config.GameConfig(
                board_width=8,
                board_height=8,
                initial_length=2,
                food_count=2,
                ai_mistake_rate=1.0,
            ),
            rng=random.Random(0),
        )
        session.state = models.GameState(
            board_width=8,
            board_height=8,
            snake=models.Snake(
                body=(models.Position(0, 0), models.Position(0, 1)),
                direction=models.Direction.RIGHT,
            ),
            ai_snake=models.Snake(
                body=(models.Position(4, 4), models.Position(5, 4)),
                direction=models.Direction.LEFT,
            ),
            foods=frozenset({models.Position(7, 7)}),
            ai_foods=frozenset({models.Position(4, 5)}),
            status=models.GameStatus.RUNNING,
        )
        state = session.step()
        assert state.ai_snake is not None
        # Optimal move is DOWN directly onto (4, 5); mistake turns elsewhere.
        self.assertNotEqual(state.ai_snake.head, models.Position(4, 5))
        self.assertEqual(state.ai_score_details.food_eaten, 0)

    def test_ai_snake_routes_around_player_snake(self) -> None:
        session = game.SnakeGame(
            config.GameConfig(
                board_width=8,
                board_height=8,
                initial_length=3,
                food_count=1,
            ),
            rng=random.Random(0),
        )
        session.state = models.GameState(
            board_width=8,
            board_height=8,
            snake=models.Snake(
                body=(
                    models.Position(3, 4),
                    models.Position(3, 3),
                    models.Position(3, 2),
                ),
                direction=models.Direction.UP,
            ),
            ai_snake=models.Snake(
                body=(models.Position(4, 4), models.Position(5, 4)),
                direction=models.Direction.LEFT,
            ),
            foods=frozenset({models.Position(7, 7)}),
            ai_foods=frozenset({models.Position(2, 4)}),
            status=models.GameStatus.RUNNING,
        )
        state = session.step()
        assert state.ai_snake is not None
        self.assertTrue(
            set(state.snake.body).isdisjoint(set(state.ai_snake.body))
        )
        self.assertNotEqual(state.ai_snake.head, models.Position(3, 4))

    def test_ai_snake_swaps_head_and_tail_when_trapped(self) -> None:
        session = game.SnakeGame(
            config.GameConfig(
                board_width=5,
                board_height=5,
                initial_length=3,
                food_count=1,
            ),
            rng=random.Random(0),
        )
        ai_body = (
            models.Position(0, 0),
            models.Position(1, 0),
            models.Position(2, 0),
            models.Position(2, 1),
            models.Position(1, 1),
            models.Position(0, 1),
            models.Position(0, 2),
            models.Position(1, 2),
            models.Position(2, 2),
        )
        session.state = models.GameState(
            board_width=5,
            board_height=5,
            snake=models.Snake(
                body=(models.Position(4, 0), models.Position(4, 1)),
                direction=models.Direction.DOWN,
            ),
            ai_snake=models.Snake(
                body=ai_body,
                direction=models.Direction.LEFT,
            ),
            foods=frozenset({models.Position(4, 4)}),
            status=models.GameStatus.RUNNING,
        )
        state = session.step()
        assert state.ai_snake is not None
        self.assertEqual(state.status, models.GameStatus.RUNNING)
        self.assertEqual(state.ai_snake.head, models.Position(3, 2))
        self.assertEqual(state.ai_snake.direction, models.Direction.RIGHT)
        self.assertEqual(len(state.ai_snake.body), len(ai_body))

    def test_cli_ascii_preview_returns_zero(self) -> None:
        buf = io.StringIO()
        with mock.patch("sys.stdout", buf):
            code = main.main(
                [
                    "--width",
                    "8",
                    "--height",
                    "6",
                    "--seed",
                    "7",
                    "--ascii-preview",
                ]
            )
        self.assertEqual(code, 0)
        output = buf.getvalue()
        self.assertIn("+", output)
        self.assertIn("*", output)
        self.assertIn(">", output)

    def test_cli_invalid_config_returns_two(self) -> None:
        err = io.StringIO()
        with mock.patch("sys.stderr", err):
            code = main.main(["--width", "2"])
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
