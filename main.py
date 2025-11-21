import os
from typing import List, Optional
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from bson.objectid import ObjectId

from database import db, create_document, get_documents
from schemas import User, Pet, Post, Product, Order, Message, Follow, Referral

app = FastAPI(title="Pet Social + Marketplace API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Helpers
class IdResponse(BaseModel):
    id: str


def to_obj_id(id_str: str) -> ObjectId:
    try:
        return ObjectId(id_str)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid ID")


def serialize(doc: dict) -> dict:
    if not doc:
        return doc
    doc["id"] = str(doc.pop("_id"))
    return doc


@app.get("/")
def read_root():
    return {"message": "Pet Social + Marketplace API running"}


@app.get("/test")
def test_database():
    response = {
        "backend": "✅ Running",
        "database": "❌ Not Available",
        "database_url": None,
        "database_name": None,
        "connection_status": "Not Connected",
        "collections": []
    }
    try:
        if db is not None:
            response["database"] = "✅ Connected & Working"
            response["database_url"] = "✅ Set" if os.getenv("DATABASE_URL") else "❌ Not Set"
            response["database_name"] = db.name
            response["connection_status"] = "Connected"
            try:
                response["collections"] = db.list_collection_names()[:10]
            except Exception:
                pass
        else:
            response["database"] = "⚠️ Available but not initialized"
    except Exception as e:
        response["database"] = f"❌ Error: {str(e)[:80]}"
    return response


# ---------------
# Auth-lite (create users) and profiles
# ---------------
@app.post("/users", response_model=IdResponse)
def create_user(user: User):
    new_id = create_document("user", user)
    return {"id": new_id}


@app.get("/users", response_model=List[dict])
def list_users():
    docs = get_documents("user")
    return [serialize(d) for d in docs]


@app.post("/pets", response_model=IdResponse)
def create_pet(pet: Pet):
    # verify owner exists
    if not db["user"].find_one({"_id": to_obj_id(pet.owner_id)}):
        raise HTTPException(status_code=404, detail="Owner not found")
    new_id = create_document("pet", pet)
    return {"id": new_id}


@app.get("/pets", response_model=List[dict])
def list_pets(owner_id: Optional[str] = None):
    filt = {"owner_id": owner_id} if owner_id else {}
    docs = get_documents("pet", filt)
    return [serialize(d) for d in docs]


# ---------------
# Social / Posts
# ---------------
@app.post("/posts", response_model=IdResponse)
def create_post(post: Post):
    # Basic validations
    if not db["user"].find_one({"_id": to_obj_id(post.user_id)}):
        raise HTTPException(status_code=404, detail="User not found")
    # If products tagged, ensure they exist
    for pid in post.product_ids:
        if not db["product"].find_one({"_id": to_obj_id(pid)}):
            raise HTTPException(status_code=404, detail=f"Product not found: {pid}")
    new_id = create_document("post", post)
    return {"id": new_id}


@app.get("/feed", response_model=List[dict])
def get_feed(limit: int = 25):
    cursor = db["post"].find({}).sort("created_at", -1).limit(limit)
    return [serialize(d) for d in cursor]


# Follow to enable messaging
@app.post("/follow", response_model=IdResponse)
def follow(f: Follow):
    if not db["user"].find_one({"_id": to_obj_id(f.follower_id)}):
        raise HTTPException(status_code=404, detail="Follower not found")
    if not db["user"].find_one({"_id": to_obj_id(f.following_id)}):
        raise HTTPException(status_code=404, detail="Following not found")
    # prevent duplicates
    existing = db["follow"].find_one({"follower_id": f.follower_id, "following_id": f.following_id})
    if existing:
        return {"id": str(existing["_id"])}
    new_id = create_document("follow", f)
    return {"id": new_id}


@app.post("/messages", response_model=IdResponse)
def send_message(m: Message):
    # Only allow if mutual follow
    a_to_b = db["follow"].find_one({"follower_id": m.sender_id, "following_id": m.receiver_id})
    b_to_a = db["follow"].find_one({"follower_id": m.receiver_id, "following_id": m.sender_id})
    if not (a_to_b and b_to_a):
        raise HTTPException(status_code=403, detail="Messaging allowed only after mutual follow")
    new_id = create_document("message", m)
    return {"id": new_id}


@app.get("/conversations", response_model=List[dict])
def list_conversation(user_a: str, user_b: str):
    cursor = db["message"].find({
        "$or": [
            {"sender_id": user_a, "receiver_id": user_b},
            {"sender_id": user_b, "receiver_id": user_a},
        ]
    }).sort("created_at", 1)
    return [serialize(d) for d in cursor]


# ---------------
# Marketplace
# ---------------
@app.post("/products", response_model=IdResponse)
def create_product(p: Product):
    # ensure owner is business user
    owner = db["user"].find_one({"_id": to_obj_id(p.owner_id)})
    if not owner:
        raise HTTPException(status_code=404, detail="Owner not found")
    if owner.get("user_type") != "business":
        raise HTTPException(status_code=403, detail="Only business users can create products")
    new_id = create_document("product", p)
    return {"id": new_id}


@app.get("/products", response_model=List[dict])
def list_products(owner_id: Optional[str] = None):
    filt = {"owner_id": owner_id} if owner_id else {}
    docs = get_documents("product", filt)
    return [serialize(d) for d in docs]


@app.post("/orders", response_model=IdResponse)
def create_order(o: Order):
    # ensure product exists and stock
    prod = db["product"].find_one({"_id": to_obj_id(o.product_id)})
    if not prod:
        raise HTTPException(status_code=404, detail="Product not found")
    if prod.get("stock", 0) < o.quantity:
        raise HTTPException(status_code=400, detail="Insufficient stock")
    # decrement stock
    db["product"].update_one({"_id": prod["_id"]}, {"$inc": {"stock": -o.quantity}})
    new_id = create_document("order", o)
    return {"id": new_id}


class OrderUpdate(BaseModel):
    status: Optional[str] = None
    tracking_number: Optional[str] = None


@app.patch("/orders/{order_id}")
def update_order(order_id: str, upd: OrderUpdate):
    oid = to_obj_id(order_id)
    res = db["order"].update_one({"_id": oid}, {"$set": {k: v for k, v in upd.model_dump(exclude_none=True).items()}})
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="Order not found")
    doc = db["order"].find_one({"_id": oid})
    return serialize(doc)


@app.get("/orders", response_model=List[dict])
def list_orders(owner_id: Optional[str] = None, buyer_id: Optional[str] = None):
    filt = {}
    if owner_id:
        # orders for a business user's products
        prod_ids = [d["_id"] for d in db["product"].find({"owner_id": owner_id}, {"_id": 1})]
        filt["product_id"] = {"$in": [str(i) for i in prod_ids]}
    if buyer_id:
        filt["buyer_id"] = buyer_id
    cursor = db["order"].find(filt).sort("created_at", -1)
    return [serialize(d) for d in cursor]


# ---------------
# Referrals & commissions
# ---------------
@app.post("/referrals", response_model=IdResponse)
def track_referral(ref: Referral):
    new_id = create_document("referral", ref)
    return {"id": new_id}


@app.get("/referrals/summary")
def referral_summary(referrer_user_id: Optional[str] = None, product_id: Optional[str] = None):
    match = {}
    if referrer_user_id:
        match["referrer_user_id"] = referrer_user_id
    if product_id:
        match["product_id"] = product_id
    clicks = db["referral"].count_documents({**match, "event": "click"})
    purchases = db["referral"].find({**match, "event": "purchase"})
    total_commission = 0.0
    for r in purchases:
        # Simple example: 10% commission on amount
        amt = r.get("amount") or 0
        total_commission += 0.10 * float(amt)
    return {
        "clicks": clicks,
        "purchases": db["referral"].count_documents({**match, "event": "purchase"}),
        "estimated_commission": round(total_commission, 2)
    }


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
