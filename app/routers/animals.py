from fastapi import APIRouter, HTTPException, Depends
from app.database.database import get_db
from app.models.schemas import AnimalCreate, AnimalOut, AnimalUpdate
from app.routers.login import require_role

router = APIRouter(prefix="/animals", tags=["animals"])

@router.post("/add_animal", response_model=AnimalOut)
def add_animal(animal:AnimalCreate, current_user = Depends(require_role("admin", "worker"))):
    conn = get_db()
    cur = conn.cursor()

    #kontrola veku
    if animal.age <= 0:
        raise HTTPException(status_code=400, detail="Age cannot be negative")

    cur.execute("""
        INSERT INTO animals (name, species_id, age, sex, description, date_of_arrival) VALUES (?, ?, ?, ?, ?, ?)""",
        (animal.name, animal.species_id, animal.age, animal.sex, animal.description, animal.date_of_arrival))
    conn.commit()

    animal_id = cur.lastrowid

    row = cur.execute("""
        SELECT id, name, species_id, age, sex, description, date_of_arrival
        FROM animals
        WHERE id = ?
        """, (animal_id,)).fetchone()

    if row is None:
        raise HTTPException(status_code=500, detail="Failed to fetch newly created animal")

    return AnimalOut(**dict(row))

@router.get("/", response_model=list[AnimalOut])
def list_animals():
    conn = get_db()
    cur = conn.cursor()

    rows = cur.execute("""SELECT * FROM animals""").fetchall()

    data = [AnimalOut(**dict(row)) for row in rows]
    return data

@router.get("/{animal_id}", response_model=AnimalOut)
def get_animal_by_id(animal_id: int):
    conn = get_db()
    cur = conn.cursor()

    row = cur.execute("""
        SELECT * FROM animals WHERE id = ?""", (animal_id,)).fetchone()

    if row is None:
        raise HTTPException(status_code=404, detail="Animal not found")

    data = dict(row)
    return AnimalOut(**data)

@router.put("/{animal_id}", response_model=AnimalOut)
def update_animal(animal_id: int, animal: AnimalUpdate, current_user = Depends(require_role("admin", "worker"))):
    conn = get_db()
    cur = conn.cursor()

    update_data = animal.dict(exclude_unset=True)

    if "age" in update_data and update_data["age"] is not None and update_data["age"] <= 0:
        raise HTTPException(status_code=400, detail="Age cannot be negative")

    if not update_data:
        raise HTTPException(status_code=400, detail="No fields to update")

    fields = []
    values = []

    for field, value in update_data.items():
        fields.append(f"{field}=?")
        values.append(value)

    values.append(animal_id)

    cur.execute(f"""UPDATE animals SET {', '.join(fields)} WHERE id = ?""", values)
    conn.commit()

    row = cur.execute("""SELECT * FROM animals WHERE id = ?""", (animal_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Animal not found")

    return AnimalOut(**dict(row))

@router.delete("/{animal_id}")
def delete_animal(animal_id: int, current_user = Depends(require_role("admin", "worker"))):
    conn = get_db()
    cur = conn.cursor()

    #zjistovani jake zadosti ke zvireti existuji
    row = cur.execute(""" SELECT 
    SUM(CASE WHEN status = 'pending' THEN 1 ELSE 0 END) AS pending_count FROM adoption_requests WHERE animal_id = ?""", (animal_id,)).fetchone()

    pending_count = row["pending_count"] or 0

    #pokud existuje pending zadost, neda se zvire smazat
    if pending_count > 0:
        raise HTTPException(status_code=400, detail="Cannot delete animal that has pending adoption requests")

    cur.execute("""DELETE FROM animals WHERE id = ?""", (animal_id,))
    conn.commit()

    if cur.rowcount == 0:
        raise HTTPException(status_code=404, detail="Animal not found")

    return { "message" : "Animal deleted" }