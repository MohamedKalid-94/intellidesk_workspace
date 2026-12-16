from typing import Annotated
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Query = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class SearchDocumentsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: UUID
    query: Query
    top_k: int = Field(ge=1, le=10)

class CreateTaskInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: UUID
    title: Title


class GetProjectTasksInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: UUID