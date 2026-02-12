from fastapi import APIRouter, Request, Depends
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from app.database.database import get_db
from app.routers.login import get_current_user, require_role

router = APIRouter(tags=["requests_pages"])

templates = Jinja2Templates(directory="app/templates")

@router.get("/my-requests")
def my_requests_page(request: Request, user = Depends(get_current_user)):
    if user is None:
        return RedirectResponse("/login", status_code=303)

    conn = get_db()
    cur = conn.cursor()

    rows = cur.execute(
        """
        SELECT r.id,
               r.applicant_id AS user_id,
               u.name AS user_name,
               u.surname AS user_surname,
               r.animal_id,
               a.name AS animal_name,
               r.note,
               r.created_at,
               r.status
        FROM adoption_requests r
        JOIN users u ON u.id = r.applicant_id
        JOIN animals a ON a.id = r.animal_id
        WHERE r.applicant_id = ?
        ORDER BY r.created_at DESC
        """,
        (user["id"],),
    ).fetchall()

    requests_list = [dict(row) for row in rows]

    return templates.TemplateResponse(
        "requests_my.html",
        {"request": request, "user": user, "requests": requests_list},
    )


@router.post("/my-requests/{request_id}/cancel")
def my_request_cancel(
    request_id: int,
    request: Request,
    user = Depends(get_current_user),
):
    if user is None:
        return RedirectResponse("/login", status_code=303)

    conn = get_db()
    cur = conn.cursor()

    row = cur.execute(
        """
        SELECT id, applicant_id, status
        FROM adoption_requests
        WHERE id = ?
        """,
        (request_id,),
    ).fetchone()

    if row is None:
        return RedirectResponse("/my-requests?error=request_not_found", status_code=303)

    if row["applicant_id"] != user["id"]:
        return RedirectResponse("/my-requests?error=forbidden", status_code=303)

    if row["status"] != "pending":
        return RedirectResponse("/my-requests?error=not_pending", status_code=303)

    cur.execute("DELETE FROM adoption_requests WHERE id = ?", (request_id,))
    conn.commit()

    return RedirectResponse("/my-requests", status_code=303)

@router.get("/requests-page")
def requests_page(request: Request, user = Depends(require_role("admin", "worker"))):
    conn = get_db()
    cur = conn.cursor()

    status_param = request.query_params.get("status")
    params = []

    base_query = """
        SELECT r.id,
               r.applicant_id AS user_id,
               u.name AS user_name,
               u.surname AS user_surname,
               r.animal_id,
               a.name AS animal_name,
               r.note,
               r.created_at,
               r.status
        FROM adoption_requests r
        LEFT JOIN users u ON u.id = r.applicant_id
        LEFT JOIN animals a ON a.id = r.animal_id
        """

    if status_param in ["pending", "approved", "rejected"]:
        base_query += "WHERE r.status = ?"
        params.append(status_param)

    base_query += " ORDER BY r.created_at DESC"

    rows = cur.execute(base_query, params).fetchall()
    requests_list = [dict(row) for row in rows]

    return templates.TemplateResponse(
        "requests_list.html",
        {"request": request, "user": user, "requests": requests_list, "selected_status": status_param,},
    )


@router.get("/requests-page/{request_id}")
def request_detail_page(request_id: int, request: Request, user = Depends(get_current_user)):
    if user is None:
        return RedirectResponse("/login", status_code=303)

    conn = get_db()
    cur = conn.cursor()

    row = cur.execute(
        """
        SELECT r.id,
               r.applicant_id AS user_id,
               u.name AS user_name,
               u.surname AS user_surname,
               r.animal_id,
               a.name AS animal_name,
               r.note,
               r.created_at,
               r.status
        FROM adoption_requests r
        JOIN users u ON u.id = r.applicant_id
        JOIN animals a ON a.id = r.animal_id
        WHERE r.id = ?
        """,
        (request_id,),
    ).fetchone()

    if row is None:
        return RedirectResponse("/requests-page?error=request_not_found", status_code=303)

    data = dict(row)

    if user["role"] == "applicant" and user["id"] != data["user_id"]:
        return RedirectResponse("/requests-page?error=forbidden", status_code=303)

    return templates.TemplateResponse(
        "request_detail.html",
        {"request": request, "user": user, "r": data},
    )

@router.post("/requests-page/{request_id}/approve")
def request_approve_page(
    request_id: int,
    request: Request,
    user = Depends(require_role("admin", "worker")),
):
    conn = get_db()
    cur = conn.cursor()

    # ziskani zadosti
    row = cur.execute(
        """
        SELECT id, applicant_id AS user_id, animal_id, status
        FROM adoption_requests
        WHERE id = ?
        """,
        (request_id,),
    ).fetchone()

    if row is None:
        return RedirectResponse("/requests-page?error=request_not_found", status_code=303)

    if row["status"] == "approved":
        return RedirectResponse(f"/requests-page/{request_id}?error=already_approved",status_code=303)

    if row["status"] != "pending":
        return RedirectResponse(f"/requests-page/{request_id}?error=not_pending",status_code=303)

    animal_id = row["animal_id"]

    # kontrola, jestli uz neni jina approved zadost na tohle zvíře
    already_approved = cur.execute(
        """
        SELECT COUNT(*) AS count
        FROM adoption_requests
        WHERE animal_id = ?
          AND status = 'approved'
          AND id != ?
        """,
        (animal_id, request_id),
    ).fetchone()["count"]

    if already_approved > 0:
        return RedirectResponse(f"/requests-page/{request_id}?error=animal_already_adopted",status_code=303)

    # update status
    cur.execute(
        "UPDATE adoption_requests SET status = 'approved' WHERE id = ?",
        (request_id,),
    )
    conn.commit()

    return RedirectResponse(f"/requests-page/{request_id}", status_code=303)


@router.post("/requests-page/{request_id}/reject")
def request_reject_page(
    request_id: int,
    request: Request,
    user = Depends(require_role("admin", "worker")),
):
    conn = get_db()
    cur = conn.cursor()

    row = cur.execute(
        """
        SELECT id, applicant_id AS user_id, animal_id, status
        FROM adoption_requests
        WHERE id = ?
        """,
        (request_id,),
    ).fetchone()

    if row is None:
        return RedirectResponse("/requests-page?error=request_not_found", status_code=303)

    if row["status"] != "pending":
        return RedirectResponse(f"/requests-page/{request_id}?error=not_pending",status_code=303)

    cur.execute(
        "UPDATE adoption_requests SET status = 'rejected' WHERE id = ?",
        (request_id,),
    )
    conn.commit()

    return RedirectResponse(f"/requests-page/{request_id}", status_code=303)