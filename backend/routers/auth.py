"""
Router FastAPI per la gestione degli utenti (registrazione, login, cancellazione) e per l'elenco dei paesi disponibili.
"""

from fastapi import APIRouter, HTTPException
import bcrypt

from auth.models import RegisterRequest, LoginRequest, DeleteRequest, UserResponse
from auth.services import creazione_utente, elenco_utenti, login_utente, cancellazione_utente, elenco_paesi

router = APIRouter(prefix="/auth")

@router.post("/register")
def register(req: RegisterRequest):
    password_hash = bcrypt.hashpw(
        req.password.encode("utf-8"), bcrypt.gensalt()
    ).decode("utf-8")
    ok, msg = creazione_utente(req.ruolo, req.nome.capitalize(), req.cognome.capitalize(), req.email, password_hash)
    if not ok:
        raise HTTPException(status_code=409, detail=msg)
    return {"message": msg}


@router.post("/login")
def login(req: LoginRequest) -> UserResponse:
    ok, result = login_utente(req.email, req.password)
    if not ok:
        raise HTTPException(status_code=401, detail=result)
    return UserResponse(**result)


@router.delete("/delete")
def delete(req: DeleteRequest):
    ok, msg = cancellazione_utente(req.email)
    if not ok:
        raise HTTPException(status_code=404, detail=msg)
    return {"message": msg}

@router.get("/users")
def get_users():
    return elenco_utenti()

@router.get("/paesi")
def get_countries():
    return elenco_paesi()
