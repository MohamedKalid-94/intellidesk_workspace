from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class CreateTaskInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: UUID
    title: Title


class GetProjectTasksInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: UUID