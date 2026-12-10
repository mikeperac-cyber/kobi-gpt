from pydantic import BaseModel


class SaveSearchIn(BaseModel):
    job_id: str


class ActiveIn(BaseModel):
    active: bool
