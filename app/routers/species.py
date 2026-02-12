from fastapi import APIRouter, HTTPException, Depends
from app.database.database import get_db
from app.models.schemas import SpeciesCreate, SpeciesOut
from app.routers.login import require_role

router = APIRouter(prefix="/species", tags=["species"])

@router.post("/", response_model=SpeciesOut)
def create_species(species: SpeciesCreate, current_user = Depends(require_role("admin", "worker"))):
    conn = get_db()
    cur = conn.cursor()

    try:
        cur.execute("""INSERT INTO species (name) VALUES (?)""", (species.name,))
        conn.commit()
    except:
        raise HTTPException(status_code=400, detail="Species already exists")

    species_id = cur.lastrowid

    row = cur.execute("""SELECT id, name FROM species WHERE id = ?""", (species_id,)).fetchone()

    return SpeciesOut(**dict(row))

@router.get("/", response_model=list[SpeciesOut])
def list_species():
    conn = get_db()
    cur = conn.cursor()

    rows = cur.execute("""SELECT * FROM species ORDER BY name""").fetchall()

    data = [SpeciesOut(**dict(row)) for row in rows]
    return data

@router.get("/{species_id}", response_model=SpeciesOut)
def get_species_by_id(species_id: int):
    conn = get_db()
    cur = conn.cursor()

    row = cur.execute("""
        SELECT * FROM species WHERE id = ?""", (species_id,)).fetchone()

    if row is None:
        raise HTTPException(status_code=404, detail="Species not found")

    data = dict(row)
    return SpeciesOut(**data)

@router.put("/{species_id}", response_model=SpeciesOut)
def update_species(species_id: int, data: SpeciesCreate, current_user = Depends(require_role("admin", "worker"))):
    conn = get_db()
    cur = conn.cursor()

    cur.execute("UPDATE species SET name = ? WHERE id = ?", data.name, species_id)
    conn.commit()

    row = cur.execute("""SELECT * FROM species WHERE id = ?""", (species_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Species not found")

    return SpeciesOut(**dict(row))

@router.delete("/{species_id}")
def delete_species(species_id: int, current_user = Depends(require_role("admin", "worker"))):
    conn = get_db()
    cur = conn.cursor()

    cur.execute("DELETE FROM species WHERE id = ?", (species_id,))
    conn.commit()

    if cur.rowcount == 0:
        raise HTTPException(status_code=404, detail="Species not found")

    return {"message": "Species deleted"}