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


class CancelRunRequest(BaseModel):
    user_id: int
    session_id: str


class CancelRunResponse(BaseModel):
    success: bool
    message: str
