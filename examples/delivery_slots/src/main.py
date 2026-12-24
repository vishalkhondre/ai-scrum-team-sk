"""HTTP API for listing, booking and cancelling same-day delivery slots.

Bookings are held in memory, so run one worker process only:
uvicorn main:app --app-dir src
"""

import os
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel

import bookings

_DEFAULT_ERROR_STATUS = 409
_ERROR_STATUS: dict[str, int] = {
    bookings.InvalidOrderIdError.code: 422,
    bookings.SlotNotFoundError.code: 404,
    bookings.BookingNotFoundError.code: 404,
}


class BookingRequest(BaseModel):
    """A booking request. BookingService validates the values, not this model."""

    order_id: Any = None
    slot: Any = None


class SlotResponse(BaseModel):
    slot: str
    remaining_capacity: int


class SlotListResponse(BaseModel):
    slots: list[SlotResponse]


class BookingResponse(BaseModel):
    booking_id: str
    order_id: str
    slot: str
    status: str


class ErrorResponse(BaseModel):
    code: str
    message: str


def business_clock() -> datetime:
    """Return the current time in BUSINESS_TIMEZONE, or server local time if unset."""
    zone_name = os.environ.get("BUSINESS_TIMEZONE")
    if not zone_name:
        return datetime.now()
    return datetime.now(ZoneInfo(zone_name))


def _error_response(error: bookings.BookingError) -> JSONResponse:
    return JSONResponse(
        status_code=_ERROR_STATUS.get(error.code, _DEFAULT_ERROR_STATUS),
        content={"code": error.code, "message": error.message},
    )


def _booking_response(booking: bookings.Booking) -> BookingResponse:
    return BookingResponse(
        booking_id=booking.booking_id,
        order_id=booking.order_id,
        slot=booking.slot,
        status=booking.status,
    )


def create_app(clock: bookings.Clock = business_clock) -> FastAPI:
    """Create an application with its own, initially empty, set of bookings."""
    service = bookings.BookingService(clock)
    app = FastAPI(title="Same-day delivery slots")

    @app.exception_handler(bookings.BookingError)
    def handle_booking_error(
        _request: Request, error: bookings.BookingError
    ) -> JSONResponse:
        return _error_response(error)

    # FastAPI reports most unusable bodies as a RequestValidationError, but some,
    # such as invalid UTF-8, as a plain 400. Neither carries an order identifier.
    @app.exception_handler(400)
    @app.exception_handler(RequestValidationError)
    def handle_unreadable_body(_request: Request, _error: Exception) -> JSONResponse:
        return _error_response(bookings.InvalidOrderIdError())

    @app.get("/slots")
    def list_slots() -> SlotListResponse:
        return SlotListResponse(
            slots=[
                SlotResponse(
                    slot=item.slot, remaining_capacity=item.remaining_capacity
                )
                for item in service.list_slots()
            ]
        )

    @app.post(
        "/bookings",
        status_code=201,
        responses={
            404: {"model": ErrorResponse},
            409: {"model": ErrorResponse},
            422: {"model": ErrorResponse},
        },
    )
    def book_slot(request: BookingRequest) -> BookingResponse:
        return _booking_response(service.book(request.order_id, request.slot))

    @app.post(
        "/bookings/{booking_id}/cancel",
        responses={404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
    )
    def cancel_booking(booking_id: str) -> BookingResponse:
        return _booking_response(service.cancel(booking_id))

    return app


app: FastAPI = create_app()
