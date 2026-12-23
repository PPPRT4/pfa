from hashlib import sha256
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

try:
    from ..models import User
    from ..schemas import UserCreate, UserLogin
    from ..auth import hash_password, verify_password, create_access_token
    from ..database import get_db
except ImportError:
    from models import User
    from schemas import UserCreate, UserLogin
    from auth import hash_password, verify_password, create_access_token
    from database import get_db

router = APIRouter()
GUEST_COOKIE = "sb_guest"


def session_for(user):
    token = create_access_token({"sub": user.email, "user_id": user.id})
    return {"access_token": token, "token_type": "bearer", "username": user.username, "user_id": user.id}


def guest_address(key):
    # Reserved, non-deliverable address. Only the browser gets the random key.
    return sha256(key.encode()).hexdigest() + "@guest.invalid"


@router.post("/guest")
def guest(request: Request, response: Response, db: Session = Depends(get_db)):
    if request.headers.get("content-type", "").split(";")[0] != "application/json":
        raise HTTPException(415, "Expected a JSON request")
    key = request.cookies.get(GUEST_COOKIE)
    user = None
    if key:
        user = db.query(User).filter_by(email=guest_address(key), hashed_password="!").first()
    if user is None:
        # Never use an unrecognized browser-supplied key to create a notebook.
        key = secrets.token_urlsafe(32)
        user = User(username="Guest", email=guest_address(key), hashed_password="!")
        db.add(user)
        db.commit()
    response.headers["Cache-Control"] = "no-store"
    response.set_cookie(GUEST_COOKIE, key, httponly=True, samesite="strict",
                        secure=request.url.scheme == "https", max_age=30 * 86400)
    return session_for(user)


@router.post("/register")
def register(user: UserCreate, db: Session = Depends(get_db)):
    new_user = User(
        username=user.username,
        email=user.email,
        hashed_password=hash_password(user.password)
    )

    db.add(new_user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Email already registered")

    return {"message": "User created successfully"}


@router.post("/login")
def login(user: UserLogin, db: Session = Depends(get_db)):
    db_user = db.query(User).filter(User.email == user.email).first()

    if not db_user or db_user.hashed_password == "!":
        raise HTTPException(status_code=401, detail="Invalid email or password")

    if not verify_password(user.password, db_user.hashed_password):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    return session_for(db_user)
