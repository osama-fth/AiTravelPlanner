from pydantic import BaseModel

class RegisterRequest(BaseModel):
    ruolo: str
    nome: str
    cognome: str
    email: str
    password: str

class LoginRequest(BaseModel):
    email: str
    password: str

class DeleteRequest(BaseModel):
    email: str

class UserResponse(BaseModel):    
    id_utente: int
    ruolo: str
    email: str
    nome: str
    cognome: str