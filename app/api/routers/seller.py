from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm

from app.core.security import oauth2_scheme

from app.api.schemas.dependencies import SellerServiceDep, SessionDep
from app.api.schemas.seller import SellerCreate, SellerRead
from app.database.models import Seller
from app.utils import decode_access_token

from app.api.schemas.dependencies import SellerServiceDep, SellerDep

router = APIRouter(prefix="/seller", tags=["Seller"])


# Register a seller
@router.post("/signup", response_model=SellerRead)
async def register_seller(seller: SellerCreate, service: SellerServiceDep):
    return await service.add(seller)


# Login the seller
@router.post("/token")
async def login_seller(
    request_form: Annotated[OAuth2PasswordRequestForm, Depends()],
    service: SellerServiceDep,
):
    token = await service.token(request_form.username, request_form.password)
    return {
        "access_token": token,
        "token_type": "bearer",
    }

@router.get("/dashboard", response_model=SellerRead)
async def get_dashboard(seller: SellerDep):
    return seller