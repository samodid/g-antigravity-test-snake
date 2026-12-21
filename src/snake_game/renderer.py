"""Renderer interface, ASCII formatter, and curses terminal renderer."""

import curses
from typing import Any
from typing import Protocol

from snake_game import models
from snake_game import scoring

CORNER_CHAR = "+"
HORIZONTAL_BORDER_CHAR = "-"
VERTICAL_BORDER_CHAR = "|"
EMPTY_CHAR = " "
BODY_CHAR = "o"
AI_HEAD_CHAR = "X"
AI_BODY_CHAR = "x"
FOOD_CHAR = "*"
AI_FOOD_CHAR = "$"
ALIVE_FOOD_CHAR = "@"
KAMIKAZE_CHAR = "!"

HEAD_CHARS: dict[models.Direction, str] = {
    models.Direction.UP: "^",
    models.Direction.DOWN: "v",
    models.Direction.LEFT: "<",
    models.Direction.RIGHT: ">",
}

_KEY_TO_DIRECTION: dict[int, models.Direction] = {
    curses.KEY_UP: models.Direction.UP,
    ord("w"): models.Direction.UP,
    ord("W"): models.Direction.UP,
    curses.KEY_DOWN: models.Direction.DOWN,
    ord("s"): models.Direction.DOWN,
    ord("S"): models.Direction.DOWN,
    curses.KEY_LEFT: models.Direction.LEFT,
    ord("a"): models.Direction.LEFT,
    ord("A"): models.Direction.LEFT,
    curses.KEY_RIGHT: models.Direction.RIGHT,
    ord("d"): models.Direction.RIGHT,
    ord("D"): models.Direction.RIGHT,
}

_QUIT_KEYS = frozenset({ord("q"), ord("Q"), 27})
_RESTART_KEYS = frozenset({ord("r"), ord("R")})
_PAUSE_KEYS = frozenset({ord("p"), ord("P")})

_ANSI_RESET = "\x1b[0m"
_ANSI_PLAYER_HEAD = "\x1b[1;34m"
_ANSI_PLAYER_BODY = "\x1b[34m"
_ANSI_AI_HEAD = "\x1b[1;35m"
_ANSI_AI_BODY = "\x1b[35m"
_ANSI_PLAYER_FOOD = "\x1b[32m"
_ANSI_AI_FOOD = "\x1b[33m"
_ANSI_RUNNING_FOOD = "\x1b[1;36m"
_ANSI_KAMIKAZE = "\x1b[1;31m"

_CHAR_ANSI: dict[str, str] = {
    "^": _ANSI_PLAYER_HEAD,
    "v": _ANSI_PLAYER_HEAD,
    "<": _ANSI_PLAYER_HEAD,
    ">": _ANSI_PLAYER_HEAD,
    BODY_CHAR: _ANSI_PLAYER_BODY,
    AI_HEAD_CHAR: _ANSI_AI_HEAD,
    AI_BODY_CHAR: _ANSI_AI_BODY,
    FOOD_CHAR: _ANSI_PLAYER_FOOD,
    AI_FOOD_CHAR: _ANSI_AI_FOOD,
    ALIVE_FOOD_CHAR: _ANSI_RUNNING_FOOD,
    KAMIKAZE_CHAR: _ANSI_KAMIKAZE,
}

_PAIR_PLAYER = 1
_PAIR_AI = 2
_PAIR_PLAYER_FOOD = 3
_PAIR_AI_FOOD = 4
_PAIR_RUNNING_FOOD = 5
_PAIR_KAMIKAZE = 6


def _colorize_ansi(char: str) -> str:
    """Wrap a single board glyph in its ANSI color code if mapped."""
    code = _CHAR_ANSI.get(char)
    if code is None:
        return char
    return f"{code}{char}{_ANSI_RESET}"


def format_board(state: models.GameState, *, color: bool = False) -> str:
    """Format the current game state as ASCII art (optionally ANSI-colored).

    Args:
        state: Snapshot of the board, snake, food, score, and status.
        color: If True, wrap board entities in ANSI color escape codes.

    Returns:
        Multi-line ASCII representation of the board and status bar.
    """
    grid = [
        [EMPTY_CHAR for _ in range(state.board_width)]
        for _ in range(state.board_height)
    ]

    for food in state.foods:
        if 0 <= food.x < state.board_width and 0 <= food.y < state.board_height:
            grid[food.y][food.x] = FOOD_CHAR

    for food in state.ai_foods:
        if 0 <= food.x < state.board_width and 0 <= food.y < state.board_height:
            grid[food.y][food.x] = AI_FOOD_CHAR

    for food in state.alive_foods:
        if 0 <= food.x < state.board_width and 0 <= food.y < state.board_height:
            grid[food.y][food.x] = ALIVE_FOOD_CHAR

    for food in state.kamikaze_foods:
        if 0 <= food.x < state.board_width and 0 <= food.y < state.board_height:
            grid[food.y][food.x] = KAMIKAZE_CHAR

    if state.ai_snake is not None:
        for segment in state.ai_snake.body[1:]:
            if (
                0 <= segment.x < state.board_width
                and 0 <= segment.y < state.board_height
            ):
                grid[segment.y][segment.x] = AI_BODY_CHAR
        ai_head = state.ai_snake.head
        if (
            0 <= ai_head.x < state.board_width
            and 0 <= ai_head.y < state.board_height
        ):
            grid[ai_head.y][ai_head.x] = AI_HEAD_CHAR

    for segment in state.snake.body[1:]:
        if (
            0 <= segment.x < state.board_width
            and 0 <= segment.y < state.board_height
        ):
            grid[segment.y][segment.x] = BODY_CHAR

    head = state.snake.head
    if 0 <= head.x < state.board_width and 0 <= head.y < state.board_height:
        grid[head.y][head.x] = HEAD_CHARS[state.snake.direction]

    inner_width = state.board_width * 2 + 1
    border = (
        f"{CORNER_CHAR}"
        f"{HORIZONTAL_BORDER_CHAR * inner_width}"
        f"{CORNER_CHAR}"
    )

    lines = [border]
    for row in grid:
        rendered_row = (
            [_colorize_ansi(ch) for ch in row] if color else row
        )
        content = " ".join(rendered_row)
        lines.append(f"{VERTICAL_BORDER_CHAR} {content} {VERTICAL_BORDER_CHAR}")
    lines.append(border)

    status_label = state.status.value.upper().replace("_", " ")
    if state.ai_snake is None:
        lines.append(
            f"Score: {state.score} | Length: {len(state.snake.body)} | "
            f"Food: {len(state.foods)} | Status: {status_label}"
        )
    else:
        p_info = state.player_score
        a_info = state.ai_score_details
        p_flags = ""
        if state.player_freeze_remaining > 0.0:
            p_flags += f" FROZEN:{state.player_freeze_remaining:.1f}s"
        if state.player_slow_remaining > 0.0:
            p_flags += f" SLOW:{state.player_slow_remaining:.1f}s"
        a_flags = ""
        if state.ai_freeze_remaining > 0.0:
            a_flags += f" FROZEN:{state.ai_freeze_remaining:.1f}s"
        if state.ai_slow_remaining > 0.0:
            a_flags += f" SLOW:{state.ai_slow_remaining:.1f}s"
        lines.append(
            f"You: {state.score} "
            f"(food:{p_info.food_eaten} len:{len(state.snake.body)} "
            f"strk:{p_info.streak}{p_flags}) | "
            f"AI: {state.ai_score} "
            f"(food:{a_info.food_eaten} len:{len(state.ai_snake.body)} "
            f"strk:{a_info.streak}{a_flags})"
        )
        leader = scoring.leader_label(state.score, state.ai_score)
        lines.append(
            f"Food: {FOOD_CHAR}={len(state.foods)} "
            f"{AI_FOOD_CHAR}={len(state.ai_foods)} "
            f"{ALIVE_FOOD_CHAR}={len(state.alive_foods)} "
            f"{KAMIKAZE_CHAR}={len(state.kamikaze_foods)} | "
            f"Leader: {leader} | Status: {status_label}"
        )
        lines.append(
            "Legend: ^/v/</> o *=You | X x $=AI | @=Run(10x) | !=Kamikaze"
        )
    lines.append("Controls: Arrows/WASD move | P pause | R restart | Q quit")

    if state.status is models.GameStatus.GAME_OVER:
        lines.append("*** GAME OVER *** Press R to restart or Q to quit.")
    elif state.status is models.GameStatus.WON:
        if state.ai_snake is None:
            lines.append("*** YOU WIN! *** Press R to restart or Q to quit.")
        elif state.score > state.ai_score:
            lines.append(
                f"*** YOU WIN! (You {state.score} vs AI {state.ai_score}) *** "
                "Press R to restart or Q to quit."
            )
        elif state.ai_score > state.score:
            lines.append(
                f"*** AI WINS! (AI {state.ai_score} vs You {state.score}) *** "
                "Press R to restart or Q to quit."
            )
        else:
            lines.append(
                f"*** DRAW! (You {state.score} vs AI {state.ai_score}) *** "
                "Press R to restart or Q to quit."
            )
    elif state.status is models.GameStatus.PAUSED:
        lines.append("*** PAUSED *** Press P to resume.")
    elif state.status is models.GameStatus.READY:
        lines.append("Press any direction to steer.")

    return "\n".join(lines)


class Renderer(Protocol):
    """Interface for rendering game state and polling player input."""

    def render(self, state: models.GameState) -> None:
        """Draw the current game state.

        Args:
            state: Snapshot of the board, snake, food, and score.
        """

    def poll_input(self) -> models.InputEvent:
        """Poll for queued player input without blocking.

        Returns:
            Aggregated input event for the current tick.
        """

    def close(self) -> None:
        """Release any UI or terminal resources held by the renderer."""


class CursesRenderer:
    """Terminal ASCII renderer backed by the stdlib `curses` module."""

    def __init__(
        self,
        stdscr: Any = None,
        *,
        use_color: bool = True,
    ) -> None:
        """Initialize the terminal screen for non-blocking ASCII rendering.

        Args:
            stdscr: Optional existing curses window; created if omitted.
            use_color: Whether to enable curses terminal colors when supported.
        """
        self._owns_screen = stdscr is None
        self._closed = False
        self._stdscr = stdscr if stdscr is not None else curses.initscr()
        if self._owns_screen:
            curses.noecho()
            curses.cbreak()
        self._stdscr.keypad(True)
        self._stdscr.nodelay(True)
        try:
            curses.curs_set(0)
        except curses.error:
            pass
        self._color_attrs: dict[str, int] = {}
        if use_color:
            self._init_colors()

    def _init_colors(self) -> None:
        """Configure curses color pairs for snakes and food items."""
        try:
            if not curses.has_colors():
                return
            curses.start_color()
            curses.use_default_colors()
            curses.init_pair(_PAIR_PLAYER, curses.COLOR_BLUE, -1)
            curses.init_pair(_PAIR_AI, curses.COLOR_MAGENTA, -1)
            curses.init_pair(_PAIR_PLAYER_FOOD, curses.COLOR_GREEN, -1)
            curses.init_pair(_PAIR_AI_FOOD, curses.COLOR_YELLOW, -1)
            curses.init_pair(_PAIR_RUNNING_FOOD, curses.COLOR_CYAN, -1)
            curses.init_pair(_PAIR_KAMIKAZE, curses.COLOR_RED, -1)
            player_head = curses.color_pair(_PAIR_PLAYER) | curses.A_BOLD
            player_body = curses.color_pair(_PAIR_PLAYER)
            ai_head = curses.color_pair(_PAIR_AI) | curses.A_BOLD
            ai_body = curses.color_pair(_PAIR_AI)
            self._color_attrs = {
                "^": player_head,
                "v": player_head,
                "<": player_head,
                ">": player_head,
                BODY_CHAR: player_body,
                AI_HEAD_CHAR: ai_head,
                AI_BODY_CHAR: ai_body,
                FOOD_CHAR: curses.color_pair(_PAIR_PLAYER_FOOD),
                AI_FOOD_CHAR: curses.color_pair(_PAIR_AI_FOOD),
                ALIVE_FOOD_CHAR: (
                    curses.color_pair(_PAIR_RUNNING_FOOD) | curses.A_BOLD
                ),
                KAMIKAZE_CHAR: (
                    curses.color_pair(_PAIR_KAMIKAZE) | curses.A_BOLD
                ),
            }
        except curses.error:
            self._color_attrs = {}

    def render(self, state: models.GameState) -> None:
        """Draw the ASCII board onto the curses terminal window.

        Args:
            state: Snapshot of the board, snake, food, and score.
        """
        board_lines = format_board(state).splitlines()
        max_y, max_x = self._stdscr.getmaxyx()
        self._stdscr.erase()

        required_width = max((len(line) for line in board_lines), default=0)
        if max_y < len(board_lines) or max_x < required_width:
            warning = (
                f"Terminal too small ({max_x}x{max_y}). "
                f"Need at least {required_width}x{len(board_lines)}."
            )
            self._safe_addstr(0, 0, warning[: max(0, max_x - 1)])
            self._stdscr.refresh()
            return

        for row_idx, line in enumerate(board_lines):
            is_grid_row = 1 <= row_idx <= state.board_height
            if self._color_attrs and is_grid_row:
                self._render_colored_row(row_idx, line)
            else:
                self._safe_addstr(row_idx, 0, line)
        self._stdscr.refresh()

    def _render_colored_row(self, row_idx: int, line: str) -> None:
        """Write one board row with per-glyph curses color attributes."""
        for col_idx, ch in enumerate(line):
            attr = self._color_attrs.get(ch, 0)
            self._safe_addstr(row_idx, col_idx, ch, attr)

    def poll_input(self) -> models.InputEvent:
        """Drain queued key presses from the terminal without blocking.

        Returns:
            Aggregated input event for this tick.
        """
        directions: list[models.Direction] = []
        quit_requested = False
        restart_requested = False
        pause_toggled = False

        while True:
            key = self._stdscr.getch()
            if key == -1:
                break
            if key in _KEY_TO_DIRECTION:
                directions.append(_KEY_TO_DIRECTION[key])
            elif key in _QUIT_KEYS:
                quit_requested = True
            elif key in _RESTART_KEYS:
                restart_requested = True
            elif key in _PAUSE_KEYS:
                pause_toggled = True

        return models.InputEvent(
            direction=directions[-1] if directions else None,
            quit_requested=quit_requested,
            restart_requested=restart_requested,
            pause_toggled=pause_toggled,
            directions=tuple(directions),
        )

    def close(self) -> None:
        """Restore terminal settings when exiting the game."""
        if self._closed:
            return
        self._closed = True
        try:
            self._stdscr.nodelay(False)
            self._stdscr.keypad(False)
            if self._owns_screen:
                curses.nocbreak()
                curses.echo()
                curses.endwin()
        except curses.error:
            pass

    def _safe_addstr(
        self,
        y: int,
        x: int,
        text: str,
        attr: int = 0,
    ) -> None:
        """Write text to the curses window while ignoring edge errors."""
        try:
            if attr:
                self._stdscr.addstr(y, x, text, attr)
            else:
                self._stdscr.addstr(y, x, text)
        except curses.error:
            pass
