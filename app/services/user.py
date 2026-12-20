from typing import TypeVar, Union

from fastapi import HTTPException, status
from passlib.context import CryptContext
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import col, select

from app.database.models import DeliveryPartner, Seller
from app.utils import generate_access_token

from .base import BaseService

password_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

UserT = TypeVar("UserT", bound=Union[Seller, DeliveryPartner])

class UserService(BaseService[UserT]):
    def __init__(self, model: type[UserT], session: AsyncSession):
        super().__init__(model, session)

    async def _add_user(self, data: dict) -> UserT:
        password = data.pop("password")
        user = self.model(**data, password_hash=password_context.hash(password))
        return await self._add(user)

    async def _get_by_email(self, email: str) -> UserT | None:
        return await self.session.scalar(
            select(self.model).where(col(self.model.email) == email)
        )

    async def _generate_token(self, email: str, password: str) -> str:
        user = await self._get_by_email(email)

        if user is None or not password_context.verify(password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,  # was 404
                detail="Email or password is incorrect",
            )

        return generate_access_token(
            data={"user": {"name": user.name, "id": str(user.id)}}
        )