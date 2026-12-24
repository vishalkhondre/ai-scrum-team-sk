"""HTTP tests for the delivery slot API, written from the acceptance criteria."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import Barrier
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import pytest
from fastapi.testclient import TestClient

import main

SLOT_10 = "10:00-12:00"
SLOT_12 = "12:00-14:00"
SLOT_14 = "14:00-16:00"
SLOT_16 = "16:00-18:00"
SLOT_18 = "18:00-20:00"
ALL_SLOTS = [SLOT_10, SLOT_12, SLOT_14, SLOT_16, SLOT_18]
UNKNOWN_BOOKING_ID = "00000000-0000-0000-0000-000000000000"
CLOSED_MESSAGE = "Same-day booking closes at 14:00."


class Api:
    """A fresh application with a clock the test controls."""

    def __init__(self):
        self.now = datetime(2025, 3, 12, 9, 0, 0)
        self.app = main.create_app(clock=lambda: self.now)
        self.client = TestClient(self.app)

    def set_time(self, hour, minute=0, second=0):
        self.now = self.now.replace(hour=hour, minute=minute, second=second)

    def book(self, order_id, slot):
        return self.client.post("/bookings", json={"order_id": order_id, "slot": slot})

    def booked(self, order_id, slot):
        """Book as test setup and return the booking identifier."""
        response = self.book(order_id, slot)
        assert response.status_code == 201, response.text
        return response.json()["booking_id"]

    def fill(self, slot, count, prefix="FILL"):
        return [self.booked(f"{prefix}-{n}", slot) for n in range(count)]

    def cancel(self, booking_id):
        return self.client.post(f"/bookings/{booking_id}/cancel")

    def capacities(self):
        """Remaining capacities in the order returned, after checking the slots."""
        response = self.client.get("/slots")
        assert response.status_code == 200, response.text
        slots = response.json()["slots"]
        assert [item["slot"] for item in slots] == ALL_SLOTS
        return [item["remaining_capacity"] for item in slots]

    def send_together(self, requests):
        """Send (order_id, slot) booking requests at the same time."""
        barrier = Barrier(len(requests))

        def send(request):
            order_id, slot = request
            client = TestClient(self.app)
            barrier.wait(timeout=10)
            return client.post("/bookings", json={"order_id": order_id, "slot": slot})

        with ThreadPoolExecutor(max_workers=len(requests)) as pool:
            return list(pool.map(send, requests))


@pytest.fixture
def api():
    return Api()


def assert_error(response, status, code):
    assert response.status_code == status, response.text
    body = response.json()
    assert set(body) == {"code", "message"}
    assert body["code"] == code
    assert isinstance(body["message"], str)
    assert body["message"].strip() != ""


# US-1: list slots


def test_list_returns_five_empty_slots_in_order(api):
    response = api.client.get("/slots")

    assert response.status_code == 200
    assert response.json() == {
        "slots": [
            {"slot": "10:00-12:00", "remaining_capacity": 3},
            {"slot": "12:00-14:00", "remaining_capacity": 3},
            {"slot": "14:00-16:00", "remaining_capacity": 3},
            {"slot": "16:00-18:00", "remaining_capacity": 3},
            {"slot": "18:00-20:00", "remaining_capacity": 3},
        ]
    }


def test_list_shows_remaining_capacity_and_keeps_full_slot(api):
    api.fill(SLOT_14, 2, prefix="A")
    api.fill(SLOT_16, 3, prefix="B")

    assert api.capacities() == [3, 3, 1, 0, 3]


def test_list_ignores_bookings_from_yesterday(api):
    api.fill(SLOT_18, 3)
    assert api.capacities() == [3, 3, 3, 3, 0]

    api.now += timedelta(days=1)

    assert api.capacities() == [3, 3, 3, 3, 3]


@pytest.mark.parametrize("hour", [14, 23])
def test_list_still_works_after_cutoff(api, hour):
    api.set_time(hour)

    assert api.capacities() == [3, 3, 3, 3, 3]


# US-2: book a slot


def test_book_returns_created_booking(api):
    response = api.book("ORD-1001", SLOT_16)

    assert response.status_code == 201
    body = response.json()
    booking_id = body.pop("booking_id")
    assert isinstance(booking_id, str)
    assert booking_id.strip() != ""
    assert body == {"order_id": "ORD-1001", "slot": SLOT_16, "status": "active"}


def test_booking_reduces_only_its_slot_capacity(api):
    api.booked("ORD-1001", SLOT_16)

    assert api.capacities() == [3, 3, 3, 2, 3]


def test_two_orders_get_different_booking_ids(api):
    first = api.book("ORD-1001", SLOT_16)
    second = api.book("ORD-1002", SLOT_16)

    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["booking_id"] != second.json()["booking_id"]


# US-3: invalid requests


def test_unknown_slot_is_rejected(api):
    assert_error(api.book("ORD-1001", "11:00-13:00"), 404, "SLOT_NOT_FOUND")

    assert api.capacities() == [3, 3, 3, 3, 3]
    # The order was not recorded as booked either.
    assert api.book("ORD-1001", SLOT_16).status_code == 201


@pytest.mark.parametrize(
    "body",
    [
        {"order_id": "ORD-1001"},
        {"order_id": "ORD-1001", "slot": None},
        {"order_id": "ORD-1001", "slot": 16},
        {"order_id": "ORD-1001", "slot": [SLOT_16]},
        {"order_id": "ORD-1001", "slot": ""},
        {"order_id": "ORD-1001", "slot": " 16:00-18:00"},
    ],
)
def test_missing_or_malformed_slot_is_not_found(api, body):
    assert_error(api.client.post("/bookings", json=body), 404, "SLOT_NOT_FOUND")

    assert api.capacities() == [3, 3, 3, 3, 3]


@pytest.mark.parametrize(
    "body",
    [
        {"slot": SLOT_16},
        {"order_id": None, "slot": SLOT_16},
        {"order_id": "", "slot": SLOT_16},
        {"order_id": "   ", "slot": SLOT_16},
    ],
    ids=["missing", "null", "empty", "three-spaces"],
)
def test_missing_or_blank_order_id_is_rejected(api, body):
    assert_error(api.client.post("/bookings", json=body), 422, "INVALID_ORDER_ID")

    assert api.capacities() == [3, 3, 3, 3, 3]


@pytest.mark.parametrize(
    "order_id",
    ["ORD 1001", "ORD_1001!", "A" * 65],
    ids=["space", "punctuation", "65-characters"],
)
def test_malformed_order_id_is_rejected(api, order_id):
    assert_error(api.book(order_id, SLOT_16), 422, "INVALID_ORDER_ID")

    assert api.capacities() == [3, 3, 3, 3, 3]


@pytest.mark.parametrize("order_id", [1001, True, ["ORD-1001"], {"id": "ORD-1001"}])
def test_non_string_order_id_is_rejected(api, order_id):
    assert_error(api.book(order_id, SLOT_16), 422, "INVALID_ORDER_ID")

    assert api.capacities() == [3, 3, 3, 3, 3]


@pytest.mark.parametrize("content", ["", "{", "[]", '"ORD-1001"', "null"])
def test_unreadable_body_is_rejected_in_error_format(api, content):
    response = api.client.post(
        "/bookings", content=content, headers={"Content-Type": "application/json"}
    )

    assert_error(response, 422, "INVALID_ORDER_ID")
    assert api.capacities() == [3, 3, 3, 3, 3]


def test_shortest_and_longest_order_ids_are_accepted(api):
    shortest = api.book("A", SLOT_16)
    longest = api.book("A" * 64, SLOT_16)

    assert shortest.status_code == 201
    assert shortest.json()["order_id"] == "A"
    assert longest.status_code == 201
    assert longest.json()["order_id"] == "A" * 64


# US-4: booking window


def test_booking_one_second_before_cutoff_succeeds(api):
    api.set_time(13, 59, 59)

    assert api.book("ORD-1001", SLOT_16).status_code == 201


def test_booking_at_cutoff_is_rejected(api):
    api.set_time(14)

    response = api.book("ORD-1001", SLOT_16)

    assert_error(response, 409, "BOOKING_WINDOW_CLOSED")
    assert response.json()["message"] == CLOSED_MESSAGE
    assert api.capacities() == [3, 3, 3, 3, 3]


def test_cutoff_error_comes_before_started_error(api):
    api.set_time(14)

    assert_error(api.book("ORD-1001", SLOT_12), 409, "BOOKING_WINDOW_CLOSED")


def test_booking_one_second_before_slot_start_succeeds(api):
    api.set_time(9, 59, 59)

    assert api.book("ORD-1001", SLOT_10).status_code == 201


def test_booking_at_slot_start_is_rejected(api):
    api.set_time(10)

    assert_error(api.book("ORD-1001", SLOT_10), 409, "SLOT_ALREADY_STARTED")

    assert api.capacities() == [3, 3, 3, 3, 3]
    # The order was not recorded as booked either.
    assert api.book("ORD-1001", SLOT_16).status_code == 201


# US-5: slot capacity


def test_third_booking_fills_slot(api):
    api.fill(SLOT_16, 2)

    assert api.book("ORD-1003", SLOT_16).status_code == 201
    assert api.capacities() == [3, 3, 3, 0, 3]


def test_fourth_booking_is_rejected(api):
    api.fill(SLOT_16, 3)

    assert_error(api.book("ORD-1004", SLOT_16), 409, "SLOT_FULL")
    assert api.capacities() == [3, 3, 3, 0, 3]


def test_full_slot_does_not_block_other_slot(api):
    api.fill(SLOT_16, 3)

    assert api.book("ORD-1004", SLOT_18).status_code == 201
    assert api.capacities() == [3, 3, 3, 0, 2]


def test_simultaneous_bookings_never_overfill_slot(api):
    responses = api.send_together([(f"ORD-{n}", SLOT_16) for n in range(10)])

    accepted = [r for r in responses if r.status_code == 201]
    rejected = [r for r in responses if r.status_code != 201]
    assert len(accepted) == 3
    assert len({r.json()["booking_id"] for r in accepted}) == 3
    assert len(rejected) == 7
    for response in rejected:
        assert_error(response, 409, "SLOT_FULL")
    assert api.capacities() == [3, 3, 3, 0, 3]


# US-6: one active booking per order


def test_duplicate_booking_in_same_slot_is_rejected(api):
    api.booked("ORD-1001", SLOT_16)

    assert_error(api.book("ORD-1001", SLOT_16), 409, "DUPLICATE_BOOKING")
    assert api.capacities() == [3, 3, 3, 2, 3]


def test_duplicate_booking_in_other_slot_is_rejected(api):
    api.booked("ORD-1001", SLOT_16)

    assert_error(api.book("ORD-1001", SLOT_18), 409, "DUPLICATE_BOOKING")
    assert api.capacities() == [3, 3, 3, 2, 3]


def test_duplicate_error_comes_before_full_error(api):
    api.booked("ORD-1001", SLOT_16)
    api.fill(SLOT_18, 3)

    assert_error(api.book("ORD-1001", SLOT_18), 409, "DUPLICATE_BOOKING")


def test_simultaneous_bookings_for_one_order_create_one_booking(api):
    responses = api.send_together([("ORD-1001", slot) for slot in ALL_SLOTS])

    rejected = [r for r in responses if r.status_code != 201]
    assert len(responses) - len(rejected) == 1
    assert len(rejected) == 4
    for response in rejected:
        assert_error(response, 409, "DUPLICATE_BOOKING")
    assert sum(api.capacities()) == 14


# US-7: cancel


def test_cancel_frees_a_place(api):
    api.fill(SLOT_16, 2)
    booking_id = api.booked("ORD-1001", SLOT_16)

    response = api.cancel(booking_id)

    assert response.status_code == 200
    assert response.json() == {
        "booking_id": booking_id,
        "order_id": "ORD-1001",
        "slot": SLOT_16,
        "status": "cancelled",
    }
    assert api.capacities() == [3, 3, 3, 1, 3]


def test_freed_place_can_be_booked_by_another_order(api):
    api.fill(SLOT_16, 2)
    assert api.cancel(api.booked("ORD-1001", SLOT_16)).status_code == 200

    assert api.book("ORD-1004", SLOT_16).status_code == 201
    assert api.capacities() == [3, 3, 3, 0, 3]


def test_order_can_book_again_after_cancelling(api):
    cancelled_id = api.booked("ORD-1001", SLOT_16)
    assert api.cancel(cancelled_id).status_code == 200

    response = api.book("ORD-1001", SLOT_18)

    assert response.status_code == 201
    assert response.json()["booking_id"] != cancelled_id
    assert api.capacities() == [3, 3, 3, 3, 2]


def test_cancelling_twice_frees_only_one_place(api):
    booking_id = api.fill(SLOT_16, 3)[0]
    first = api.cancel(booking_id)
    assert first.status_code == 200
    assert api.capacities() == [3, 3, 3, 1, 3]

    second = api.cancel(booking_id)

    assert second.status_code == 200
    assert second.json() == first.json()
    assert second.json()["status"] == "cancelled"
    assert api.capacities() == [3, 3, 3, 1, 3]


@pytest.mark.parametrize("booking_id", [UNKNOWN_BOOKING_ID, "not-a-uuid"])
def test_cancelling_unknown_booking_is_rejected(api, booking_id):
    api.booked("ORD-1001", SLOT_16)

    assert_error(api.cancel(booking_id), 404, "BOOKING_NOT_FOUND")
    assert api.capacities() == [3, 3, 3, 2, 3]


def test_cancel_one_second_before_slot_start_succeeds(api):
    booking_id = api.booked("ORD-1001", SLOT_16)
    api.set_time(15, 59, 59)

    response = api.cancel(booking_id)

    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"
    assert api.capacities() == [3, 3, 3, 3, 3]


def test_cancel_at_slot_start_is_rejected(api):
    booking_id = api.booked("ORD-1001", SLOT_16)
    api.set_time(16)

    assert_error(api.cancel(booking_id), 409, "CANCELLATION_CLOSED")
    assert api.capacities() == [3, 3, 3, 2, 3]


# Application set-up


def test_apps_do_not_share_bookings(api):
    api.booked("ORD-1001", SLOT_16)

    assert Api().capacities() == [3, 3, 3, 3, 3]


def test_business_clock_uses_configured_time_zone(monkeypatch):
    monkeypatch.setenv("BUSINESS_TIMEZONE", "Asia/Tokyo")
    zone = ZoneInfo("Asia/Tokyo")

    before = datetime.now(zone).replace(tzinfo=None)
    actual = main.business_clock().replace(tzinfo=None)
    after = datetime.now(zone).replace(tzinfo=None)

    assert before <= actual <= after


@pytest.mark.parametrize("value", [None, ""], ids=["unset", "empty"])
def test_business_clock_defaults_to_local_time(monkeypatch, value):
    if value is None:
        monkeypatch.delenv("BUSINESS_TIMEZONE", raising=False)
    else:
        monkeypatch.setenv("BUSINESS_TIMEZONE", value)

    before = datetime.now()
    actual = main.business_clock().replace(tzinfo=None)
    after = datetime.now()

    assert before <= actual <= after


def test_business_clock_rejects_unknown_time_zone(monkeypatch):
    monkeypatch.setenv("BUSINESS_TIMEZONE", "Nowhere/Unknown")

    with pytest.raises(ZoneInfoNotFoundError):
        main.business_clock()
