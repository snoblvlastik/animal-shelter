import sqlite3

from fastapi import APIRouter, HTTPException, Depends
from app.database.database import get_db
from app.models.schemas import PhotoCreate, PhotoOut, PhotoUpdate
from app.routers.login import require_role

router = APIRouter(prefix="/photos", tags=["photos"])

@router.post("/", response_model=PhotoOut)
def add_photo(photo: PhotoCreate, current_user = Depends(require_role("admin", "worker"))):
    conn = get_db()
    cur = conn.cursor()

    #kontrola -> k jednomu zvireti max 5 fotek
    count_photos = cur.execute("SELECT COUNT(*) FROM photos WHERE animal_id = ?", (photo.animal_id,)).fetchone()
    if count_photos[0] >= 5:
        raise HTTPException(status_code=400, detail="Too many photos (max 5)")

    try:
        cur.execute("""INSERT INTO photos (animal_id, url, is_primary) VALUES (?, ?, ?)""", (photo.animal_id, photo.url, photo.is_primary or 0))
        conn.commit()
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=400, detail="Primary photo for this animal already exists")

    photo_id = cur.lastrowid

    row = cur.execute("""SELECT * FROM photos WHERE id=?""", (photo_id,)).fetchone()

    if row is None:
        raise HTTPException(status_code=404, detail="Failed to fetch created photo")

    return PhotoOut(**dict(row))

@router.get("/", response_model=list[PhotoOut])
def list_photos():
    conn = get_db()
    cur = conn.cursor()

    rows = cur.execute("""SELECT * FROM photos""").fetchall()

    data = [PhotoOut(**dict(row)) for row in rows]
    return data

#ziskani fotky pomoci id
@router.get("/{photo_id}", response_model=PhotoOut)
def get_photo_by_id(photo_id: int):
    conn = get_db()
    cur = conn.cursor()

    row = cur.execute("""SELECT * FROM photos WHERE id=?""", (photo_id,)).fetchone()

    if row is None:
        raise HTTPException(status_code=404, detail="Photo not found")

    return PhotoOut(**dict(row))

#ziskani fotky pomoci id zvirete
@router.get("/animal/{animal_id}", response_model=list[PhotoOut])
def get_photos_by_animal(animal_id: int):
    conn = get_db()
    cur = conn.cursor()

    rows = cur.execute("""SELECT * FROM photos WHERE animal_id=?""", (animal_id,)).fetchall()

    data = [PhotoOut(**dict(row)) for row in rows]
    return data

@router.put("/{photo_id}", response_model=PhotoOut)
def update_photo(photo_id: int, data: PhotoUpdate, current_user = Depends(require_role("admin", "worker"))):
    conn = get_db()
    cur = conn.cursor()

    update_data = data.dict(exclude_unset=True)

    if not update_data:
        raise HTTPException(status_code=400, detail="No fields to update")

    #aby nenastali dve primarni fotky na jedno zvire
    if "is_primary" in update_data and update_data["is_primary"] == 1:
        row_animal = cur.execute(
            "SELECT animal_id FROM photos WHERE id = ?",
            (photo_id,)
        ).fetchone()

        if row_animal is None:
            raise HTTPException(status_code=404, detail="Photo not found")

        animal_id = row_animal[0]

        # zrušíme primární flag u všech fotek toho zvířete
        cur.execute(
            "UPDATE photos SET is_primary = 0 WHERE animal_id = ?",
            (animal_id,)
        )
        conn.commit()

    fields = []
    values = []

    for field, value in update_data.items():
        fields.append(f"{field} = ?")
        values.append(value)

    values.append(photo_id)

    try:
        cur.execute(f"""
            UPDATE photos
            SET {', '.join(fields)}
            WHERE id = ?
        """, values)
        conn.commit()
    except sqlite3.IntegrityError:
        raise HTTPException(
            status_code=400,
            detail="Photo with this primary value already exists for this animal"
        )

    row = cur.execute("""
        SELECT id, animal_id, url, is_primary
        FROM photos
        WHERE id = ?
    """, (photo_id,)).fetchone()

    if row is None:
        raise HTTPException(status_code=404, detail="Photo not found")

    return PhotoOut(**dict(row))

@router.delete("/{photo_id}")
def delete_photo(photo_id: int, current_user = Depends(require_role("admin", "worker"))):
    conn = get_db()
    cur = conn.cursor()

    cur.execute("""DELETE FROM photos WHERE id = ?""", (photo_id,))
    conn.commit()

    if cur.rowcount == 0:
        raise HTTPException(status_code=404, detail="Photo not found")

    return {"message" : "Photo deleted"}