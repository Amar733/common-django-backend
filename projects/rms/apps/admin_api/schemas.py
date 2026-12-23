from typing import Literal
from pydantic import BaseModel


class StatusPatchIn(BaseModel):
    status: Literal["ACTIVE", "SUSPENDED"]


class PlanPatchIn(BaseModel):
    plan: Literal["TRIAL", "STARTER", "GROWTH", "ENTERPRISE"]
