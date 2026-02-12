from pydantic import BaseModel, EmailStr


class UserBase(BaseModel):
    email: str
    name: str
    surname: str
    phone: str
    role: str

class UserCreate(UserBase):
    password: str

class UserOut(UserBase):
    id: int

class UserUpdate(UserBase):
    email: EmailStr | None = None
    name: str | None = None
    surname: str | None = None
    phone: str | None = None
    role: str | None = None


class SpeciesBase(BaseModel):
    name: str

class SpeciesCreate(SpeciesBase):
    pass

class SpeciesOut(SpeciesBase):
    id: int


class AnimalBase(BaseModel):
    name: str
    species_id: int
    age: int | None = None
    sex: str
    description: str
    date_of_arrival: str | None = None

class AnimalCreate(AnimalBase):
    pass

class AnimalOut(AnimalBase):
    id: int

class AnimalUpdate(BaseModel):
    name: str | None = None
    species_id: int | None = None
    age: int | None = None
    sex: str | None = None
    description: str | None = None
    date_of_arrival: str | None = None


class PhotoBase(BaseModel):
    animal_id: int
    url: str
    is_primary: int | None = 0

class PhotoCreate(PhotoBase):
    pass

class PhotoOut(PhotoBase):
    id: int

class PhotoUpdate(PhotoBase):
    url: str | None = None
    is_primary: int | None = None


class RequestBase(BaseModel):
    user_id: int
    animal_id: int
    note: str | None = None

class RequestCreate(RequestBase):
    pass

class RequestOut(RequestBase):
    id: int
    status: str
    created_at: str