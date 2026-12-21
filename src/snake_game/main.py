"""Command-line entry point for the ASCII Snake game."""

import argparse
from collections.abc import Sequence
import random
import sys

from snake_game import config
from snake_game import game
from snake_game import renderer


def build_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser.

    Returns:
        Configured argument parser instance.
    """
    parser = argparse.ArgumentParser(
        description="Play a simple ASCII Snake game in the terminal."
    )
    parser.add_argument(
        "--width",
        type=int,
        default=config.DEFAULT_BOARD_WIDTH,
        help="Board width in cells (default: %(default)s).",
    )
    parser.add_argument(
        "--height",
        type=int,
        default=config.DEFAULT_BOARD_HEIGHT,
        help="Board height in cells (default: %(default)s).",
    )
    parser.add_argument(
        "--tick-rate",
        type=float,
        default=config.DEFAULT_TICK_RATE_HZ,
        help="Simulation updates per second (default: %(default)s).",
    )
    parser.add_argument(
        "--food-count",
        type=int,
        default=config.DEFAULT_FOOD_COUNT,
        help="Food points shown simultaneously (default: %(default)s).",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=None,
        help="Optional random seed for reproducible food placement.",
    )
    parser.add_argument(
        "--ascii-preview",
        action="store_true",
        help="Print the initial ASCII board and exit.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the ASCII Snake game CLI.

    Args:
        argv: Optional sequence of command-line arguments.

    Returns:
        Process exit status code (0 for success, 2 for invalid arguments).
    """
    args = build_parser().parse_args(argv)
    try:
        game_config = config.GameConfig(
            board_width=args.width,
            board_height=args.height,
            tick_rate_hz=args.tick_rate,
            food_count=args.food_count,
        )
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    rng = random.Random(args.seed) if args.seed is not None else None
    session = game.SnakeGame(game_config=game_config, rng=rng)

    if args.ascii_preview or not sys.stdin.isatty() or not sys.stdout.isatty():
        print(renderer.format_board(session.state))
        if not args.ascii_preview:
            print(
                "Non-interactive terminal detected; run in a TTY to play."
            )
        return 0

    try:
        ui = renderer.CursesRenderer()
        session.run(ui)
    except KeyboardInterrupt:
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
