from fastapi import FastAPI
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles


from app.routers.users import router as user_router
from app.routers.animals import router as animal_router
from app.routers.species import router as species_router
from app.routers.photos import router as photos_router
from app.routers.requests import router as requests_router
from app.routers.login import router as auth_router

from app.pages.animals_pages import router as animals_pages_router
from app.pages.requests_pages import router as requests_pages_router
from app.pages.users_pages import router as users_pages_router
from app.pages.profile_pages import router as profile_pages_router
from app.pages.auth_pages import router as auth_pages_router
from app.pages.species_pages import router as species_pages_router




app = FastAPI()

templates = Jinja2Templates(directory="app/templates")

app.include_router(user_router)
app.include_router(animal_router)
app.include_router(species_router)
app.include_router(photos_router)
app.include_router(requests_router)
app.include_router(auth_router)

app.include_router(auth_pages_router)
app.include_router(profile_pages_router)
app.include_router(animals_pages_router)
app.include_router(requests_pages_router)
app.include_router(users_pages_router)
app.include_router(species_pages_router)


app.mount("/static", StaticFiles(directory="app/static"), name="static")
app.mount("/uploads", StaticFiles(directory="app/photos"), name="uploads")