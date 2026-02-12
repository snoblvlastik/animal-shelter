import secrets
import bcrypt

from fastapi import APIRouter, Request, Depends, Form, HTTPException
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from app.database.database import get_db

router = APIRouter()

templates = Jinja2Templates(directory="app/templates")

def get_current_user(request: Request):
    session_id = request.cookies.get("session_id")
    if not session_id:
        return None

    conn = get_db()
    cur = conn.cursor()

    row = cur.execute("""
        SELECT users.id, users.email, users.name, users.surname, users.phone, users.role
        FROM sessions
        JOIN users ON users.id = sessions.user_id
        WHERE sessions.session_id = ?
    """, (session_id,)).fetchone()

    if row is None:
        return None

    return dict(row)

def require_role(*allowed_roles: str):
    def dependency(user = Depends(get_current_user)):
        if user is None:
            raise HTTPException(status_code=404, detail="No such user")

        if user["role"] not in allowed_roles:
            raise HTTPException(status_code=403, detail="Unauthorized")

        return user
    return dependency

@router.get("/login")
def login_page(request: Request):
    return templates.TemplateResponse("login.html", {"request": request})

@router.post("/login")
def login(request: Request, email: str = Form(...), password: str = Form(...)):
    conn = get_db()
    cur = conn.cursor()

    user = cur.execute(
        "SELECT id, email, password_hash FROM users WHERE email = ?",
        (email,)
    ).fetchone()

    if user is None:
        return templates.TemplateResponse(
            "login.html",
            {
                "request": request,
                "error": "Incorrect email or password",
                "email": email,
            },
            status_code=401
        )

    if not bcrypt.checkpw(password.encode(), user["password_hash"].encode()):
        return templates.TemplateResponse(
            "login.html",
            {
                "request": request,
                "error": "Incorrect email or password",
                "email": email,
            },
            status_code=401
        )

    session_id = secrets.token_hex(32)

    cur.execute(
        "INSERT INTO sessions(session_id, user_id) VALUES(?, ?)",
        (session_id, user["id"])
    )
    conn.commit()

    response = RedirectResponse(url="/index", status_code=303)
    response.set_cookie(
        "session_id",
        session_id,
        httponly=True,
        samesite="lax"
    )
    return response

@router.post("/logout")
def logout(request: Request):
    session_id = request.cookies.get("session_id")
    conn = get_db()
    cur = conn.cursor()

    cur.execute("""DELETE FROM sessions WHERE session_id = ?""", (session_id,))
    conn.commit()

    response = RedirectResponse("/login", status_code=303)
    response.delete_cookie("session_id")
    return response










