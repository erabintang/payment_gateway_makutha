import os
import random
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
import uvicorn

app = FastAPI(title="Makutha Backend", version="1.0.0")

XENDIT_SECRET_KEY = "xnd_development_MQaUlTifzpnNjGOR8vILDUzS9iqsdiSOWO3vtNgV3K5f2EoULbwsa5bIkK"
XENDIT_PUBLIC_KEY = "xnd_public_development_tSPsVqFxOxL7s7yffHJdVuGYKBVY2lCjFEFSzJ4TbLiyM02HGI8RW7OzHY0QtjN"


def get_payment_keys() -> Dict[str, str]:
    return {
        "secret_key": os.getenv("XENDIT_SECRET_KEY", XENDIT_SECRET_KEY),
        "public_key": os.getenv("XENDIT_PUBLIC_KEY", XENDIT_PUBLIC_KEY),
    }


accounts: Dict[int, Dict[str, object]] = {
    1: {
        "id": 1,
        "name": "Binta",
        "email": "binta@example.com",
        "phone": "081234567890",
        "address": "Jakarta",
        "package_name": "Paket Premium",
        "price": 150000,
    },
    2: {
        "id": 2,
        "name": "Rina",
        "email": "rina@example.com",
        "phone": "081298765432",
        "address": "Bandung",
        "package_name": "Paket Basic",
        "price": 100000,
    },
}

barbershops: Dict[int, Dict[str, object]] = {
    1: {
        "id": 1,
        "name": "Makutha Barber",
        "status": "open",
        "rating": 4.8,
        "address": "Jakarta Pusat",
    }
}

bookings: Dict[int, Dict[str, object]] = {}


class BookingCreate(BaseModel):
    account_id: int
    barbershop_id: int
    hairstyle: str
    amount: int = Field(gt=0)


class BookingStatusUpdate(BaseModel):
    status: str


class PaymentWebhook(BaseModel):
    order_id: str
    transaction_status: str
    fraud_status: Optional[str] = None


class AIResultPayload(BaseModel):
    booking_id: int
    image_url: Optional[str] = None
    success: bool


def generate_billing_code(account_id: int) -> str:
    current = datetime.now().strftime("%Y%m")
    random_suffix = random.randint(1000, 9999)
    return f"INV-{account_id}-{current}-{random_suffix}"


@app.get("/")
def root() -> Dict[str, object]:
    return {
        "message": "Backend Makutha siap",
        "docs": "/docs",
        "health": "/health",
    }


@app.get("/health")
def health() -> Dict[str, str]:
    return {"status": "ok"}


@app.get("/accounts/{account_id}")
def get_account(account_id: int) -> Dict[str, object]:
    account = accounts.get(account_id)
    if not account:
        raise HTTPException(status_code=404, detail="Akun tidak ditemukan")
    return account


@app.get("/barbershops")
def list_barbershops() -> List[Dict[str, object]]:
    return list(barbershops.values())


@app.get("/bookings/{account_id}")
def get_bookings(account_id: int) -> List[Dict[str, object]]:
    if account_id not in accounts:
        raise HTTPException(status_code=404, detail="Akun tidak ditemukan")
    return [booking for booking in bookings.values() if int(booking["account_id"]) == account_id]


@app.post("/bookings", status_code=201)
def create_booking(payload: BookingCreate) -> Dict[str, object]:
    if payload.account_id not in accounts:
        raise HTTPException(status_code=404, detail="Akun tidak ditemukan")
    if payload.barbershop_id not in barbershops:
        raise HTTPException(status_code=404, detail="Barbershop tidak ditemukan")

    active_booking = next(
        (booking for booking in bookings.values() if int(booking["account_id"]) == payload.account_id and booking["status"] in {"waiting", "serving"}),
        None,
    )
    if active_booking:
        raise HTTPException(status_code=409, detail="User sudah punya booking aktif, selesaikan booking sebelumnya")

    booking_id = len(bookings) + 1
    booking = {
        "id": booking_id,
        "account_id": payload.account_id,
        "barbershop_id": payload.barbershop_id,
        "hairstyle": payload.hairstyle,
        "amount": payload.amount,
        "dp": min(payload.amount // 10, 10000),
        "ai_fee": 2000,
        "total": payload.amount,
        "billing_code": generate_billing_code(payload.account_id),
        "queue_number": 7,
        "estimate_minutes": 90,
        "status": "waiting",
        "payment_status": "pending",
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }
    bookings[booking_id] = booking
    return booking


@app.post("/bookings/{booking_id}/pay")
def pay_booking(booking_id: int) -> Dict[str, object]:
    booking = bookings.get(booking_id)
    if not booking:
        raise HTTPException(status_code=404, detail="Booking tidak ditemukan")
    if booking["payment_status"] == "paid":
        raise HTTPException(status_code=400, detail="Booking sudah dibayar")

    booking["payment_status"] = "paid"
    payment_keys = get_payment_keys()
    return {
        "booking_id": booking_id,
        "message": "Pembayaran berhasil",
        "redirect_url": f"/ai-generate/{booking_id}",
        "token": f"token-{booking_id}",
        "gateway": {
            "provider": "xendit",
            "public_key": payment_keys["public_key"],
            "secret_key_configured": bool(payment_keys["secret_key"]),
        },
    }


@app.post("/bookings/{booking_id}/status")
def update_booking_status(booking_id: int, payload: BookingStatusUpdate) -> Dict[str, object]:
    booking = bookings.get(booking_id)
    if not booking:
        raise HTTPException(status_code=404, detail="Booking tidak ditemukan")

    booking["status"] = payload.status
    return booking


@app.post("/payments/webhook")
def payment_webhook(payload: PaymentWebhook) -> Dict[str, object]:
    for booking in bookings.values():
        if booking["billing_code"] == payload.order_id:
            if payload.transaction_status in {"settlement", "capture"}:
                booking["payment_status"] = "paid"
            elif payload.transaction_status in {"cancel", "deny", "expire"}:
                booking["payment_status"] = "failed"
            else:
                booking["payment_status"] = "pending"
            return {"status": "ok", "billing_code": payload.order_id, "payment_status": booking["payment_status"]}

    raise HTTPException(status_code=404, detail="Order ID tidak ditemukan")


@app.post("/ai/generate")
def ai_generate(payload: AIResultPayload) -> Dict[str, object]:
    booking = bookings.get(payload.booking_id)
    if not booking:
        raise HTTPException(status_code=404, detail="Booking tidak ditemukan")

    if payload.success:
        booking["ai_status"] = "success"
        booking["status"] = "waiting"
        return {"booking_id": payload.booking_id, "message": "AI berhasil", "status": "waiting"}

    booking["ai_status"] = "failed"
    booking["status"] = "waiting"
    return {"booking_id": payload.booking_id, "message": "AI gagal, fee menjadi DP", "status": "waiting"}


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=False)
