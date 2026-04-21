import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from uuid import uuid7
import re

import cv2
import numpy as np
import uvicorn
from fastapi import FastAPI, UploadFile, Request, HTTPException
from fastapi.responses import JSONResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from insightface.app import FaceAnalysis
from qdrant_client import QdrantClient, models


_providers = [
    p.strip()
    for p in os.getenv(
        "INSIGHTFACE_PROVIDERS",
        "CoreMLExecutionProvider,CPUExecutionProvider",
    ).split(",")
    if p.strip()
]

insightface_app = FaceAnalysis(
    name="antelopev2",
    providers=_providers,
    allowed_modules=["detection", "recognition"],
    root="./"
)
insightface_app.prepare(ctx_id=0, det_size=(640, 640))
COLLECTION_NAME = "celebrities"
ALLOWED_CONTENT_TYPES = {"image/png", "image/jpeg"}


class InvalidImageError(Exception):
    """Raised when OpenCV cannot decode the uploaded image."""


class NoFaceDetectedError(Exception):
    """Raised when an image is readable but no face is detected."""

def clean_person_name(filename_stem: str) -> str:
    """Turn a dataset filename stem like 'Aaron-Eckhart0' into 'Aaron Eckhart'.

    Strips trailing digits and replaces hyphens with spaces.
    """
    without_trailing_digits = re.sub(r"\d+$", "", filename_stem)
    return without_trailing_digits.replace("-", " ")


def generate_embeddings(image_path: str) -> np.ndarray:
    print(f"Generating embeddings for {image_path}...")
    img = cv2.imread(image_path)
    if img is None:
        raise InvalidImageError

    faces = insightface_app.get(img)
    if not faces:
        raise NoFaceDetectedError

    face = faces[0]
    embedding = face.embedding
    print(f"Generated embedding of length {len(embedding)} for {image_path}")
    return embedding


URL = os.getenv("QDRANT_URL")
client = QdrantClient(url=URL)

@asynccontextmanager
async def initialize_qdrant(_: FastAPI):
    # Initialize the Qdrant client and create a collection if it doesn't exist
    response = client.get_collections()
    if COLLECTION_NAME not in [collection.name for collection in response.collections]:
        print("Creating 'photos' collection in Qdrant...")
        client.create_collection(
            collection_name=COLLECTION_NAME,
            vectors_config=models.VectorParams(size=512, distance=models.Distance.COSINE)
        )

        images_path = 'images'
        for filename in os.listdir(images_path):
            full_path = os.path.join(images_path, filename)
            try:
                embeddings = generate_embeddings(full_path)
            except (InvalidImageError, NoFaceDetectedError):
                print(f"No usable face detected in {filename}, skipping...")
                continue
            person_name = clean_person_name(os.path.splitext(filename)[0])
            client.upsert(
                collection_name=COLLECTION_NAME,
                points=[
                    models.PointStruct(
                        id=uuid7(),
                        vector=embeddings,
                        payload={"filename": filename, "name": person_name, "timestamp": datetime.now(timezone.utc).isoformat()}
                    )
                ]
        )
    yield

app = FastAPI(lifespan=initialize_qdrant)


@app.exception_handler(HTTPException)
async def http_exception_handler(_: Request, exc: HTTPException):
    return JSONResponse(status_code=exc.status_code, content={"error": exc.detail})


templates = Jinja2Templates(directory="templates")
app.mount("/static", StaticFiles(directory="static"), name="static")
app.mount("/images", StaticFiles(directory="images"), name="images")

@app.get("/")
async def root(request: Request):
    return templates.TemplateResponse(request, "index.html")


@app.post("/photos/search")
async def search_photo(photo_file: UploadFile):
    if photo_file.content_type not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(
            status_code=400,
            detail="Please upload a PNG or JPG image.",
        )

    temp_file_path = f"/tmp/{photo_file.filename}"
    with open(temp_file_path, "wb") as f:
        f.write(await photo_file.read())

    try:
        embeddings = generate_embeddings(temp_file_path)
    except InvalidImageError:
        raise HTTPException(
            status_code=400,
            detail="Could not read the uploaded image. Please upload a valid PNG or JPG file.",
        )
    except NoFaceDetectedError:
        raise HTTPException(
            status_code=422,
            detail="No face detected in the uploaded image.",
        )

    try:
        response = client.query_points(
            collection_name=COLLECTION_NAME,
            query=embeddings,
            limit=5,
            score_threshold=0.4,
            with_payload=True,
        )
    except Exception:
        raise HTTPException(status_code=503, detail="Search service unavailable.")

    matches = []
    for point in response.points:
        payload = point.payload or {}
        filename = payload.get("filename", "")
        stored_name = payload.get("name") or os.path.splitext(filename)[0]
        matches.append({
            "name": clean_person_name(stored_name),
            "filename": filename,
            "score": float(point.score),
        })

    return {
        "query_filename": photo_file.filename,
        "matches": matches,
    }



if __name__ == "__main__":
    uvicorn.run(app="main:app", host="0.0.0.0", port=8000, reload=True)
