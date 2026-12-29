import logging

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)


class FastShipError(Exception):
    """Base exception for all exceptions in fastship api"""

    # status code returned when this exception is handled
    status = status.HTTP_400_BAD_REQUEST


class EntityNotFound(FastShipError):
    """Entity not found in database"""

    status = status.HTTP_404_NOT_FOUND


class ClientNotAuthorized(FastShipError):
    """Client is not authorized to perform the action"""

    status = status.HTTP_403_FORBIDDEN


class NothingToUpdate(FastShipError):
    """No data provided to update"""


class BadCredentials(FastShipError):
    """User email or password is incorrect"""

    status = status.HTTP_401_UNAUTHORIZED


class InvalidToken(FastShipError):
    """Access token is invalid or expired"""

    status = status.HTTP_401_UNAUTHORIZED


class InvalidLinkToken(FastShipError):
    """Link is invalid or expired"""


class EmailAlreadyRegistered(FastShipError):
    """An account with this email already exists"""

    status = status.HTTP_409_CONFLICT


class EmailNotVerified(FastShipError):
    """Please verify your email before logging in"""

    status = status.HTTP_403_FORBIDDEN


class MissingZipCode(FastShipError):
    """A zip code is required for this action"""


class DeliveryPartnerNotAvailable(FastShipError):
    """Delivery partner/s do not service the destination"""

    status = status.HTTP_406_NOT_ACCEPTABLE


class DeliveryPartnerCapacityExceeded(FastShipError):
    """Delivery partner has reached their max handling capacity"""

    status = status.HTTP_406_NOT_ACCEPTABLE


class InvalidStatusTransition(FastShipError):
    """Shipment cannot move to this status"""

    status = status.HTTP_409_CONFLICT


class VerificationCodeRequired(FastShipError):
    """Verification code is required to mark the shipment delivered"""


class InvalidVerificationCode(FastShipError):
    """Verification code is incorrect or expired"""


class TooManyAttempts(FastShipError):
    """Too many verification attempts"""

    status = status.HTTP_429_TOO_MANY_REQUESTS


class ShipmentNotDelivered(FastShipError):
    """Shipment has not been delivered yet"""

    status = status.HTTP_409_CONFLICT


class ReviewAlreadySubmitted(FastShipError):
    """A review was already submitted for this shipment"""

    status = status.HTTP_409_CONFLICT


class TagNotOnShipment(FastShipError):
    """Shipment does not have this tag"""

    status = status.HTTP_404_NOT_FOUND


def add_exception_handlers(app: FastAPI):
    # registering the base class also covers every subclass
    @app.exception_handler(FastShipError)
    def fastship_error_handler(request: Request, exception: FastShipError):
        # path only, the query string can carry tokens
        logger.warning(
            "%s on %s %s", type(exception).__name__, request.method, request.url.path
        )
        return JSONResponse(
            status_code=exception.status,
            # custom message if one was passed, else the docstring
            content={"detail": str(exception) or type(exception).__doc__},
        )

    # uvicorn already prints the traceback, we just hide it from the client
    @app.exception_handler(status.HTTP_500_INTERNAL_SERVER_ERROR)
    def internal_server_error_handler(request: Request, exception: Exception):
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "Something went wrong..."},
        )
