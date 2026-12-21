"""Snake game package."""

from snake_game import config
from snake_game import game
from snake_game import models
from snake_game import renderer
from snake_game import scoring

GameConfig = config.GameConfig
SnakeGame = game.SnakeGame
Direction = models.Direction
GameState = models.GameState
GameStatus = models.GameStatus
InputEvent = models.InputEvent
Position = models.Position
Snake = models.Snake
Renderer = renderer.Renderer
ScoreConfig = scoring.ScoreConfig
SnakeScore = scoring.SnakeScore
format_board = renderer.format_board

__all__ = [
    "Direction",
    "GameConfig",
    "GameState",
    "GameStatus",
    "InputEvent",
    "Position",
    "Renderer",
    "ScoreConfig",
    "Snake",
    "SnakeGame",
    "SnakeScore",
    "format_board",
]
