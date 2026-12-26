import datetime
import uuid
from typing import Optional

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, computed_field, field_validator
from typing_extensions import Annotated


def _bcrypt_length(v: str) -> str:
    # bcrypt only uses the first 72 bytes; reject longer input instead of silently truncating.
    if len(v.encode("utf-8")) > 72:
        raise ValueError("password must be at most 72 bytes")
    return v


PasswordField = Annotated[str, Field(min_length=8, max_length=72), AfterValidator(_bcrypt_length)]


class Credentials(BaseModel):
    email: EmailStr
    password: PasswordField


class RegisterRequest(Credentials):
    name: Optional[str] = Field(default=None, max_length=80)
    accept_terms: bool = Field(default=False, validate_default=True)  # agreeing to the Terms and Privacy Policy is required

    @field_validator("accept_terms")
    @classmethod
    def _must_accept(cls, v: bool) -> bool:
        if not v:
            raise ValueError("Please agree to the Terms and Privacy Policy to create an account")
        return v

    @field_validator("name")
    @classmethod
    def _clean_name(cls, v: Optional[str]) -> Optional[str]:
        v = " ".join(v.split()) if v else ""
        return v or None


class UserOut(BaseModel):
    id: uuid.UUID
    email: EmailStr
    name: Optional[str] = None
    email_verified_at: Optional[datetime.datetime] = Field(default=None, exclude=True)
    is_admin: bool = False

    model_config = ConfigDict(from_attributes=True)

    @computed_field
    @property
    def email_verified(self) -> bool:
        return self.email_verified_at is not None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut
