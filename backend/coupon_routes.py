"""優惠券：上傳截圖、OCR、確認入庫、讀取圖片。"""

import io
import json
import os
import pathlib
import time

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from PIL import Image
from pydantic import BaseModel
from sqlalchemy.orm import Session

from . import llm
from .auth_routes import current_user
from .db import Coupon, CouponUpload, User, get_db
from .vision import read_coupon

router = APIRouter(prefix="/api/coupons", tags=["coupons"])

MAX_BYTES = 5 * 1024 * 1024
ALLOWED = {"image/jpeg", "image/jpg", "image/png", "image/webp"}
DATA_DIR = pathlib.Path(__file__).resolve().parent.parent / "data"

_shop_cache: list[str] | None = None


def _known_shops() -> list[str]:
    """讀券時用來比對商戶名：本站 20 間＋題目一 90 間的店名。"""
    global _shop_cache
    if _shop_cache is None:
        names: list[str] = []
        for fname in ("shops.json", "merchants.json"):
            p = DATA_DIR / fname
            if not p.exists():
                continue
            try:
                rows = json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                continue
            for row in rows:
                name = row.get("name") if isinstance(row, dict) else row
                if isinstance(name, str) and name and name not in names:
                    names.append(name)
        _shop_cache = names
    return _shop_cache


def _prepare_image(data: bytes):
    img = Image.open(io.BytesIO(data))
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        bg = Image.new("RGB", img.size, "white")
        bg.paste(img, mask=img.split()[-1])
        img = bg
    else:
        img = img.convert("RGB")
    img.thumbnail((1000, 1000))
    out = io.BytesIO()
    img.save(out, "JPEG", quality=85, optimize=True)
    return out.getvalue(), "image/jpeg"


def _coupon_dict(c: Coupon) -> dict:
    return {
        "id": c.id,
        "title": c.title,
        "platform": c.platform,
        "shop": c.shop,
        "type": c.type,
        "value": c.value,
        "minSpend": c.min_spend,
        "period": c.period,
        "weekdays": c.weekdays,
        "expiry": c.expiry,
        "branches": c.branches,
        "stackable": c.stackable,
        "confidence": c.confidence,
        "note": c.note,
        "upload_id": c.upload_id,
        "image_url": f"/api/coupons/uploads/{c.upload_id}/image" if c.upload_id else None,
    }


class CouponIn(BaseModel):
    title: str | None = None
    platform: str = "未知"
    shop: str | None = None
    type: str = "minus"
    value: float = 0
    minSpend: float = 0
    period: str = "all"
    weekdays: str = "all"
    expiry: str | None = None
    branches: str | None = "全線"
    stackable: bool | None = None
    confidence: str = "high"
    note: str | None = None
    upload_id: int | None = None


def _ocr_enabled() -> bool:
    return os.environ.get("OCR_ENABLED", "1").strip() not in ("0", "false", "False")


@router.post("/ocr")
def ocr_coupon(
    file: UploadFile = File(...),
    engine: str = "auto",
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    if (file.content_type or "").lower() not in ALLOWED:
        raise HTTPException(status_code=400, detail="只支援 JPG、PNG、WEBP")
    if engine not in ("auto", "rapid", "llm"):
        raise HTTPException(status_code=400, detail="engine 只接受 auto、rapid、llm")

    # 已經接了華為雲而且有視覺模型時，預設用雲端讀券（比免費主機的本機 OCR 快）
    if (engine == "auto" and llm.is_maas()
            and os.environ.get("MAAS_VISION_MODEL")):
        engine = "llm"
    raw = file.file.read()
    if len(raw) > MAX_BYTES:
        raise HTTPException(status_code=400, detail="圖片不可超過 5MB")
    try:
        prepared, mime = _prepare_image(raw)
    except Exception:
        raise HTTPException(status_code=400, detail="圖片格式無法讀取")

    upload = CouponUpload(
        user_id=user.id,
        filename=file.filename,
        mime=mime,
        image_data=prepared,
    )
    db.add(upload)
    db.commit()
    db.refresh(upload)

    # 免費層記憶體小，讀券可以整個關掉，只保留上傳與對照
    if not _ocr_enabled():
        info = {
            "error": "此服務未開啟讀券",
            "confidence": "low",
            "coupons": [],
            "note": "圖片已保存。請用下面的欄位手動輸入金額與到期日。",
            "method": "off",
        }
        upload.ocr_json = json.dumps(info, ensure_ascii=False)
        db.commit()
        return {
            "upload_id": upload.id,
            "image_url": f"/api/coupons/uploads/{upload.id}/image",
            "method": "off",
            "elapsed_ms": 0,
            **info,
        }

    started = time.time()
    info = read_coupon(prepared, mime, engine=engine, known_shops=_known_shops())
    elapsed_ms = int((time.time() - started) * 1000)

    upload.ocr_json = json.dumps(info, ensure_ascii=False)
    db.commit()

    return {
        "upload_id": upload.id,
        "image_url": f"/api/coupons/uploads/{upload.id}/image",
        "method": info.get("method", "llm"),
        "elapsed_ms": elapsed_ms,
        **info,
    }


@router.get("/uploads/{upload_id}/image")
def upload_image(
    upload_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    up = db.get(CouponUpload, upload_id)
    if up is None or up.user_id != user.id:
        raise HTTPException(status_code=404, detail="找不到圖片")
    return Response(content=up.image_data, media_type=up.mime)


@router.delete("/uploads/{upload_id}")
def delete_upload(
    upload_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """清除截圖。若已有券引用這張圖，圖片保留（券包要能查看），只回報狀態。"""
    up = db.get(CouponUpload, upload_id)
    if up is None or up.user_id != user.id:
        raise HTTPException(status_code=404, detail="找不到截圖")

    used = (db.query(Coupon)
            .filter(Coupon.upload_id == upload_id, Coupon.user_id == user.id)
            .count())
    if used:
        return {"ok": True, "deleted": False,
                "reason": f"已有 {used} 張券使用這張截圖，圖片保留在券包裡。"}

    db.delete(up)
    db.commit()
    return {"ok": True, "deleted": True}


@router.get("")
def list_coupons(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = (db.query(Coupon)
            .filter(Coupon.user_id == user.id)
            .order_by(Coupon.id.desc())
            .all())
    known = {n for n in _known_shops()}
    items = []
    for c in rows:
        d = _coupon_dict(c)
        d["shop_known"] = bool(not c.shop) or any(
            _fuzzy(c.shop, n) for n in known
        )
        items.append(d)
    return {"items": items}


def _fuzzy(a: str, b: str) -> bool:
    a, b = (a or "").strip(), (b or "").strip()
    if not a or not b:
        return False
    if a == b or a in b or b in a:
        return True
    from difflib import SequenceMatcher

    return SequenceMatcher(None, a, b).ratio() >= 0.75


@router.post("")
def add_coupon(
    body: CouponIn,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    if body.type not in ("minus", "discount"):
        raise HTTPException(status_code=400, detail="券類型必須是滿減或折扣")
    if body.value <= 0:
        raise HTTPException(status_code=400, detail="券數值必須大於 0")
    if body.type == "discount" and body.value >= 1:
        raise HTTPException(status_code=400, detail="折扣請填 0.9 這種格式")

    if body.upload_id is not None:
        up = db.get(CouponUpload, body.upload_id)
        if up is None or up.user_id != user.id:
            raise HTTPException(status_code=404, detail="找不到截圖")

    c = Coupon(
        user_id=user.id,
        upload_id=body.upload_id,
        title=(body.title or "").strip()[:140] or None,
        platform=body.platform,
        shop=body.shop,
        type=body.type,
        value=body.value,
        min_spend=body.minSpend,
        period=body.period,
        weekdays=body.weekdays,
        expiry=body.expiry,
        branches=body.branches,
        stackable=body.stackable,
        confidence=body.confidence,
        note=body.note,
    )
    db.add(c)
    db.commit()
    db.refresh(c)
    return {"ok": True, "coupon": _coupon_dict(c)}


@router.delete("/{coupon_id}")
def delete_coupon(
    coupon_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    c = db.get(Coupon, coupon_id)
    if c is None or c.user_id != user.id:
        raise HTTPException(status_code=404, detail="找不到優惠券")
    upload_id = c.upload_id
    db.delete(c)
    db.flush()

    # 這張截圖沒有其他券使用，就一併刪掉圖片，不留多餘的個人資料
    if upload_id:
        left = (db.query(Coupon)
                .filter(Coupon.upload_id == upload_id, Coupon.user_id == user.id)
                .count())
        if not left:
            up = db.get(CouponUpload, upload_id)
            if up is not None and up.user_id == user.id:
                db.delete(up)

    db.commit()
    return {"ok": True}
