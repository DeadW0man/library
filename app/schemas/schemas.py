import re
from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, EmailStr, Field, field_validator

USERNAME_PATTERN = re.compile(r'^@?[a-z0-9_.-]{3,63}$')


def normalize_username(value):
    """Приводит username к нижнему регистру и проверяет допустимый формат."""
    if value is None:
        return None
    value = str(value).strip().lower()
    if not value:
        return None
    if not USERNAME_PATTERN.fullmatch(value):
        raise ValueError(
            'Username должен содержать от 3 до 63 латинских букв, цифр, _, . или -'
        )
    return value


class UserRegister(BaseModel):
    name: str
    email: EmailStr
    password: str
    username: Optional[str] = None
    avatar: Optional[str] = None
    avatar_url: Optional[str] = None

    @field_validator('username')
    @classmethod
    def validate_username(cls, value):
        return normalize_username(value)

    @property
    def resolved_avatar(self):
        return self.avatar_url if self.avatar_url is not None else self.avatar


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserResponse(BaseModel):
    id: int
    name: str
    email: EmailStr
    role: Literal['admin', 'moderator', 'user'] = 'user'
    username: Optional[str] = None
    avatar: Optional[str] = None
    avatar_url: Optional[str] = None


class UserProfileUpdate(BaseModel):
    name: Optional[str] = None
    email: Optional[EmailStr] = None
    username: Optional[str] = None
    avatar: Optional[str] = None
    avatar_url: Optional[str] = None

    @field_validator('username')
    @classmethod
    def validate_username(cls, value):
        return normalize_username(value)


class UserRoleUpdate(BaseModel):
    role: Literal['admin', 'moderator', 'user']


class BookCreate(BaseModel):
    title: str
    author: str
    release_year: int
    cover: Optional[str] = None
    cover_url: Optional[str] = None
    pages: Optional[int] = Field(default=None, ge=0)
    description: Optional[str] = None
    language: Optional[str] = Field(default=None, max_length=128)
    genre: Optional[str] = Field(default=None, max_length=128)
    copies: Optional[int] = Field(default=None, ge=0)

    @property
    def resolved_cover_url(self):
        return self.cover_url if self.cover_url is not None else self.cover


class BookUpdate(BaseModel):
    title: Optional[str] = None
    author: Optional[str] = None
    release_year: Optional[int] = None
    cover: Optional[str] = None
    cover_url: Optional[str] = None
    pages: Optional[int] = Field(default=None, ge=0)
    description: Optional[str] = None
    language: Optional[str] = Field(default=None, max_length=128)
    genre: Optional[str] = Field(default=None, max_length=128)
    copies: Optional[int] = Field(default=None, ge=0)


class BookResponse(BaseModel):
    id: int
    title: str
    author: str
    release_year: int
    owner_id: int
    cover: Optional[str] = None
    cover_url: Optional[str] = None
    pages: Optional[int] = None
    description: Optional[str] = None
    language: Optional[str] = None
    genre: Optional[str] = None
    copies: int = 1


class ShareCreate(BaseModel):
    book_id: int
    taker_id: int
    final_date: Optional[str] = None


class ShareReturn(BaseModel):
    share_id: int


class ShareResponse(BaseModel):
    id: int
    book_id: int
    giver_id: int
    taker_id: int
    final_date: Optional[str] = None


class BookRequestCreate(BaseModel):
    book_id: int
    final_date: Optional[str] = Field(default=None, max_length=32)


class BookRequestUpdate(BaseModel):
    status: Literal['approved', 'rejected', 'cancelled']


class BookRequestResponse(BaseModel):
    id: int
    book_id: int
    requester_id: int
    owner_id: int
    status: Literal['pending', 'approved', 'rejected', 'cancelled']
    final_date: Optional[str] = None
    share_id: Optional[int] = None
    created_at: datetime
    updated_at: datetime


class ReturnRequestCreate(BaseModel):
    share_id: int


class ReturnRequestUpdate(BaseModel):
    status: Literal['confirmed', 'rejected', 'cancelled']


class ReturnRequestResponse(BaseModel):
    id: int
    share_id: Optional[int] = None
    book_id: int
    requester_id: int
    owner_id: int
    status: Literal['pending', 'confirmed', 'rejected', 'cancelled']
    created_at: datetime
    updated_at: datetime
