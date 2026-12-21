"""Unit tests for ASCII rendering."""

import unittest

from snake_game import models
from snake_game import renderer


class FormatBoardTest(unittest.TestCase):
    """Tests for pure ASCII board formatting."""

    def test_renders_pure_ascii_with_expected_symbols(self) -> None:
        state = models.GameState(
            board_width=5,
            board_height=4,
            snake=models.Snake(
                body=(
                    models.Position(x=3, y=1),
                    models.Position(x=2, y=1),
                    models.Position(x=1, y=1),
                ),
                direction=models.Direction.RIGHT,
            ),
            foods=frozenset(
                {models.Position(x=4, y=2), models.Position(x=0, y=0)}
            ),
            score=2,
            status=models.GameStatus.RUNNING,
        )
        rendered = renderer.format_board(state)
        self.assertTrue(rendered.isascii())

        lines = rendered.splitlines()
        self.assertEqual(lines[0], "+-----------+")
        self.assertEqual(lines[1], "| *         |")
        self.assertEqual(lines[5], "+-----------+")
        self.assertEqual(lines[2], "|   o o >   |")
        self.assertEqual(lines[3], "|         * |")
        self.assertIn(
            "Score: 2 | Length: 3 | Food: 2 | Status: RUNNING",
            rendered,
        )

    def test_renders_ai_snake_with_distinct_ascii_chars(self) -> None:
        state = models.GameState(
            board_width=5,
            board_height=4,
            snake=models.Snake(
                body=(
                    models.Position(x=3, y=1),
                    models.Position(x=2, y=1),
                ),
                direction=models.Direction.RIGHT,
            ),
            ai_snake=models.Snake(
                body=(
                    models.Position(x=1, y=2),
                    models.Position(x=2, y=2),
                ),
                direction=models.Direction.LEFT,
            ),
            foods=frozenset({models.Position(x=4, y=3)}),
            ai_foods=frozenset({models.Position(x=0, y=0)}),
            alive_foods=frozenset({models.Position(x=0, y=3)}),
            kamikaze_foods=frozenset({models.Position(x=4, y=0)}),
            score=1,
            ai_score=2,
            player_slow_remaining=4.5,
            ai_freeze_remaining=2.5,
            status=models.GameStatus.RUNNING,
        )
        rendered = renderer.format_board(state)
        self.assertTrue(rendered.isascii())
        lines = rendered.splitlines()
        self.assertEqual(lines[1], "| $       ! |")
        self.assertEqual(lines[2], "|     o >   |")
        self.assertEqual(lines[3], "|   X x     |")
        self.assertEqual(lines[4], "| @       * |")
        self.assertIn("You: 1 (food:0 len:2 strk:0 SLOW:4.5s)", rendered)
        self.assertIn("AI: 2 (food:0 len:2 strk:0 FROZEN:2.5s)", rendered)
        self.assertIn(
            "Food: *=1 $=1 @=1 !=1 | Leader: AI leads | Status: RUNNING",
            rendered,
        )
        self.assertIn("!=Kamikaze", rendered)

    def test_format_board_color_applies_ansi_codes(self) -> None:
        state = models.GameState(
            board_width=5,
            board_height=4,
            snake=models.Snake(
                body=(models.Position(3, 1), models.Position(2, 1)),
                direction=models.Direction.RIGHT,
            ),
            ai_snake=models.Snake(
                body=(models.Position(1, 2), models.Position(2, 2)),
                direction=models.Direction.LEFT,
            ),
            foods=frozenset({models.Position(4, 3)}),
            ai_foods=frozenset({models.Position(0, 0)}),
            alive_foods=frozenset({models.Position(0, 3)}),
            kamikaze_foods=frozenset({models.Position(4, 0)}),
            status=models.GameStatus.RUNNING,
        )
        colored = renderer.format_board(state, color=True)
        # Player blue, AI purple (magenta), food green/yellow/cyan/red.
        self.assertIn("\x1b[1;34m>\x1b[0m", colored)
        self.assertIn("\x1b[34mo\x1b[0m", colored)
        self.assertIn("\x1b[1;35mX\x1b[0m", colored)
        self.assertIn("\x1b[35mx\x1b[0m", colored)
        self.assertIn("\x1b[32m*\x1b[0m", colored)
        self.assertIn("\x1b[33m$\x1b[0m", colored)
        self.assertIn("\x1b[1;36m@\x1b[0m", colored)
        self.assertIn("\x1b[1;31m!\x1b[0m", colored)

    def test_won_banner_announces_leader(self) -> None:
        state = models.GameState(
            board_width=4,
            board_height=4,
            snake=models.Snake(
                body=(models.Position(1, 1),),
                direction=models.Direction.RIGHT,
            ),
            ai_snake=models.Snake(
                body=(models.Position(2, 2),),
                direction=models.Direction.LEFT,
            ),
            score=25,
            ai_score=40,
            status=models.GameStatus.WON,
        )
        self.assertIn(
            "*** AI WINS! (AI 40 vs You 25) ***",
            renderer.format_board(state),
        )

    def test_head_glyph_tracks_direction(self) -> None:
        expected = {
            models.Direction.UP: "^",
            models.Direction.DOWN: "v",
            models.Direction.LEFT: "<",
            models.Direction.RIGHT: ">",
        }
        for direction, glyph in expected.items():
            state = models.GameState(
                board_width=4,
                board_height=4,
                snake=models.Snake(
                    body=(models.Position(x=1, y=1),),
                    direction=direction,
                ),
            )
            self.assertIn(glyph, renderer.format_board(state))

    def test_status_banners_match_state(self) -> None:
        base_snake = models.Snake(
            body=(models.Position(x=1, y=1),),
            direction=models.Direction.RIGHT,
        )
        cases = (
            (models.GameStatus.GAME_OVER, "*** GAME OVER ***"),
            (models.GameStatus.WON, "*** YOU WIN! ***"),
            (models.GameStatus.PAUSED, "*** PAUSED ***"),
        )
        for status, banner in cases:
            state = models.GameState(
                board_width=4,
                board_height=4,
                snake=base_snake,
                status=status,
            )
            self.assertIn(banner, renderer.format_board(state))


class CursesRendererTest(unittest.TestCase):
    """Tests for CursesRenderer using an in-memory window double."""

    def test_poll_input_and_render(self) -> None:
        class _FakeWindow:
            def __init__(self) -> None:
                self.keys = [
                    ord("w"),
                    ord("a"),
                    ord("p"),
                    ord("r"),
                    ord("q"),
                    -1,
                ]
                self.lines: dict[tuple[int, int], str] = {}
                self.keypad_calls: list[bool] = []
                self.nodelay_calls: list[bool] = []

            def keypad(self, flag: bool) -> None:
                self.keypad_calls.append(flag)

            def nodelay(self, flag: bool) -> None:
                self.nodelay_calls.append(flag)

            def getmaxyx(self) -> tuple[int, int]:
                return (24, 80)

            def erase(self) -> None:
                self.lines.clear()

            def addstr(self, y: int, x: int, text: str) -> None:
                self.lines[(y, x)] = text

            def refresh(self) -> None:
                pass

            def getch(self) -> int:
                return self.keys.pop(0) if self.keys else -1

        win = _FakeWindow()
        ui = renderer.CursesRenderer(stdscr=win)
        event = ui.poll_input()
        self.assertEqual(event.direction, models.Direction.LEFT)
        self.assertEqual(
            event.directions,
            (models.Direction.UP, models.Direction.LEFT),
        )
        self.assertTrue(event.pause_toggled)
        self.assertTrue(event.restart_requested)
        self.assertTrue(event.quit_requested)

        state = models.GameState(
            board_width=4,
            board_height=4,
            snake=models.Snake(
                body=(models.Position(1, 1),),
                direction=models.Direction.RIGHT,
            ),
        )
        ui.render(state)
        self.assertEqual(win.lines[(0, 0)], "+---------+")
        ui.close()
        self.assertEqual(win.keypad_calls, [True, False])
        self.assertEqual(win.nodelay_calls, [True, False])


if __name__ == "__main__":
    unittest.main()
