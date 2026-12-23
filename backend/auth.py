import os
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv
from passlib.context import CryptContext
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session
from jose import JWTError, jwt

if __package__:
    from . import guests
    from .database import get_db
    from .models import User
else:
    import guests
    from database import get_db
    from models import User

pwd_context = CryptContext(schemes=["pbkdf2_sha256", "bcrypt"], deprecated="auto")

load_dotenv()

SECRET_KEY = os.getenv("SECRET_KEY", "")
if len(SECRET_KEY) < 32:
    raise RuntimeError("Configure SECRET_KEY with at least 32 random characters")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60


def hash_password(password: str):
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str):
    return pwd_context.verify(plain_password, hashed_password)


def create_access_token(data: dict):
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


bearer = HTTPBearer(auto_error=False)


def current_user_id(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> int:
    unauthorized = HTTPException(
        status_code=401, detail="Please sign in again", headers={"WWW-Authenticate": "Bearer"}
    )
    if not credentials:
        raise unauthorized
    try:
        claims = jwt.decode(
            credentials.credentials, SECRET_KEY, algorithms=[ALGORITHM],
            options={"require_exp": True, "require_sub": True},
        )
    except JWTError:
        raise unauthorized
    user_id = claims.get("user_id")
    if type(user_id) is not int:
        raise unauthorized
    user = db.get(User, user_id)
    if not user or user.email != claims["sub"]:
        raise unauthorized
    if user.hashed_password == "!":
        # Serialize guest writes with quota checks and expiry. Release before AI calls.
        now = guests.now()
        guest = db.query(User).filter(
            User.id == user_id, User.guest_seen > now - guests.LIFETIME
        ).populate_existing().with_for_update().first()
        if not guest:
            raise unauthorized
        guest.guest_seen = now
        db.info["guest"] = guest
    return user_id
