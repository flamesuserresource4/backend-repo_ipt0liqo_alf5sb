"""
Database Schemas for Pet Social + Marketplace

Each Pydantic model maps to a MongoDB collection (lowercased class name).
Use these models for request/response validation in the API.
"""
from typing import List, Optional, Literal
from pydantic import BaseModel, Field, HttpUrl


# -----------------
# Core User & Pets
# -----------------
class User(BaseModel):
    name: str = Field(..., description="Display name")
    email: str = Field(..., description="Email address")
    avatar_url: Optional[HttpUrl] = Field(None, description="Profile photo URL")
    bio: Optional[str] = Field(None, description="Short bio")
    user_type: Literal["owner", "business"] = Field("owner", description="Type of account")
    is_active: bool = Field(True, description="Account active")


class Pet(BaseModel):
    owner_id: str = Field(..., description="User ID of the owner")
    name: str
    species: str = Field(..., description="e.g. dog, cat")
    breed: Optional[str] = None
    age_years: Optional[float] = Field(None, ge=0)
    description: Optional[str] = None
    photo_urls: List[HttpUrl] = Field(default_factory=list)


# -------------
# Social / Feed
# -------------
class Post(BaseModel):
    user_id: str
    caption: Optional[str] = None
    media_urls: List[HttpUrl] = Field(default_factory=list)
    product_ids: List[str] = Field(default_factory=list, description="Tagged product IDs")
    pet_ids: List[str] = Field(default_factory=list, description="Pets featured")
    visibility: Literal["public", "followers"] = "public"


class Follow(BaseModel):
    follower_id: str
    following_id: str


class Message(BaseModel):
    conversation_id: Optional[str] = None
    sender_id: str
    receiver_id: str
    text: str


# ----------
# Commerce
# ----------
class Product(BaseModel):
    owner_id: str = Field(..., description="Business user id")
    title: str
    description: Optional[str] = None
    price: float = Field(..., ge=0)
    images: List[HttpUrl] = Field(default_factory=list)
    stock: int = Field(0, ge=0)


class Order(BaseModel):
    buyer_id: str
    product_id: str
    quantity: int = Field(1, ge=1)
    shipping_address: str
    status: Literal["pending", "paid", "shipped", "delivered", "cancelled"] = "pending"
    tracking_number: Optional[str] = None
    referral_post_id: Optional[str] = Field(None, description="If purchase came from a post referral")


class Referral(BaseModel):
    post_id: str
    product_id: str
    referrer_user_id: str
    event: Literal["click", "purchase"] = "click"
    amount: Optional[float] = Field(None, ge=0, description="Purchase amount when event=purchase")


# Expose schemas for viewers/tools
class Schemas(BaseModel):
    collections: dict = {
        "user": User.model_json_schema(),
        "pet": Pet.model_json_schema(),
        "post": Post.model_json_schema(),
        "follow": Follow.model_json_schema(),
        "message": Message.model_json_schema(),
        "product": Product.model_json_schema(),
        "order": Order.model_json_schema(),
        "referral": Referral.model_json_schema(),
    }
