"""Snake game package."""

from snake_game import config
from snake_game import game
from snake_game import models
from snake_game import renderer

GameConfig = config.GameConfig
SnakeGame = game.SnakeGame
Direction = models.Direction
GameState = models.GameState
GameStatus = models.GameStatus
InputEvent = models.InputEvent
Position = models.Position
Snake = models.Snake
Renderer = renderer.Renderer
format_board = renderer.format_board

__all__ = [
    "Direction",
    "GameConfig",
    "GameState",
    "GameStatus",
    "InputEvent",
    "Position",
    "Renderer",
    "Snake",
    "SnakeGame",
    "format_board",
]
