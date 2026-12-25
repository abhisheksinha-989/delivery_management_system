from datetime import timedelta
from typing import TypeVar
from uuid import UUID

from fastapi import BackgroundTasks, HTTPException, status
from passlib.context import CryptContext
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import col

from app.config import app_settings
from app.database.models import DeliveryPartner, Seller
from app.services.notification import NotificationService
from app.utils import (
    decode_url_safe_token,
    generate_access_token,
    generate_url_safe_token,
)

from .base import BaseService

UserT = TypeVar("UserT", Seller, DeliveryPartner)

password_context = CryptContext(
    schemes=["bcrypt"],
    deprecated="auto",
)


class UserService(BaseService[UserT]):
    def __init__(
        self,
        model: type[UserT],
        session: AsyncSession,
        tasks: BackgroundTasks,
    ):
        super().__init__(model, session)
        self.notification_service = NotificationService(tasks)

    async def _add_user(self, data: dict, router_prefix: str) -> UserT:
        fields = {k: v for k, v in data.items() if k != "password"}
        user = self.model(
            **fields,
            password_hash=password_context.hash(data["password"]),
        )

        user = await self._add(user)

        await self._send_verification_email(user, router_prefix)

        return user

    async def verify_email(self, token: str) -> None:
        token_data = decode_url_safe_token(token, expiry=timedelta(days=1))

        if not token_data:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or expired token",
            )

        user = await self._get(UUID(token_data["id"]))

        if user is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found",
            )

        user.email_verified = True
        await self._update(user)

    async def _get_by_email(self, email: str) -> UserT | None:
        return await self.session.scalar(
            select(self.model).where(col(self.model.email) == email)
        )

    async def _generate_token(self, email: str, password: str) -> str:
        # Validate the credentials
        user = await self._get_by_email(email)

        if user is None or not password_context.verify(
            password,
            user.password_hash,
        ):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Email or password is incorrect",
            )

        if not user.email_verified:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Email not verified",
            )

        return generate_access_token(
            data={
                "user": {
                    "name": user.name,
                    "id": str(user.id),
                },
            }
        )

    async def send_password_reset_link(
        self, email: str, router_prefix: str
    ) -> None:
        user = await self._get_by_email(email)

        if user is None:
            return  # don't reveal whether the email is registered

        token = generate_url_safe_token(
            {"id": str(user.id)}, salt="password-reset"
        )

        await self.notification_service.send_email_with_template(
            recipients=[user.email],
            subject="FastShip Account Password Reset",
            context={
                "username": user.name,
                "reset_url": (
                    f"http://{app_settings.APP_DOMAIN}/"
                    f"{router_prefix}/reset_password_form?token={token}"
                ),
            },
            template_name="mail_password_reset.html",
        )

    async def reset_password(self, token: str, password: str) -> bool:
        token_data = decode_url_safe_token(
            token,
            salt="password-reset",
            expiry=timedelta(days=1),
        )
        if not token_data:
            return False

        user = await self._get(UUID(token_data["id"]))

        if user is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found",
            )

        user.password_hash = password_context.hash(password)
        await self._update(user)
        return True

    async def _send_verification_email(
        self, user: UserT, router_prefix: str
    ) -> None:
        token = generate_url_safe_token(
            {"email": user.email, "id": str(user.id)}
        )

        await self.notification_service.send_email_with_template(
            recipients=[user.email],
            subject="Verify your account with FastShip.",
            context={
                "username": user.name,
                "verification_url": (
                    f"http://{app_settings.APP_DOMAIN}/"
                    f"{router_prefix}/verify?token={token}"
                ),
            },
            template_name="mail_email_verify.html",
        )

    async def resend_verification(
        self, email: str, router_prefix: str
    ) -> None:
        user = await self._get_by_email(email)

        # stay silent so nobody can probe which emails are registered
        if user is None or user.email_verified:
            return

        await self._send_verification_email(user, router_prefix)