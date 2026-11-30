"""帳號：註冊、登入、個人資料、權重。"""

import re

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .db import User, WeightProfile, get_db
from .security import (
    create_token, decode_token, hash_password, new_recovery_code, verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])
bearer = HTTPBearer(auto_error=False)

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class RegisterIn(BaseModel):
    email: str
    password: str = Field(min_length=6, max_length=128)


class LoginIn(BaseModel):
    email: str
    password: str


class WeightsIn(BaseModel):
    savings: float = 20
    distance: float = 15
    suitability: float = 20
    taste: float = 15
    quality: float = 10
    personalization: float = 10
    wait: float = 10
    explore: bool = True


def current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    if creds is None:
        raise HTTPException(status_code=401, detail="請先登入")
    user_id = decode_token(creds.credentials)
    user = db.get(User, user_id) if user_id else None
    if user is None:
        raise HTTPException(status_code=401, detail="登入已失效，請重新登入")
    return user


def optional_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User | None:
    """有登入就用登入者的券與權重；沒登入也可以推薦（只是沒有券）。"""
    if creds is None:
        return None
    user_id = decode_token(creds.credentials)
    return db.get(User, user_id) if user_id else None


def _weights_dict(w: WeightProfile) -> dict:
    return {
        "savings": w.savings, "distance": w.distance, "suitability": w.suitability,
        "taste": w.taste, "quality": w.quality, "personalization": w.personalization,
        "wait": w.wait, "explore": w.explore,
    }


@router.post("/register")
def register(body: RegisterIn, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    if not EMAIL_RE.match(email):
        raise HTTPException(status_code=400, detail="Email 格式不正確")
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="這個 Email 已經註冊")

    recovery = new_recovery_code()
    user = User(
        email=email,
        password_hash=hash_password(body.password),
        recovery_hash=hash_password(recovery),
    )
    db.add(user)
    db.flush()

    # 舊資料可能留下沒有對應帳號的權重列；先清掉，避免主鍵衝突。
    db.query(WeightProfile).filter(WeightProfile.user_id == user.id).delete(synchronize_session=False)
    db.add(WeightProfile(user_id=user.id))
    db.commit()
    db.refresh(user)
    return {
        "token": create_token(user.id),
        "email": user.email,
        "recovery_code": recovery,
        "message": "請把復原碼抄下來，忘記密碼時要用。",
    }


@router.post("/login")
def login(body: LoginIn, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    user = db.query(User).filter(User.email == email).first()
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Email 或密碼不正確")
    return {"token": create_token(user.id), "email": user.email}


@router.get("/me")
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    w = db.get(WeightProfile, user.id)
    if w is None:
        w = WeightProfile(user_id=user.id)
        db.add(w)
        db.commit()
        db.refresh(w)
    return {"id": user.id, "email": user.email, "weights": _weights_dict(w)}


@router.put("/me/weights")
def set_weights(
    body: WeightsIn,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    total = (body.savings + body.distance + body.suitability + body.taste
             + body.quality + body.personalization + body.wait)
    if total <= 0:
        raise HTTPException(status_code=400, detail="權重不可全部為 0")
    if body.personalization > 40:
        raise HTTPException(status_code=400, detail="個人化權重上限為 40")

    w = db.get(WeightProfile, user.id)
    if w is None:
        w = WeightProfile(user_id=user.id)
        db.add(w)
    w.savings = body.savings
    w.distance = body.distance
    w.suitability = body.suitability
    w.taste = body.taste
    w.quality = body.quality
    w.personalization = body.personalization
    w.wait = body.wait
    w.explore = body.explore
    db.commit()
    return {"ok": True, "weights": _weights_dict(w)}
