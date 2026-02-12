from datetime import datetime

from fastapi import APIRouter, HTTPException, Depends
from app.database.database import get_db
from app.models.schemas import RequestCreate, RequestOut
from app.routers.login import require_role, get_current_user

router = APIRouter(prefix="/requests", tags=["adoption_requests"])

@router.post("/", response_model=RequestOut)
def create_request(request: RequestCreate, current_user = Depends(require_role("applicant"))): #jen aplikant? popremyslet...
    conn = get_db()
    cur = conn.cursor()

    if request.user_id != current_user["id"]:
        raise HTTPException(status_code=403, detail="You can't create requests for other user")

    #ma uz zvire schvalenou zadost?
    already_approved = cur.execute("""
                                   SELECT COUNT(*) AS count 
                                   FROM adoption_requests 
                                   WHERE animal_id = ? 
                                     AND status = 'approved'""", (request.animal_id,)).fetchone()["count"]
    if already_approved > 0:
        raise HTTPException(status_code=400, detail="This animal already has an approved adoption request")

    #ma uz uzivatel podanou zadost na konkretni zvire?
    already_applied = cur.execute("""
                                  SELECT COUNT(*) AS count 
                                  FROM adoption_requests 
                                  WHERE applicant_id = ? 
                                    AND animal_id = ? 
                                    AND status IN ('pending', 'approved')""", (request.user_id, request.animal_id)).fetchone()["count"]
    if already_applied > 0:
        raise HTTPException(status_code=400, detail="You already have an active request for this animal")

    #vytvoreni nove zadosti
    created_at = datetime.now().isoformat()

    cur.execute("""
        INSERT INTO adoption_requests (applicant_id, animal_id, note, created_at) VALUES (?, ?, ?, ?)""",
                (request.user_id, request.animal_id, request.note, created_at))
    conn.commit()

    request_id = cur.lastrowid

    row = cur.execute("""SELECT id, applicant_id as user_id, animal_id, note, created_at, status FROM adoption_requests WHERE id = ?""", (request_id,)).fetchone()

    return RequestOut(**dict(row))

@router.get("/", response_model=list[RequestOut])
def list_requests(current_user = Depends(require_role("admin", "worker"))):
    conn = get_db()
    cur = conn.cursor()

    rows = cur.execute("""SELECT id, applicant_id as user_id, animal_id, note, created_at, status FROM adoption_requests ORDER BY created_at DESC""").fetchall()

    data = [RequestOut(**dict(row)) for row in rows]
    return data

#get podle user id
@router.get("/user/{user_id}", response_model=list[RequestOut])
def get_request_by_user_id(user_id: int, current_user = Depends(get_current_user)):
    conn = get_db()
    cur = conn.cursor()

    if current_user is None:
        raise HTTPException(status_code=401, detail="Not authenticated")

    if current_user["role"] != "admin" and current_user["role"] != "worker" and current_user["id"] != user_id:
        raise HTTPException(status_code=403, detail="You can't access another user's requests")

    rows = cur.execute("""SELECT id, applicant_id as user_id, animal_id, note, created_at, status FROM adoption_requests WHERE applicant_id = ? ORDER BY created_at DESC""", (user_id,)).fetchall()

    return [RequestOut(**dict(row)) for row in rows]

#get podle animal id
@router.get("/animal/{animal_id}", response_model=list[RequestOut])
def get_request_by_animal_id(animal_id: int, current_user = Depends(require_role("admin", "worker"))):
    conn = get_db()
    cur = conn.cursor()

    rows = cur.execute("""SELECT id, applicant_id as user_id, animal_id, note, created_at, status FROM adoption_requests WHERE animal_id = ? ORDER BY created_at DESC""", (animal_id,)).fetchall()

    return [RequestOut(**dict(row)) for row in rows]

#get request by id
@router.get("/{request_id}", response_model=RequestOut)
def get_request_by_id(request_id: int, current_user = Depends(get_current_user)):
    conn = get_db()
    cur = conn.cursor()

    if current_user is None:
        raise HTTPException(status_code=401, detail="Not authenticated")

    row = cur.execute("""SELECT id, applicant_id as user_id, animal_id, note, created_at, status FROM adoption_requests WHERE id = ?""", (request_id,)).fetchone()

    data = dict(row)
    if current_user["role"] == "applicant" and current_user["id"] != data["user_id"]:
        raise HTTPException(status_code=403, detail="You can't access another user's request")

    return RequestOut(**data)

@router.delete("/{request_id}")
def delete_request(request_id: int, current_user = Depends(get_current_user)):
    if current_user is None:
        raise HTTPException(status_code=401, detail="Not authenticated")

    conn = get_db()
    cur = conn.cursor()

    row = cur.execute("""
                      SELECT id, applicant_id, status
                      FROM adoption_requests
                      WHERE id = ?
                      """, (request_id,)).fetchone()

    if row is None:
        raise HTTPException(status_code=404, detail="Request not found")

    if current_user["role"] == "applicant":
        if row["applicant_id"] != current_user["id"]:
            raise HTTPException(status_code=403, detail="You can't delete another user's request")
        if row["status"] != "pending":
            raise HTTPException(status_code=400, detail="Only pending requests can be cancelled")

    if current_user["role"] in ("worker", "admin"):
        pass

    cur.execute("""DELETE FROM adoption_requests WHERE id = ?""", (request_id,))
    conn.commit()

    return {"message": "Request deleted"}

#schvaleni zadosti
@router.put("/{request_id}/approve", response_model=RequestOut)
def approve_request(request_id: int, current_user = Depends(require_role("admin", "worker"))):
    conn = get_db()
    cur = conn.cursor()

    #ziskani zadosti
    row = cur.execute("""SELECT id, applicant_id AS user_id, animal_id, status FROM adoption_requests WHERE id = ?""", (request_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Request not found")
    if row["status"] == "approved":
        raise HTTPException(status_code=400, detail="Request already approved")

    #lze schvalit jen pending zadost
    if row["status"] != "pending":
        raise HTTPException(status_code=400, detail="Only pending requests can be approved")

    #kontrola, zda uz nejaka jina zadost na aktualni zvire neni schvalena
    animal_id = row["animal_id"]

    already_approved = cur.execute("""
                           SELECT COUNT(*) AS count 
                           FROM adoption_requests 
                           WHERE animal_id = ? 
                             AND status = 'approved' 
                             AND  id != ?""", (animal_id, request_id)).fetchone()
    if already_approved["count"] > 0:
        raise HTTPException(status_code=400, detail="This animal already has an approved adoption request")

    #aktualizace status na approved
    cur.execute("""UPDATE adoption_requests SET status = 'approved' WHERE id = ?""", (request_id,))
    conn.commit()

    #vraceni aktualniho stavu zadosti
    row = cur.execute("""SELECT id, applicant_id as user_id, animal_id, note, created_at, status FROM adoption_requests WHERE id = ?""", (request_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Request not found")

    return RequestOut(**dict(row))

#odmitnuti zadosti
@router.put("/{request_id}/reject", response_model=RequestOut)
def reject_request(request_id: int, current_user = Depends(require_role("admin", "worker"))):
    conn = get_db()
    cur = conn.cursor()

    #ziskani zadosti
    row = cur.execute("""SELECT id, applicant_id AS user_id, animal_id, status
                         FROM adoption_requests
                         WHERE id = ?""", (request_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Request not found")

    #jen pending zadost jde zamitnout
    if row["status"] != "pending":
        raise HTTPException(status_code=400, detail="Only pending requests can be rejected")

    #dale nastaveni na rejected a vraceni aktualizovane zadosti
    cur.execute("""UPDATE adoption_requests SET status = 'rejected' WHERE id = ?""", (request_id,))
    conn.commit()

    row = cur.execute("""SELECT id, applicant_id as user_id, animal_id, note, created_at, status FROM adoption_requests WHERE id = ?""", (request_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Request not found")

    return RequestOut(**dict(row))




