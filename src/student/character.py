"""TODO: implement your character's immutable, canonical public identity."""
from src.api import CharacterDefinition


class Character:
    """Character(agent_id); expose a read-only str agent_id property."""

    def __init__(self, agent_id: str) -> None:
        # Validate using public canonical values and retain your own state.
        self.__agentID = CharacterDefinition(agent_id).agent_id#why in every initialize of the character, it needs agent_id?
    #composition -> why do you think composition ni?
    #why need dot operator?

    @property
    def agent_id(self) -> str:
        return self.__agentID
