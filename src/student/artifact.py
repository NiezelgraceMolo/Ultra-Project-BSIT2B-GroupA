"""TODO: implement initial artifact data; introductory gameplay has no artifacts."""
from src.api import ArtifactDefinition, Position


class Artifact:
    """Expose read-only canonical identity, position, and nonnegative value."""

    def __init__(self, artifact_id: str, position: Position, value: int) -> None:
        self.__artifact_id = ArtifactDefinition(artifact_id).artifact_id
        self.__position = Position(position).position
        self.__value = ArtifactDefinition(artifact_id).value
    #composition -> why do you think composition ni?
    #why need dot operator?

    @property
    def artifact_id(self) -> str:
        return self.__artifact_id

    @property
    def position(self) -> Position:
        return self.__position

    @property
    def value(self) -> int:
        return self.__value
