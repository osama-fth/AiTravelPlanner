from pydantic import BaseModel

class RegisterRequest(BaseModel):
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
    email: str
    nome: str
    cognome: str