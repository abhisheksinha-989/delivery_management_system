import logging
from datetime import timedelta
from typing import TypeVar
from uuid import UUID

from passlib.context import CryptContext
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import col

from app.config import app_settings
from app.core.exceptions import (
    BadCredentials,
    EmailAlreadyRegistered,
    EmailNotVerified,
    EntityNotFound,
    InvalidLinkToken,
)
from app.database.models import DeliveryPartner, Seller
from app.utils import (
    decode_url_safe_token,
    generate_access_token,
    generate_url_safe_token,
    password_fingerprint,
)
from app.worker.tasks import send_email_with_template

from .base import BaseService

logger = logging.getLogger(__name__)

UserT = TypeVar("UserT", Seller, DeliveryPartner)

password_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


class UserService(BaseService[UserT]):
    """Signup, login and password stuff, same for sellers and partners."""

    role: str  # "seller" or "partner", also the router prefix

    def __init__(self, model: type[UserT], session: AsyncSession):
        super().__init__(model, session)

    async def _add_user(self, data: dict) -> UserT:
        fields = {k: v for k, v in data.items() if k != "password"}
        fields["email"] = fields["email"].lower()

        if await self._get_by_email(fields["email"]):
            raise EmailAlreadyRegistered()

        user = self.model(**fields, password_hash=password_context.hash(data["password"]))

        try:
            user = await self._add(user)
        except IntegrityError:  # two signups at the same moment
            await self.session.rollback()
            raise EmailAlreadyRegistered()

        logger.info("New %s signed up: %s", self.role, user.id)
        self._send_verification_email(user)
        return user

    async def verify_email(self, token: str) -> None:
        token_data = decode_url_safe_token(
            token, salt=f"verify-{self.role}", expiry=timedelta(days=1)
        )

        if not token_data:
            raise InvalidLinkToken()

        user = await self._get(UUID(token_data["id"]))

        if user is None:
            raise EntityNotFound("User not found")

        user.email_verified = True
        await self._update(user)
        logger.info("%s %s verified their email", self.role, user.id)

    async def _get_by_email(self, email: str) -> UserT | None:
        return await self.session.scalar(
            select(self.model).where(func.lower(col(self.model.email)) == email.lower())
        )

    async def token(self, email: str, password: str) -> str:
        user = await self._get_by_email(email)

        if user is None or not password_context.verify(password, user.password_hash):
            raise BadCredentials()

        if not user.email_verified:
            raise EmailNotVerified()

        logger.info("%s %s logged in", self.role, user.id)
        return generate_access_token(
            data={
                "user": {"name": user.name, "id": str(user.id)},
                "role": self.role,
                "pv": password_fingerprint(user.password_hash),
            }
        )

    async def send_password_reset_link(self, email: str) -> None:
        user = await self._get_by_email(email)

        if user is None:
            return  # don't reveal whether the email is registered

        token = generate_url_safe_token(
            {"id": str(user.id), "pv": password_fingerprint(user.password_hash)},
            salt=f"reset-{self.role}",
        )

        send_email_with_template.delay(
            recipients=[user.email],
            subject="FastShip Account Password Reset",
            context={
                "username": user.name,
                "reset_url": (
                    f"http://{app_settings.APP_DOMAIN}/"
                    f"{self.role}/reset_password_form?token={token}"
                ),
            },
            template_name="mail_password_reset.html",
        )
        logger.info("Password reset requested for %s %s", self.role, user.id)

    async def reset_password(self, token: str, password: str) -> bool:
        token_data = decode_url_safe_token(
            token, salt=f"reset-{self.role}", expiry=timedelta(days=1)
        )
        if not token_data:
            logger.warning("Bad or expired %s reset link", self.role)
            return False

        user = await self._get(UUID(token_data["id"]))

        # the link works once: the fingerprint changes with the password
        if user is None or token_data["pv"] != password_fingerprint(user.password_hash):
            logger.warning("Used or stale %s reset link", self.role)
            return False

        user.password_hash = password_context.hash(password)
        await self._update(user)
        logger.info("Password changed for %s %s", self.role, user.id)
        return True

    def _send_verification_email(self, user: UserT) -> None:
        token = generate_url_safe_token({"id": str(user.id)}, salt=f"verify-{self.role}")

        send_email_with_template.delay(
            recipients=[user.email],
            subject="Verify your account with FastShip.",
            context={
                "username": user.name,
                "verification_url": (
                    f"http://{app_settings.APP_DOMAIN}/{self.role}/verify?token={token}"
                ),
            },
            template_name="mail_email_verify.html",
        )

    async def resend_verification(self, email: str) -> None:
        user = await self._get_by_email(email)

        # stay silent so nobody can probe which emails are registered
        if user is None or user.email_verified:
            return

        self._send_verification_email(user)
