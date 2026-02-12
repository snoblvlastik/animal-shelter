import os
import uuid
import sqlite3
from datetime import datetime

from fastapi import APIRouter, Request, Depends, Form, UploadFile, File
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from app.database.database import get_db
from app.routers.login import get_current_user, require_role

router = APIRouter(tags=["animals_pages"])

templates = Jinja2Templates(directory="app/templates")

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PHOTOS_DIR = os.path.join(BASE_DIR, "photos")
os.makedirs(PHOTOS_DIR, exist_ok=True)

@router.get("/animals-page")
def animals_page(request: Request, user = Depends(get_current_user)):
    conn = get_db()
    cur = conn.cursor()

    # species pro filtr
    species_rows = cur.execute(
        "SELECT id, name FROM species ORDER BY name"
    ).fetchall()
    species = [dict(row) for row in species_rows]

    # filtr podle query param
    species_param = request.query_params.get("species")
    selected_species = None
    params = []

    base_query = """
        SELECT a.id,
               a.name,
               a.age,
               a.sex,
               a.description,
               a.date_of_arrival,
               s.name AS species_name,
               p.url AS photo_url
        FROM animals a
        JOIN species s ON a.species_id = s.id
        LEFT JOIN photos p ON p.animal_id = a.id AND p.is_primary = 1
    """

    if species_param and species_param.isdigit():
        selected_species = int(species_param)
        base_query += " WHERE a.species_id = ?"
        params.append(selected_species)

    base_query += " ORDER BY a.id"

    rows = cur.execute(base_query, params).fetchall()
    animals = [dict(row) for row in rows]

    return templates.TemplateResponse(
        "animals.html",
        {
            "request": request,
            "user": user,
            "animals": animals,
            "species": species,
            "selected_species": selected_species,
        }
    )


@router.get("/animals-page/add")
def animal_add_page(request: Request, user = Depends(require_role("admin", "worker"))):
    conn = get_db()
    cur = conn.cursor()

    species_rows = cur.execute(
        "SELECT id, name FROM species ORDER BY name"
    ).fetchall()
    species = [dict(row) for row in species_rows]

    return templates.TemplateResponse(
        "animal_add.html",
        {"request": request, "user": user, "species": species}
    )


@router.post("/animals-page/add")
def animal_add(
    request: Request,
    name: str = Form(...),
    species_id: int = Form(...),
    age: str | None = Form(None),
    sex: str = Form(...),
    date_of_arrival: str | None = Form(None),
    description: str = Form(""),
    photos: list[UploadFile] = File(None),
    user = Depends(require_role("admin", "worker")),
):
    conn = get_db()
    cur = conn.cursor()

    age_value = None
    if age is not None and age != "":
        try:
            age_value = int(age)
        except ValueError:
            return RedirectResponse("/animals-page/add?error=invalid_age", status_code=303)
        if age_value <= 0:
            return RedirectResponse("/animals-page/add?error=invalid_age", status_code=303)
    #vlozeni zvirete
    try:
        cur.execute(
            """
            INSERT INTO animals (name, species_id, age, sex, description, date_of_arrival)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (name, species_id, age_value, sex, description, date_of_arrival),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        return RedirectResponse("/animals-page/add?error=insert_failed", status_code=303)

    animal_id = cur.lastrowid

    #zpracovani fotek
    if photos:
        is_first = True

        for upload in photos:
            if not upload.filename:
                continue

            # přípona
            _, ext = os.path.splitext(upload.filename)
            if not ext:
                ext = ".jpg"

            # unikátní jméno souboru
            filename = f"{animal_id}_{uuid.uuid4().hex}{ext}"
            save_path = os.path.join(PHOTOS_DIR, filename)

            # uložit fyzický soubor
            with open(save_path, "wb") as f:
                f.write(upload.file.read())

            # url, kterou budeš používat v HTML
            url = f"/uploads/{filename}"

            # první fotka = primary, ostatní 0
            is_primary = 1 if is_first else 0
            is_first = False

            cur.execute(
                """
                INSERT INTO photos (animal_id, url, is_primary)
                VALUES (?, ?, ?)
                """,
                (animal_id, url, is_primary),
            )

        conn.commit()

    return RedirectResponse("/animals-page", status_code=303)



@router.get("/animals-page/{animal_id}")
def animal_detail_page(animal_id: int, request: Request, user = Depends(get_current_user)):
    conn = get_db()
    cur = conn.cursor()

    row = cur.execute(
        """
        SELECT a.id,
               a.name,
               a.age,
               a.sex,
               a.description,
               a.date_of_arrival,
               s.name AS species_name
        FROM animals a
        JOIN species s ON a.species_id = s.id
        WHERE a.id = ?
        """,
        (animal_id,),
    ).fetchone()

    if row is None:
        return RedirectResponse("/animals-page?error=animal_not_found", status_code=303)

    animal = dict(row)

    photo_rows = cur.execute(
        """
        SELECT id, url, is_primary
        FROM photos
        WHERE animal_id = ?
        """,
        (animal_id,),
    ).fetchall()

    photos = [dict(r) for r in photo_rows]

    return templates.TemplateResponse(
        "animal_detail.html",
        {"request": request, "user": user, "animal": animal, "photos": photos},
    )

@router.post("/animals-page/{animal_id}/request")
def animal_create_request_page(
    animal_id: int,
    request: Request,
    note: str = Form(""),
    user = Depends(require_role("applicant")),
):
    conn = get_db()
    cur = conn.cursor()

    animal_row = cur.execute(
        "SELECT id FROM animals WHERE id = ?",
        (animal_id,)
    ).fetchone()
    if animal_row is None:
        return RedirectResponse("/animals-page?error=animal_not_found", status_code=303)

    already_approved = cur.execute(
        """
        SELECT COUNT(*) AS count
        FROM adoption_requests
        WHERE animal_id = ?
          AND status = 'approved'
        """,
        (animal_id,),
    ).fetchone()["count"]

    if already_approved > 0:
        return RedirectResponse(
            f"/animals-page/{animal_id}?error=has_been_approved",
            status_code=303
        )

    already_applied = cur.execute(
        """
        SELECT COUNT(*) AS count
        FROM adoption_requests
        WHERE applicant_id = ?
          AND animal_id = ?
          AND status IN ('pending', 'approved')
        """,
        (user["id"], animal_id),
    ).fetchone()["count"]

    if already_applied > 0:
        return RedirectResponse(
                f"/animals-page/{animal_id}?error=already_applied",
                status_code=303
            )

    created_at = datetime.now().isoformat()

    cur.execute(
        """
        INSERT INTO adoption_requests (applicant_id, animal_id, note, created_at)
        VALUES (?, ?, ?, ?)
        """,
        (user["id"], animal_id, note, created_at),
    )
    conn.commit()

    return RedirectResponse("/my-requests", status_code=303)



@router.post("/animals-page/{animal_id}/delete")
def animal_delete_page(
    animal_id: int,
    request: Request,
    user = Depends(require_role("admin", "worker")),
):
    conn = get_db()
    cur = conn.cursor()

    row = cur.execute(
        """
        SELECT COUNT(*) AS pending_count
        FROM adoption_requests
        WHERE animal_id = ? AND status = 'pending'
        """,
        (animal_id,),
    ).fetchone()

    if row["pending_count"] > 0:
        return RedirectResponse(
            f"/animals-page/{animal_id}?error=has_pending_requests",
            status_code=303
        )

    cur.execute("DELETE FROM animals WHERE id = ?", (animal_id,))
    conn.commit()

    return RedirectResponse("/animals-page", status_code=303)
