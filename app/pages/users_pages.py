from fastapi import APIRouter, Request, Depends, Form
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from app.database.database import get_db
from app.routers.login import get_current_user, require_role

router = APIRouter(tags=["users_pages"])

templates = Jinja2Templates(directory="app/templates")

@router.get("/users-page")
def users_page(request: Request, user = Depends(require_role("admin"))):
    conn = get_db()
    cur = conn.cursor()

    role_param = request.query_params.get("role")
    params = []

    base_query = """
        SELECT id, email, name, surname, phone, role
        FROM users
        """

    if role_param in ["applicant", "worker", "admin"]:
        base_query += "WHERE users.role = ?"
        params.append(role_param)

    base_query += " ORDER BY users.surname"

    rows = cur.execute(base_query, params).fetchall()
    users_list = [dict(row) for row in rows]

    return templates.TemplateResponse(
        "users_list.html",
        {"request": request, "user": user, "users": users_list, "selected_role": role_param,},
    )


@router.get("/users-page/{user_id}")
def user_detail_page(user_id: int, request: Request, user = Depends(get_current_user)):
    if user is None:
        return RedirectResponse("/login", status_code=303)

    if user["role"] != "admin" and user["id"] != user_id:
        return RedirectResponse("/users-page?error=forbidden", status_code=303)

    conn = get_db()
    cur = conn.cursor()

    row = cur.execute(
        """
        SELECT id, email, name, surname, phone, role
        FROM users
        WHERE id = ?
        """,
        (user_id,),
    ).fetchone()

    if row is None:
        return RedirectResponse("/users-page?error=user_not_found", status_code=303)

    user_detail = dict(row)

    return templates.TemplateResponse(
        "user_detail.html",
        {"request": request, "user": user, "detail_user": user_detail},
    )


@router.post("/users-page/{user_id}/delete")
def user_delete_page(
    user_id: int,
    request: Request,
    user = Depends(require_role("admin")),
):
    conn = get_db()
    cur = conn.cursor()

    user_row = cur.execute(
        "SELECT id, role FROM users WHERE id = ?",
        (user_id,),
    ).fetchone()

    #user neexistuje
    if user_row is None:
        return RedirectResponse(
            "/users-page?error=user_not_found",
            status_code=303
        )

    role = user_row["role"]

    #applicant má pending request
    if role == "applicant":
        req_row = cur.execute(
            """
            SELECT COUNT(*) AS count
            FROM adoption_requests
            WHERE applicant_id = ? AND status = 'pending'
            """,
            (user_id,),
        ).fetchone()

        if req_row["count"] > 0:
            return RedirectResponse(
                f"/users-page/{user_id}?error=has_active_requests",
                status_code=303
            )

    #smazání sessions (aby nezůstal přihlášen)
    cur.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
    cur.execute("DELETE FROM users WHERE id = ?", (user_id,))
    conn.commit()

    return RedirectResponse("/users-page", status_code=303)


@router.post("/users-page/{user_id}/role")
def user_update_role(
    user_id: int,
    request: Request,
    new_role: str = Form(...),
    user = Depends(require_role("admin")),
):
    conn = get_db()
    cur = conn.cursor()

    # Admin nesmí měnit sám sebe
    if user["id"] == user_id:
        return RedirectResponse(f"/users-page/{user_id}?error=cannot_change_self",status_code=303)

    # Kontrola role
    valid_roles = ["admin", "worker", "applicant"]
    if new_role not in valid_roles:
        return RedirectResponse(f"/users-page/{user_id}?error=invalid_role",status_code=303)

    # Kontrola že uživatel existuje
    row = cur.execute(
        "SELECT id, role FROM users WHERE id = ?",
        (user_id,)
    ).fetchone()
    if row is None:
        return RedirectResponse("/users-page?error=user_not_found",status_code=303)

    # Update role
    cur.execute(
        "UPDATE users SET role = ? WHERE id = ?",
        (new_role, user_id)
    )
    conn.commit()

    return RedirectResponse(f"/users-page/{user_id}", status_code=303)
