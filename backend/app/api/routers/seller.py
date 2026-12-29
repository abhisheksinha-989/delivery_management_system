from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request
from fastapi.security import OAuth2PasswordRequestForm
from fastapi.templating import Jinja2Templates
from pydantic import EmailStr

from app.config import app_settings
from app.database.redis import add_jti_to_blacklist
from app.utils import TEMPLATE_DIR

from ..dependencies import SellerServiceDep, get_seller_access_token
from ..schemas.seller import SellerCreate, SellerRead

router = APIRouter(prefix="/seller", tags=["Seller"])
templates = Jinja2Templates(TEMPLATE_DIR)


@router.post("/signup", response_model=SellerRead)
async def register_seller(seller: SellerCreate, service: SellerServiceDep):
    return await service.add(seller)


@router.post("/token")
async def login(
    request_form: Annotated[OAuth2PasswordRequestForm, Depends()],
    service: SellerServiceDep,
):
    token = await service.token(request_form.username, request_form.password)
    return {"access_token": token, "token_type": "bearer"}


@router.get("/verify")
async def verify_email(token: str, service: SellerServiceDep):
    await service.verify_email(token)
    return {"detail": "Account verified."}


@router.post("/resend_verification")
async def resend_verification(email: EmailStr, service: SellerServiceDep):
    await service.resend_verification(email)
    return {"detail": "If the account needs verification, an email was sent"}


@router.get("/forgot_password")
async def forgot_password(email: EmailStr, service: SellerServiceDep):
    await service.send_password_reset_link(email)
    return {"detail": "Check email for password reset link"}


@router.get("/reset_password_form", include_in_schema=False)
async def reset_password_form(request: Request, token: str):
    return templates.TemplateResponse(
        request=request,
        name="reset_password.html",
        context={
            "reset_url": f"http://{app_settings.APP_DOMAIN}{router.prefix}/reset_password?token={token}"
        },
    )


@router.post("/reset_password")
async def reset_password(
    request: Request,
    token: str,
    password: Annotated[str, Form(min_length=8, max_length=72)],
    service: SellerServiceDep,
):
    ok = await service.reset_password(token, password)
    page = "success" if ok else "failed"
    return templates.TemplateResponse(request=request, name=f"password/reset_password_{page}.html")


@router.post("/logout")
async def logout(token_data: Annotated[dict, Depends(get_seller_access_token)]):
    await add_jti_to_blacklist(token_data["jti"])
    return {"detail": "Successfully logged out"}
