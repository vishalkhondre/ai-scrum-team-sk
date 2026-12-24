"""Delivery slot rules and an in-memory, thread-safe booking store."""

import re
import uuid
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date, datetime, time
from threading import Lock
from typing import ClassVar

SLOT_CAPACITY: int = 3
BOOKING_CUTOFF: time = time(14, 0)

# Returns the current time in the business time zone. Naive and aware values are
# both accepted; only the date and wall-clock time are used.
Clock = Callable[[], datetime]

_ACTIVE = "active"
_CANCELLED = "cancelled"
_ORDER_ID_PATTERN = re.compile(r"[A-Za-z0-9-]{1,64}")


@dataclass(frozen=True)
class Slot:
    """A daily delivery slot."""

    start: time
    end: time

    @property
    def id(self) -> str:
        """The slot's times, for example "10:00-12:00"."""
        return f"{self.start:%H:%M}-{self.end:%H:%M}"


SLOTS: tuple[Slot, ...] = (
    Slot(time(10), time(12)),
    Slot(time(12), time(14)),
    Slot(time(14), time(16)),
    Slot(time(16), time(18)),
    Slot(time(18), time(20)),
)
_SLOTS_BY_ID: dict[str, Slot] = {slot.id: slot for slot in SLOTS}


@dataclass(frozen=True)
class SlotAvailability:
    """How many more bookings a slot can take today."""

    slot: str
    remaining_capacity: int


@dataclass(frozen=True)
class Booking:
    """A booking of one slot, on one day, for one order."""

    booking_id: str
    order_id: str
    slot: str
    day: date
    status: str


class BookingError(Exception):
    """Base class for broken booking rules. Subclasses set the code and message."""

    code: ClassVar[str] = "BOOKING_ERROR"
    message: ClassVar[str] = "The booking request could not be completed."

    def __init__(self) -> None:
        super().__init__(self.message)


class InvalidOrderIdError(BookingError):
    code = "INVALID_ORDER_ID"
    message = (
        "The order identifier must be 1 to 64 characters, "
        "using only letters, digits and hyphens."
    )


class SlotNotFoundError(BookingError):
    code = "SLOT_NOT_FOUND"
    message = "The requested delivery slot does not exist."


class BookingWindowClosedError(BookingError):
    code = "BOOKING_WINDOW_CLOSED"
    message = f"Same-day booking closes at {BOOKING_CUTOFF:%H:%M}."


class SlotAlreadyStartedError(BookingError):
    code = "SLOT_ALREADY_STARTED"
    message = "The requested delivery slot has already started."


class DuplicateBookingError(BookingError):
    code = "DUPLICATE_BOOKING"
    message = "The order already has an active booking for today."


class SlotFullError(BookingError):
    code = "SLOT_FULL"
    message = "The requested delivery slot is full."


class BookingNotFoundError(BookingError):
    code = "BOOKING_NOT_FOUND"
    message = "No booking exists with this identifier."


class CancellationClosedError(BookingError):
    code = "CANCELLATION_CLOSED"
    message = "The booking can no longer be cancelled because its slot has started."


class BookingService:
    """Lists, books and cancels delivery slots.

    Each public method holds one lock from reading the clock to storing the
    result, so the booking limits also hold for simultaneous calls.
    """

    def __init__(self, clock: Clock) -> None:
        self._clock = clock
        self._lock = Lock()
        self._bookings: dict[str, Booking] = {}

    def list_slots(self) -> list[SlotAvailability]:
        """Return today's slots in start-time order with their remaining capacity."""
        with self._lock:
            active = self._active_bookings(self._clock().date())
            return [
                SlotAvailability(
                    slot=slot.id,
                    remaining_capacity=SLOT_CAPACITY - _count_in_slot(active, slot),
                )
                for slot in SLOTS
            ]

    def book(self, order_id: object, slot_id: object) -> Booking:
        """Book one of today's slots for an order.

        The order of the checks decides which error a caller gets when a request
        breaks more than one rule.
        """
        with self._lock:
            now = self._clock()
            if not isinstance(order_id, str) or not _ORDER_ID_PATTERN.fullmatch(order_id):
                raise InvalidOrderIdError()
            slot = _SLOTS_BY_ID.get(slot_id) if isinstance(slot_id, str) else None
            if slot is None:
                raise SlotNotFoundError()
            if now.time() >= BOOKING_CUTOFF:
                raise BookingWindowClosedError()
            if now.time() >= slot.start:
                raise SlotAlreadyStartedError()

            active = self._active_bookings(now.date())
            if any(booking.order_id == order_id for booking in active):
                raise DuplicateBookingError()
            if _count_in_slot(active, slot) >= SLOT_CAPACITY:
                raise SlotFullError()

            booking = Booking(
                booking_id=str(uuid.uuid4()),
                order_id=order_id,
                slot=slot.id,
                day=now.date(),
                status=_ACTIVE,
            )
            self._bookings[booking.booking_id] = booking
            return booking

    def cancel(self, booking_id: str) -> Booking:
        """Cancel a booking before its slot starts.

        Cancelling a booking that is already cancelled returns it unchanged.
        """
        with self._lock:
            now = self._clock()
            booking = self._bookings.get(booking_id)
            if booking is None:
                raise BookingNotFoundError()
            if booking.status == _CANCELLED:
                return booking
            slot_start = _SLOTS_BY_ID[booking.slot].start
            if (now.date(), now.time()) >= (booking.day, slot_start):
                raise CancellationClosedError()

            cancelled = replace(booking, status=_CANCELLED)
            self._bookings[booking_id] = cancelled
            return cancelled

    def _active_bookings(self, day: date) -> list[Booking]:
        """Return the active bookings for a day. The caller must hold the lock."""
        return [
            booking
            for booking in self._bookings.values()
            if booking.day == day and booking.status == _ACTIVE
        ]


def _count_in_slot(bookings: list[Booking], slot: Slot) -> int:
    return sum(booking.slot == slot.id for booking in bookings)
