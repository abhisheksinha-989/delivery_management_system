from datetime import timedelta
from typing import TypeVar
from uuid import UUID

from fastapi import HTTPException, status
from passlib.context import CryptContext
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import col

from app.config import app_settings
from app.database.models import DeliveryPartner, Seller
from app.utils import (
    decode_url_safe_token,
    generate_access_token,
    generate_url_safe_token,
    password_fingerprint,
)
from app.worker.tasks import send_email_with_template

from .base import BaseService

UserT = TypeVar("UserT", Seller, DeliveryPartner)

password_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


class UserService(BaseService[UserT]):
    role: str  # "seller" or "partner", also the router prefix

    def __init__(self, model: type[UserT], session: AsyncSession):
        super().__init__(model, session)

    async def _add_user(self, data: dict) -> UserT:
        fields = {k: v for k, v in data.items() if k != "password"}
        fields["email"] = fields["email"].lower()
        duplicate = HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        )

        if await self._get_by_email(fields["email"]):
            raise duplicate

        user = self.model(**fields, password_hash=password_context.hash(data["password"]))

        try:
            user = await self._add(user)
        except IntegrityError:  # two signups at the same moment
            await self.session.rollback()
            raise duplicate

        self._send_verification_email(user)
        return user

    async def verify_email(self, token: str) -> None:
        token_data = decode_url_safe_token(
            token, salt=f"verify-{self.role}", expiry=timedelta(days=1)
        )

        if not token_data:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or expired token",
            )

        user = await self._get(UUID(token_data["id"]))

        if user is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

        user.email_verified = True
        await self._update(user)

    async def _get_by_email(self, email: str) -> UserT | None:
        return await self.session.scalar(
            select(self.model).where(func.lower(col(self.model.email)) == email.lower())
        )

    async def token(self, email: str, password: str) -> str:
        user = await self._get_by_email(email)

        if user is None or not password_context.verify(password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Email or password is incorrect",
                headers={"WWW-Authenticate": "Bearer"},
            )

        if not user.email_verified:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Email not verified",
            )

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

    async def reset_password(self, token: str, password: str) -> bool:
        token_data = decode_url_safe_token(
            token, salt=f"reset-{self.role}", expiry=timedelta(days=1)
        )
        if not token_data:
            return False

        user = await self._get(UUID(token_data["id"]))

        # the link works once: the fingerprint changes with the password
        if user is None or token_data["pv"] != password_fingerprint(user.password_hash):
            return False

        user.password_hash = password_context.hash(password)
        await self._update(user)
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
