import secrets
import sqlite3
import bcrypt

from fastapi import APIRouter, Request, Depends, Form
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from app.database.database import get_db
from app.routers.login import get_current_user

router = APIRouter(tags=["auth_pages"])

templates = Jinja2Templates(directory="app/templates")

@router.get("/")
@router.get("/index")
def index(request: Request, user = Depends(get_current_user)):
    return templates.TemplateResponse(
        "index.html",
        {"request": request, "user": user}
    )

@router.get("/register")
def register_page(request: Request, user = Depends(get_current_user)):
    if user is not None:
        return RedirectResponse("/profile", status_code=303)

    return templates.TemplateResponse(
        "register.html",
        {"request": request, "user": user}
    )


@router.post("/register")
def register(
    request: Request,
    name: str = Form(...),
    surname: str = Form(...),
    email: str = Form(...),
    phone: str = Form(...),
    password: str = Form(...),
):
    conn = get_db()
    cur = conn.cursor()

    role = "applicant"  # veřejná registrace = vždy applicant

    password_hash = bcrypt.hashpw(
        password.encode("utf-8"),
        bcrypt.gensalt()
    ).decode("utf-8")

    try:
        cur.execute(
            """
            INSERT INTO users (email, password_hash, name, surname, phone, role)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (email, password_hash, name, surname, phone, role)
        )
        conn.commit()
        conn.close()
    except sqlite3.IntegrityError:
        conn.rollback()
        conn.close()
        return RedirectResponse("/register?error=email_already_registered", status_code=303)

    return RedirectResponse("/login", status_code=303)