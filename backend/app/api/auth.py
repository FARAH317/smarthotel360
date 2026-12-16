import time
from collections import defaultdict
from fastapi import APIRouter, Cookie, Depends, HTTPException, Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session
from ..core.config import ROOT, settings
from ..core.security import (admin_user, create_session, hash_password, session_user, token_hash,
                             verify_password)
from ..database import get_db
from ..models import Role, User, UserSession
from ..schemas import Login, PasswordChange, UserIn
from ..services import hotel

router = APIRouter(prefix="/api", tags=["Authentification"])
FAILURES: dict[str, list[float]] = defaultdict(list)


def profile(user: User):
    return {"username": user.username, "role": user.role.name, "must_change_password": user.must_change_password}


@router.post("/auth/login")
def login(data: Login, response: Response, db: Session = Depends(get_db)):
    recent = [t for t in FAILURES[data.username] if time.time() - t < 300]
    FAILURES[data.username] = recent
    if len(recent) >= 5:
        raise HTTPException(429, "Trop de tentatives. Réessayez dans 5 minutes.")
    user = db.scalars(select(User).where(User.username == data.username)).first()
    if not user or not user.active or not verify_password(data.password, user.password_hash):
        FAILURES[data.username].append(time.time())
        hotel.log(db, "système", "Connexion refusée", result="échec", actor=data.username)
        db.commit()
        raise HTTPException(401, "Identifiants incorrects")
    FAILURES.pop(data.username, None)
    token = create_session(db, user)
    response.set_cookie("sh_session", token, httponly=True, samesite="strict",
                        secure=settings.cookie_secure, max_age=8 * 3600)
    return profile(user)


@router.post("/auth/logout")
def logout(response: Response, sh_session: str | None = Cookie(None), user: User = Depends(session_user),
           db: Session = Depends(get_db)):
    db.execute(delete(UserSession).where(UserSession.token_hash == token_hash(sh_session)))
    db.commit()
    response.delete_cookie("sh_session")
    return {"ok": True}


@router.get("/auth/me")
def me(user: User = Depends(session_user)):
    return profile(user)


@router.post("/auth/password")
def change_password(data: PasswordChange, sh_session: str | None = Cookie(None),
                    user: User = Depends(session_user), db: Session = Depends(get_db)):
    user = db.get(User, user.id)
    if not verify_password(data.current, user.password_hash):
        raise HTTPException(400, "Mot de passe actuel incorrect")
    if data.new == data.current:
        raise HTTPException(400, "Le nouveau mot de passe doit être différent")
    user.password_hash = hash_password(data.new)
    user.must_change_password = False
    db.execute(delete(UserSession).where(UserSession.user_id == user.id,
                                         UserSession.token_hash != token_hash(sh_session)))
    db.commit()
    (ROOT / "data" / "admin_initial_password.txt").unlink(missing_ok=True) if user.username == "admin" else None
    return profile(user)


@router.get("/users")
def users(_: User = Depends(admin_user), db: Session = Depends(get_db)):
    return [{"id": u.id, "active": u.active, **profile(u)} for u in db.scalars(select(User).order_by(User.id))]


@router.post("/users", status_code=201)
def add_user(data: UserIn, actor: User = Depends(admin_user), db: Session = Depends(get_db)):
    role = db.scalars(select(Role).where(Role.name == data.role)).one()
    db.add(User(username=data.username, password_hash=hash_password(data.password), role_id=role.id))
    hotel.log(db, "système", "Utilisateur créé", new=data.username, actor=actor.username)
    db.commit()
    return {"ok": True}


@router.post("/users/{user_id}/toggle")
def toggle_user(user_id: int, actor: User = Depends(admin_user), db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(404, "Utilisateur introuvable")
    if user.id == actor.id:
        raise HTTPException(400, "Impossible de désactiver votre propre compte")
    user.active = not user.active
    db.execute(delete(UserSession).where(UserSession.user_id == user.id))
    hotel.log(db, "système", "Compte activé/désactivé", new=f"{user.username}:{user.active}", actor=actor.username)
    db.commit()
    return {"active": user.active}
