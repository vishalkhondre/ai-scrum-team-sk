"""Tests for the booking rules that the HTTP tests do not reach directly."""

from datetime import date, datetime, time, timedelta, timezone

import pytest

import bookings

SLOT_10 = "10:00-12:00"
SLOT_16 = "16:00-18:00"
SLOT_18 = "18:00-20:00"


class FakeClock:
    def __init__(self):
        self.now = datetime(2025, 3, 12, 9, 0, 0)
        self.calls = 0

    def __call__(self):
        self.calls += 1
        return self.now


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def service(clock):
    return bookings.BookingService(clock)


def remaining(service):
    return {item.slot: item.remaining_capacity for item in service.list_slots()}


def test_slot_constants():
    assert bookings.SLOT_CAPACITY == 3
    assert bookings.BOOKING_CUTOFF == time(14, 0)
    assert [(slot.start, slot.end, slot.id) for slot in bookings.SLOTS] == [
        (time(10), time(12), "10:00-12:00"),
        (time(12), time(14), "12:00-14:00"),
        (time(14), time(16), "14:00-16:00"),
        (time(16), time(18), "16:00-18:00"),
        (time(18), time(20), "18:00-20:00"),
    ]


def test_book_returns_active_booking_for_today(service):
    booking = service.book("ORD-1001", SLOT_16)

    assert booking.order_id == "ORD-1001"
    assert booking.slot == SLOT_16
    assert booking.day == date(2025, 3, 12)
    assert booking.status == "active"


@pytest.mark.parametrize(
    "order_id", [" ORD-1001", "ORD-1001 ", "ORD-1001\n", "ORD-\u00c9", "\u0661\u0662"]
)
def test_order_id_is_ascii_and_not_trimmed(service, order_id):
    with pytest.raises(bookings.InvalidOrderIdError):
        service.book(order_id, SLOT_16)

    assert remaining(service)[SLOT_16] == 3


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (bookings.InvalidOrderIdError, "INVALID_ORDER_ID"),
        (bookings.SlotNotFoundError, "SLOT_NOT_FOUND"),
        (bookings.BookingWindowClosedError, "BOOKING_WINDOW_CLOSED"),
        (bookings.SlotAlreadyStartedError, "SLOT_ALREADY_STARTED"),
        (bookings.DuplicateBookingError, "DUPLICATE_BOOKING"),
        (bookings.SlotFullError, "SLOT_FULL"),
        (bookings.BookingNotFoundError, "BOOKING_NOT_FOUND"),
        (bookings.CancellationClosedError, "CANCELLATION_CLOSED"),
    ],
)
def test_errors_carry_code_and_message(error, code):
    exc = error()

    assert isinstance(exc, bookings.BookingError)
    assert exc.code == code
    assert exc.message.strip() != ""
    assert str(exc) == exc.message


def test_order_id_is_checked_before_slot(service):
    with pytest.raises(bookings.InvalidOrderIdError):
        service.book("", "11:00-13:00")


def test_slot_is_checked_before_booking_window(service, clock):
    clock.now = clock.now.replace(hour=14)

    with pytest.raises(bookings.SlotNotFoundError):
        service.book("ORD-1001", "11:00-13:00")


def test_started_slot_is_checked_before_duplicate(service, clock):
    service.book("ORD-1001", SLOT_10)
    clock.now = clock.now.replace(hour=10)

    with pytest.raises(bookings.SlotAlreadyStartedError):
        service.book("ORD-1001", SLOT_10)


def test_booking_from_yesterday_does_not_block_order(service, clock):
    yesterday = service.book("ORD-1001", SLOT_16)
    clock.now += timedelta(days=1)

    today = service.book("ORD-1001", SLOT_16)

    assert today.booking_id != yesterday.booking_id
    assert today.day == date(2025, 3, 13)
    assert remaining(service)[SLOT_16] == 2


def test_active_booking_from_yesterday_cannot_be_cancelled(service, clock):
    booking = service.book("ORD-1001", SLOT_18)
    clock.now += timedelta(days=1)

    with pytest.raises(bookings.CancellationClosedError):
        service.cancel(booking.booking_id)


def test_cancelled_booking_can_be_cancelled_again_after_start(service, clock):
    booking = service.book("ORD-1001", SLOT_16)
    cancelled = service.cancel(booking.booking_id)
    clock.now = clock.now.replace(hour=16)

    assert service.cancel(booking.booking_id) == cancelled
    assert cancelled.booking_id == booking.booking_id
    assert cancelled.status == "cancelled"


def test_aware_clock_uses_its_wall_time(service, clock):
    zone = timezone(timedelta(hours=9))
    clock.now = datetime(2025, 3, 12, 13, 59, 59, tzinfo=zone)
    booking = service.book("ORD-1001", SLOT_16)
    assert booking.day == date(2025, 3, 12)

    clock.now = datetime(2025, 3, 12, 14, 0, 0, tzinfo=zone)
    with pytest.raises(bookings.BookingWindowClosedError):
        service.book("ORD-1002", SLOT_16)

    clock.now = datetime(2025, 3, 12, 15, 59, 59, tzinfo=zone)
    assert service.cancel(booking.booking_id).status == "cancelled"


def test_each_operation_reads_clock_once(service, clock):
    service.list_slots()
    assert clock.calls == 1

    booking = service.book("ORD-1001", SLOT_16)
    assert clock.calls == 2

    service.cancel(booking.booking_id)
    assert clock.calls == 3
