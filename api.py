import os
from typing import Literal, Optional

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from agent import run_agent
from database import (
    authenticate,
    create_session,
    create_user,
    delete_session,
    get_user_by_token,
    init_db,
    list_prospects,
    reset_password_with_code,
    set_recovery_code,
    update_prospect,
)
from tools import build_whatsapp_link

load_dotenv()
REGISTRATION_CODE = os.getenv("REGISTRATION_CODE", "")

app = FastAPI(title="Agente de clientes")
init_db()


class Credentials(BaseModel):
    username: str = Field(..., min_length=3, max_length=40)
    password: str = Field(..., min_length=6, max_length=100)


class Registration(Credentials):
    registration_code: str = Field(..., max_length=100)


class PasswordRecovery(BaseModel):
    username: str = Field(..., min_length=3, max_length=40)
    recovery_code: str = Field(..., min_length=12, max_length=40)
    new_password: str = Field(..., min_length=6, max_length=100)


class SearchRequest(BaseModel):
    category: str = Field(..., min_length=3, max_length=120)
    zone: str = Field("Pilar", min_length=2, max_length=80)
    max_prospects: int = Field(3, ge=1, le=10)


class ProspectUpdate(BaseModel):
    status: Optional[Literal["new", "contacted", "discarded"]] = None
    message: Optional[str] = Field(None, max_length=2000)


def get_token(authorization: str = Header("")):
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Iniciá sesión para continuar")
    return authorization[len("Bearer "):]


def get_current_user(token: str = Depends(get_token)):
    user = get_user_by_token(token)
    if user is None:
        raise HTTPException(status_code=401, detail="Tu sesión venció, volvé a iniciar sesión")
    return user


@app.get("/")
def page():
    return FileResponse("index.html")


@app.get("/style.css")
def styles():
    return FileResponse("style.css")


@app.get("/script.js")
def script():
    return FileResponse("script.js")


@app.post("/register")
def register(registration: Registration):
    if not REGISTRATION_CODE:
        raise HTTPException(status_code=503, detail="Falta configurar REGISTRATION_CODE en el servidor")
    if registration.registration_code != REGISTRATION_CODE:
        raise HTTPException(status_code=403, detail="El código de invitación no es correcto")

    user_id = create_user(registration.username, registration.password)
    if user_id is None:
        raise HTTPException(status_code=409, detail="Ese usuario ya existe")
    return {
        "token": create_session(user_id),
        "username": registration.username.strip(),
        "recovery_code": set_recovery_code(user_id),
    }


@app.post("/login")
def login(credentials: Credentials):
    user_id = authenticate(credentials.username, credentials.password)
    if user_id is None:
        raise HTTPException(status_code=401, detail="Usuario o contraseña incorrectos")
    return {"token": create_session(user_id), "username": credentials.username.strip()}


@app.post("/recover")
def recover(recovery: PasswordRecovery):
    user_id = reset_password_with_code(recovery.username, recovery.recovery_code, recovery.new_password)
    if user_id is None:
        raise HTTPException(status_code=401, detail="El usuario o el código de recuperación no son correctos")
    return {
        "token": create_session(user_id),
        "username": recovery.username.strip(),
        "recovery_code": set_recovery_code(user_id),
    }


@app.post("/recovery-code")
def new_recovery_code(user: dict = Depends(get_current_user)):
    return {"recovery_code": set_recovery_code(user["id"])}


@app.post("/logout")
def logout(token: str = Depends(get_token)):
    delete_session(token)
    return {"ok": True}


@app.get("/me")
def me(user: dict = Depends(get_current_user)):
    return user


@app.post("/search")
def search(request: SearchRequest, user: dict = Depends(get_current_user)):
    events = []
    result = run_agent(
        user_id=user["id"],
        category=request.category,
        zone=request.zone,
        max_prospects=request.max_prospects,
        on_event=events.append,
    )
    return {**result, "events": events}


@app.get("/prospects")
def get_prospects(status: Optional[str] = None, user: dict = Depends(get_current_user)):
    prospects = list_prospects(user["id"], status)
    for prospect in prospects:
        prospect["whatsapp_link"] = build_whatsapp_link(prospect["phone"], prospect["message"])
    return prospects


@app.patch("/prospects/{prospect_id}")
def patch_prospect(prospect_id: int, update: ProspectUpdate, user: dict = Depends(get_current_user)):
    found = update_prospect(user["id"], prospect_id, status=update.status, message=update.message)
    if not found:
        raise HTTPException(status_code=404, detail="No existe ese negocio")
    return {"ok": True}
