from pydantic import BaseModel

class SetTitoloRequest(BaseModel):
    session_id: str
    titolo: str

class SessioneOut(BaseModel):
    session_id: str
    titolo: str
    data: str

class ChatRequest(BaseModel):
    user_id: int
    session_id: str
    message: str

class ChatResponse(BaseModel):
    response: str
    reasoning: str | None = None


class RunInput(BaseModel):
    input_content: str


class RunEntry(BaseModel):
    run_id: str
    session_id: str
    team_id: str
    team_name: str | None = None
    agent_id: str | None = None
    user_id: str
    input: RunInput
    content: str
    reasoning_content: str | None = None
    created_at: int
    status: str | None = None
    error_type: str | None = None


class CancelRunRequest(BaseModel):
    user_id: int
    session_id: str


class CancelRunResponse(BaseModel):
    success: bool
    message: str
