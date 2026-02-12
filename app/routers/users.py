import sqlite3

from fastapi import APIRouter, HTTPException, Depends
from app.database.database import get_db
from app.models.schemas import UserCreate, UserOut, UserUpdate
from app.routers.login import require_role, get_current_user
import bcrypt

router = APIRouter(prefix="/users", tags=["users"])

@router.post("/signin", response_model=UserOut)
def signin_user(user:UserCreate):
    conn = get_db()
    cur = conn.cursor()

    #kontrola roles
    allowed_roles = ("applicant", "worker", "admin")
    if user.role not in allowed_roles:
        raise HTTPException(status_code=403, detail="Invalid role. Allowed roles: applicant, worker, admin")

    hashed = bcrypt.hashpw(user.password.encode(), bcrypt.gensalt()).decode()

    try:
        cur.execute("""
            INSERT INTO users (email, password_hash, name, surname, phone, role)
            VALUES (?, ?, ?, ?, ?, ?)
            """, (user.email, hashed, user.name, user.surname, user.phone, user.role))
        conn.commit()
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=400, detail="Email already registered")

    user_id = cur.lastrowid

    return UserOut(id=user_id, email=user.email, name=user.name, surname=user.surname, phone=user.phone, role=user.role)

@router.get("/", response_model=list[UserOut])
def list_users(current_user = Depends(require_role("admin"))):
    conn = get_db()
    cur = conn.cursor()

    rows = cur.execute("SELECT id, email, name, surname, phone, role FROM users").fetchall()

    data = [UserOut(**dict(row)) for row in rows]
    return data

@router.get("/{user_id}", response_model=UserOut)
def get_user_by_id(user_id: int, current_user = Depends(get_current_user)):
    if current_user is None:
        raise HTTPException(status_code=401, detail="Not authenticated")

    conn = get_db()
    cur = conn.cursor()

    if current_user["role"] != "admin" and current_user["id"] != user_id:
        raise HTTPException(status_code=403)

    row = cur.execute("""
        SELECT id, email, name, surname, phone, role FROM users WHERE id = ?
    """, (user_id,)).fetchone()

    if row is None:
        raise HTTPException(status_code=404, detail="User not found")

    data = dict(row)
    return UserOut(**data)

@router.put("/{user_id}", response_model=UserOut)
def update_user(user_id: int, user: UserUpdate, current_user = Depends(get_current_user)):
    conn = get_db()
    cur = conn.cursor()

    if current_user is None:
        raise HTTPException(status_code=401, detail="Not authenticated")

    if current_user["role"] != "admin" and current_user["id"] != user_id:
        raise HTTPException(status_code=403, detail="Cannot update other users")

    if current_user["role"] != "admin" and user.role is not None:
        raise HTTPException(status_code=403, detail="Only admin can change roles")

    update_data = user.dict(exclude_unset=True)

    if not update_data:
        raise HTTPException(status_code=400, detail="No fields to update")

    if "role" in update_data and update_data["role"] is not None:
        allowed_roles = ("applicant", "worker", "admin")
        if update_data["role"] not in allowed_roles:
            raise HTTPException(status_code=400, detail="Invalid role. Allowed roles: applicant, worker, admin")

    fields = []
    values = []

    for field, value in update_data.items():
        fields.append(f"{field}=?")
        values.append(value)

    values.append(user_id)

    try:
        cur.execute(f"""UPDATE users SET {', '.join(fields)} WHERE id = ?""", values)
        conn.commit()
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=400, detail="Email already registered")

    row = cur.execute("""
    SELECT id, email, name, surname, phone, role FROM users WHERE id = ?""", (user_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="User not found")

    return UserOut(**dict(row))

@router.delete("/{user_id}")
def delete_user(user_id: int, current_user = Depends(get_current_user)):
    if current_user is None:
        raise HTTPException(status_code=401, detail="Not authenticated")

    conn = get_db()
    cur = conn.cursor()

    if current_user["role"] != "admin" and user_id != current_user["id"]:
        raise HTTPException(status_code=403, detail="You can't delete another user")

    user_row = cur.execute("""SELECT id, role FROM users WHERE id = ?""", (user_id,)).fetchone()
    if user_row is None:
        raise HTTPException(status_code=404, detail="User not found")

    role = user_row["role"]

    #pokud je role applicant, nejde si smazat ucet s pending zadostmi
    if role == "applicant":
        request_row = cur.execute("""SELECT COUNT(*) AS count FROM adoption_requests WHERE applicant_id = ?""", (user_id,)).fetchone()
        if request_row["count"] > 0:
            raise HTTPException(status_code=403, detail="Cannot delete user who has active adoption request")

    cur.execute("DELETE FROM users WHERE id = ?", (user_id,))
    conn.commit()

    if cur.rowcount == 0:
        raise HTTPException(status_code=404, detail="User not found")

    return { "message": "User deleted" }