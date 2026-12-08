"""TODO: implement initial artifact data; introductory gameplay has no artifacts."""
from src.api import ArtifactDefinition, Position


class Artifact:
    """Expose read-only canonical identity, position, and nonnegative value."""

    def __init__(self, artifact_id: str, position: Position, value: int) -> None:
        definition = ArtifactDefinition(artifact_id, position, value)

        self.__artifact_id = definition.artifact_id
        self.__position = definition.position
        self.__value = definition.value

    @property
    def artifact_id(self) -> str:  #name tag paras gem, if naay duha ka item ma identify sa gem1 and gem2
        return self.__artifact_id
    
    @property      
    def position(self) -> Position:     #para ma read sa game asa ang artifact sa map and asa nimo makuha ang artifact
        return self.__position

    @property
    def value(self) -> int:              #kung pila ang worth sa artifact nga makuha sa player, kung pila ang points nga ma add sa player score     
        return self.__value
    