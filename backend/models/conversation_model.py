from pydantic import BaseModel

class SetTitoloRequest(BaseModel):
    session_id: str
    titolo: str

class SessioneOut(BaseModel):
    session_id: str
    titolo: str
    data: str