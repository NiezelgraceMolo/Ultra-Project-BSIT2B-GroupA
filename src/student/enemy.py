"""TODO: implement initial enemy data; introductory gameplay has no enemies."""
from src.api import EnemyDefinition, Position


class Enemy:
    """Expose read-only identity, position, and nonnegative encounter penalty."""

    def __init__(self, enemy_id: str, position: Position, encounter_penalty: int) -> None:
        definition = EnemyDefinition(enemy_id, position, encounter_penalty)
        
        self.__enemy_id = definition.enemy_id 
        self.__position = definition.position
        self.__encounter_penalty = definition.encounter_penalty

    
    @property
    def enemy_id(self) -> str:  #name tag paras enemy, if naay duha ka enemy ma identify sa enemy1 and enemy2
        return self.__enemy_id

    @property
    def position(self) -> Position: #para ma read sa game asa ang enemy sa map and asa nimo makuha ang enemy
        return self.__position

    @property
    def encounter_penalty(self) -> int: #pila ang value sa pinalty if ma encounter sa player anf enemy
        return self.__encounter_penalty
