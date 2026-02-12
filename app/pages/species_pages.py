import sqlite3

from fastapi import APIRouter, Request, Depends, Form
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from app.database.database import get_db
from app.routers.login import require_role

router = APIRouter(tags=["species_pages"])

templates = Jinja2Templates(directory="app/templates")

@router.get("/species-page")
def species_manage_page(request: Request, user = Depends(require_role("admin", "worker"))):
    conn = get_db()
    cur = conn.cursor()

    rows = cur.execute(
        "SELECT id, name FROM species ORDER BY name"
    ).fetchall()

    species = [dict(row) for row in rows]

    return templates.TemplateResponse(
        "species_manage.html",
        {"request": request, "user": user, "species": species},
    )


@router.post("/species-page/add")
def species_add_page(
    request: Request,
    name: str = Form(...),
    user = Depends(require_role("admin", "worker")),
):
    conn = get_db()
    cur = conn.cursor()

    try:
        cur.execute("INSERT INTO species (name) VALUES (?)", (name,))
        conn.commit()
    except sqlite3.IntegrityError:
        return RedirectResponse("/species-page?error=species_exists",status_code=303)

    return RedirectResponse("/species-page", status_code=303)


@router.post("/species-page/{species_id}/delete")
def species_delete_page(
    species_id: int,
    request: Request,
    user = Depends(require_role("admin", "worker")),
):
    conn = get_db()
    cur = conn.cursor()

    # kontrola, zda není použito u animals
    cnt_row = cur.execute(
        "SELECT COUNT(*) AS count FROM animals WHERE species_id = ?",
        (species_id,),
    ).fetchone()

    if cnt_row["count"] > 0:
        return RedirectResponse("/species-page?error=species_in_use",status_code=303)

    cur.execute("DELETE FROM species WHERE id = ?", (species_id,))
    conn.commit()

    if cur.rowcount == 0:
        return RedirectResponse("/species-page?error=species_not_found",status_code=303)

    return RedirectResponse("/species-page", status_code=303)