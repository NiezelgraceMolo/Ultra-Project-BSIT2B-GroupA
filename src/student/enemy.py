"""TODO: implement initial enemy data; introductory gameplay has no enemies."""
from src.api import EnemyDefinition, Position


class Enemy:
    """Expose read-only identity, position, and nonnegative encounter penalty."""

    def __init__(self, enemy_id: str, position: Position, encounter_penalty: int) -> None:
        self.__enemy_id =EnemyDefinition(enemy_id).enemy_id 
        self.__position = Position(position).position
        self.__encounter_penalty = EnemyDefinition(encounter_penalty).encounter_penalty
    #composition -> why do you think composition ni?
    #why need dot operator?
    
    @property
    def enemy_id(self) -> str:
        return self.__enemy_id

    @property
    def position(self) -> Position:
        return self.__position

    @property
    def encounter_penalty(self) -> int:
        return self.__encounter_penalty
