from fastapi import APIRouter, Request, Depends, Form
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from app.database.database import get_db
from app.routers.login import get_current_user

router = APIRouter(tags=["profile_pages"])

templates = Jinja2Templates(directory="app/templates")

@router.get("/profile")
def profile_page(request: Request, user = Depends(get_current_user)):
    if user is None:
        return RedirectResponse("/login", status_code=303)

    return templates.TemplateResponse(
        "profile.html",
        {"request": request, "user": user}
    )


@router.post("/profile")
def profile_update(
    request: Request,
    name: str = Form(...),
    surname: str = Form(...),
    phone: str = Form(...),
    user = Depends(get_current_user),
):
    if user is None:
        return RedirectResponse("/login", status_code=303)

    conn = get_db()
    cur = conn.cursor()

    cur.execute(
        """
        UPDATE users
        SET name = ?, surname = ?, phone = ?
        WHERE id = ?
        """,
        (name, surname, phone, user["id"]),
    )
    conn.commit()

    return RedirectResponse("/profile", status_code=303)

@router.post("/profile/delete")
def delete_own_account(
    request: Request,
    current_user = Depends(get_current_user)
):
    user_id = current_user["id"]

    if current_user is None:
        return RedirectResponse("/login", status_code=303)

    # jen sám sebe
    if current_user["id"] != user_id:
        return RedirectResponse("/profile?error=forbidden",status_code=303)

    # jen applicant
    if current_user["role"] != "applicant":
        return RedirectResponse("/profile?error=cannot_delete_role",status_code=303)

    conn = get_db()
    cur = conn.cursor()

    cur.execute(
        "DELETE FROM adoption_requests WHERE applicant_id = ?",
        (user_id,))
    cur.execute(
        "DELETE FROM sessions WHERE user_id = ?",
        (user_id,))
    cur.execute(
        "DELETE FROM users WHERE id = ?",
        (user_id,))

    conn.commit()
    conn.close()

    response = RedirectResponse("/", status_code=303)
    response.delete_cookie("access_token")
    return response
