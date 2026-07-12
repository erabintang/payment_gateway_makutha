from fastapi.testclient import TestClient

import main
from main import app

client = TestClient(app)


def setup_function():
    main.bookings.clear()


def test_health_endpoint():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_create_booking_and_block_second_active_booking():
    first_response = client.post(
        "/bookings",
        json={"account_id": 1, "barbershop_id": 1, "hairstyle": "Low Fade", "amount": 120000},
    )
    assert first_response.status_code == 201
    first_payload = first_response.json()
    assert first_payload["status"] == "waiting"

    second_response = client.post(
        "/bookings",
        json={"account_id": 1, "barbershop_id": 1, "hairstyle": "Undercut", "amount": 130000},
    )
    assert second_response.status_code == 409
    assert "booking aktif" in second_response.json()["detail"].lower()


def test_booking_status_update_and_payment_flow():
    response = client.post(
        "/bookings",
        json={"account_id": 2, "barbershop_id": 1, "hairstyle": "Fade", "amount": 150000},
    )
    booking_id = response.json()["id"]

    pay_response = client.post(f"/bookings/{booking_id}/pay")
    assert pay_response.status_code == 200

    status_response = client.post(
        f"/bookings/{booking_id}/status",
        json={"status": "serving"},
    )
    assert status_response.status_code == 200
    assert status_response.json()["status"] == "serving"
