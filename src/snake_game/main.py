"""Command-line entry point for the ASCII Snake game."""

import argparse
from collections.abc import Sequence
import random
import sys

from snake_game import config
from snake_game import game
from snake_game import renderer
from snake_game import scoring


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
        "--food-evolve-seconds",
        type=float,
        default=config.DEFAULT_FOOD_EVOLVE_SECONDS,
        help="Seconds before uneaten food evolves to @ (default: %(default)s).",
    )
    parser.add_argument(
        "--max-running-food",
        type=int,
        default=config.DEFAULT_MAX_RUNNING_FOOD,
        help="Maximum running food items on the map (default: %(default)s).",
    )
    parser.add_argument(
        "--running-food-kamikaze-seconds",
        type=float,
        default=config.DEFAULT_RUNNING_FOOD_KAMIKAZE_SECONDS,
        help="Seconds before @ becomes kamikaze ! (default: %(default)s).",
    )
    parser.add_argument(
        "--kamikaze-lifetime-seconds",
        type=float,
        default=config.DEFAULT_KAMIKAZE_LIFETIME_SECONDS,
        help="Seconds kamikaze ! hunts before expiring (default: %(default)s).",
    )
    parser.add_argument(
        "--kamikaze-freeze-seconds",
        type=float,
        default=config.DEFAULT_KAMIKAZE_FREEZE_SECONDS,
        help="Seconds frozen when hit by kamikaze ! (default: %(default)s).",
    )
    parser.add_argument(
        "--win-score",
        type=int,
        default=config.DEFAULT_WIN_SCORE,
        help="Score target that ends the game (default: %(default)s).",
    )
    parser.add_argument(
        "--points-per-food",
        type=int,
        default=scoring.DEFAULT_POINTS_PER_FOOD,
        help="Base points per static food eaten (default: %(default)s).",
    )
    parser.add_argument(
        "--running-food-multiplier",
        type=int,
        default=scoring.DEFAULT_RUNNING_FOOD_MULTIPLIER,
        help="Score multiplier for running food @ (default: %(default)s).",
    )
    parser.add_argument(
        "--length-bonus",
        type=int,
        default=scoring.DEFAULT_LENGTH_BONUS_PER_SEGMENT,
        help="Bonus points per segment grown (default: %(default)s).",
    )
    parser.add_argument(
        "--streak-bonus",
        type=int,
        default=scoring.DEFAULT_STREAK_BONUS,
        help="Extra points per active streak step (default: %(default)s).",
    )
    parser.add_argument(
        "--streak-window",
        type=int,
        default=scoring.DEFAULT_STREAK_WINDOW_TICKS,
        help="Ticks allowed between foods for streaks (default: %(default)s).",
    )
    parser.add_argument(
        "--poison-penalty",
        type=int,
        default=scoring.DEFAULT_POISON_PENALTY,
        help="Points lost per opponent food eaten (default: %(default)s).",
    )
    parser.add_argument(
        "--poison-slow-seconds",
        type=float,
        default=config.DEFAULT_POISON_SLOW_SECONDS,
        help="Seconds slowed 2x after eating poison (default: %(default)s).",
    )
    parser.add_argument(
        "--ai-mistake-rate",
        type=float,
        default=config.DEFAULT_AI_MISTAKE_RATE,
        help="Chance (0.0-1.0) AI makes a wrong turn (default: %(default)s).",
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
    parser.add_argument(
        "--no-color",
        action="store_true",
        help="Disable ANSI/curses terminal colors.",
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
        score_config = scoring.ScoreConfig(
            points_per_food=args.points_per_food,
            running_food_multiplier=args.running_food_multiplier,
            length_bonus_per_segment=args.length_bonus,
            streak_bonus=args.streak_bonus,
            streak_window_ticks=args.streak_window,
            poison_penalty=args.poison_penalty,
        )
        game_config = config.GameConfig(
            board_width=args.width,
            board_height=args.height,
            tick_rate_hz=args.tick_rate,
            food_count=args.food_count,
            food_evolve_seconds=args.food_evolve_seconds,
            max_running_food=args.max_running_food,
            running_food_kamikaze_seconds=args.running_food_kamikaze_seconds,
            kamikaze_lifetime_seconds=args.kamikaze_lifetime_seconds,
            kamikaze_freeze_seconds=args.kamikaze_freeze_seconds,
            win_score=args.win_score,
            poison_slow_seconds=args.poison_slow_seconds,
            ai_mistake_rate=args.ai_mistake_rate,
            scoring=score_config,
        )
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    rng = random.Random(args.seed) if args.seed is not None else None
    session = game.SnakeGame(game_config=game_config, rng=rng)

    use_color = not args.no_color
    if args.ascii_preview or not sys.stdin.isatty() or not sys.stdout.isatty():
        print(renderer.format_board(session.state, color=use_color))
        if not args.ascii_preview:
            print(
                "Non-interactive terminal detected; run in a TTY to play."
            )
        return 0

    try:
        ui = renderer.CursesRenderer(use_color=use_color)
        session.run(ui)
    except KeyboardInterrupt:
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
