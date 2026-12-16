import jwt
from passlib.context import CryptContext
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from datetime import datetime, timedelta
from fastapi import HTTPException, status

from sqlmodel import col

from app.config import security_settings
from app.api.schemas.seller import SellerCreate
from app.database.models import Seller
from app.utils import generate_access_token

password_context = CryptContext(schemes=["bcrypt"])


class SellerService:
    def __init__(self, session: AsyncSession):
        # Get database session to perform database operations
        self.session = session

    async def add(self, credentials: SellerCreate) -> Seller:
        existing = await self.session.execute(
            select(Seller).where(col(Seller.email) == credentials.email)
        )

        if existing.scalar_one_or_none() is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Email already registered",
        )
        seller = Seller(
            **credentials.model_dump(exclude={"password"}),
            # Hashed password
            password_hash=password_context.hash(credentials.password),
        )
        self.session.add(seller)
        await self.session.commit()
        await self.session.refresh(seller)

        return seller

    async def token(self, email, password) -> str:
        # Validate the credentials
        result = await self.session.execute(select(Seller).where(Seller.email == email))
        seller = result.scalar()

        if seller is None or not password_context.verify(
            password, seller.password_hash
        ):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Email or password is incorrect",
            )

        print("=== DEBUG SELLER ===")
        print(f"ID: {seller.id} | Name: {seller.name} | Email: {seller.email}")

        token = generate_access_token(
            data={
                "user": {
                    "id": seller.id,
                    "name": seller.name,
                    "email": seller.email,
                }
            }
        )

        return token
