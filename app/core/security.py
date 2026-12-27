from fastapi.security import OAuth2PasswordBearer

# scheme_name keeps the two logins separate in the API docs
oauth2_scheme_seller = OAuth2PasswordBearer(tokenUrl="/seller/token", scheme_name="SellerAuth")
oauth2_scheme_partner = OAuth2PasswordBearer(tokenUrl="/partner/token", scheme_name="PartnerAuth")

# for endpoints that either role may call
optional_seller = OAuth2PasswordBearer(tokenUrl="/seller/token", scheme_name="SellerAuth", auto_error=False)
optional_partner = OAuth2PasswordBearer(tokenUrl="/partner/token", scheme_name="PartnerAuth", auto_error=False)
