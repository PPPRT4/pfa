"""The extraction contract. Only the server assigns identity to memories."""
import unicodedata
from typing import Annotated, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=800)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
RelationType = Literal["USES", "DEPENDS_ON", "PART_OF", "WORKS_ON", "RELATED_TO"]
RELATIONS = frozenset(get_args(RelationType))


def normalize(name: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", name).casefold().split())


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Entity(Record):
    name: Name
    type: Literal["Person", "Project", "Organization", "Technology", "Place", "Concept", "Other"]

    @property
    def key(self):
        return normalize(self.name)


class Relationship(Record):
    source: Name
    type: RelationType
    target: Name


class Atom(Record):
    text: Text
    type: Literal["Fact", "Idea", "Task", "Reminder", "Observation", "Question"]
    evidence: Text
    entities: list[Entity] = Field(max_length=24)
    relationships: list[Relationship] = Field(max_length=32)

    @model_validator(mode="after")
    def validate_references(self):
        names = {e.key for e in self.entities}
        if len(names) != len(self.entities):
            raise ValueError("Entity names must be distinct within an atom")
        for rel in self.relationships:
            a, b = normalize(rel.source), normalize(rel.target)
            if a == b or not {a, b} <= names:
                raise ValueError("Relationships require two distinct declared entities")
        return self


class Analysis(Record):
    title: Name
    topic: Literal["Idea", "Bug", "Reminder", "Task", "Research"]
    summary: Text
    atoms: list[Atom] = Field(min_length=1, max_length=64)

    def for_note(self, content: str, note_id: int, revision: int) -> dict:
        data = self.model_dump()
        for i, atom in enumerate(data["atoms"]):
            if atom["evidence"] not in content:
                raise ValueError("Evidence must be copied from the original note")
            atom["id"] = f"{note_id}:{revision}:{i}"
            for entity in atom["entities"]:
                entity["key"] = normalize(entity["name"])
        return data
