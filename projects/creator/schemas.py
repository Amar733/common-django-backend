from ninja import Schema
from uuid import UUID
from datetime import datetime


class RegisterIn(Schema):
    first_name: str
    last_name: str
    mobile: str


class LoginIn(Schema):
    mobile: str


class UserOut(Schema):
    id: UUID
    first_name: str
    last_name: str
    mobile: str
    coins: int
    created_at: datetime


class VideoOut(Schema):
    id: int
    title: str
    description: str
    instructor: str
    duration: str
    category: str
    price: int
    youtube_id: str


class RechargeIn(Schema):
    transaction_id: str
    amount: int


class RechargeReverseIn(Schema):
    reason: str = ''


class PurchaseIn(Schema):
    video_id: int
