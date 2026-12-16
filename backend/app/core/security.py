import hashlib
import hmac
import secrets
from datetime import timedelta
from fastapi import Cookie, Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import User, UserSession, now

SESSION_HOURS = 8


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    _, salt, digest = stored.split("$")
    calc = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1)
    return hmac.compare_digest(calc.hex(), digest)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(db: Session, user: User) -> str:
    token = secrets.token_urlsafe(32)
    db.add(UserSession(token_hash=token_hash(token), user_id=user.id,
                       expires_at=now() + timedelta(hours=SESSION_HOURS)))
    db.commit()
    return token


def session_user(request: Request, sh_session: str | None = Cookie(None),
                 x_requested_with: str | None = Header(None), db: Session = Depends(get_db)) -> User:
    row = db.get(UserSession, token_hash(sh_session)) if sh_session else None
    if not row or row.expires_at < now() or not row.user.active:
        raise HTTPException(401, "Connexion requise")
    # Protection CSRF : un formulaire d'un autre site ne peut pas ajouter cet en-tête.
    if request.method not in ("GET", "HEAD") and x_requested_with != "SmartHotel":
        raise HTTPException(403, "En-tête de requête manquant")
    return row.user


def current_user(user: User = Depends(session_user)) -> User:
    if user.must_change_password:
        raise HTTPException(403, "Changez d'abord le mot de passe temporaire")
    return user


def admin_user(user: User = Depends(current_user)) -> User:
    if user.role.name != "Administrator":
        raise HTTPException(403, "Réservé à l'administrateur")
    return user
