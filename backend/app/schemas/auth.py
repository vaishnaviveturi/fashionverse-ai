"""Authentication, profile, and consent Pydantic v2 schemas."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

RoleType = Literal["customer", "seller", "admin", "auditor", "super_admin"]


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    expected_role: RoleType | None = None


class ForgotPasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    role: RoleType = "customer"


class ResetPasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    role: RoleType = "customer"
    recovery_code: str = Field(min_length=6, max_length=64)
    new_password: str = Field(min_length=12, max_length=128)


class ChangePasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=12, max_length=128)


class UserSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    full_name: str
    email: EmailStr
    role: RoleType
    created_at: str


class TokenResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    access_token: str
    token_type: str = "bearer"
    user: UserSummary


class FashionProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    interests: list[str] = Field(default_factory=list, max_length=20)
    aesthetics: list[str] = Field(default_factory=list, max_length=12)
    preferred_categories: list[str] = Field(default_factory=list, max_length=15)
    preferred_colours: list[str] = Field(default_factory=list, max_length=15)
    favourite_brands: list[str] = Field(default_factory=list, max_length=15)
    disliked_styles: list[str] = Field(default_factory=list, max_length=15)
    budget_min_inr: float = Field(default=500, ge=0)
    budget_max_inr: float = Field(default=5000, ge=0)
    clothing_size: str = Field(default="M", max_length=16)
    preferred_fabrics: list[str] = Field(default_factory=list, max_length=15)
    occasions: list[str] = Field(default_factory=list, max_length=15)
    location_city: str = Field(default="", max_length=80)
    climate: str = Field(default="tropical", max_length=40)
    # Optional body measurements (cm)
    height_cm: float | None = Field(default=None, ge=120, le=230)
    chest_cm: float | None = Field(default=None, ge=60, le=180)
    waist_cm: float | None = Field(default=None, ge=45, le=160)
    hip_cm: float | None = Field(default=None, ge=65, le=180)


class ConsentUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    consent_type: Literal["photo_processing", "ai_personalization", "notifications", "no_training_ack"]
    granted: bool
