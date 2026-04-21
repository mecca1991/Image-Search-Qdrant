# Image Search with Qdrant

A small face-search demo built with FastAPI, Qdrant, and InsightFace. Upload a face image and the app returns the closest celebrity matches from the indexed dataset.

Stack: `FastAPI` · `Qdrant` · `InsightFace/antelopev2` · `Jinja2` · vanilla JS

## Quick Start

### Docker Compose

```bash
git clone <this-repo> vector-search
cd vector-search

# Populate ./images/
uv run dataset.py

# Start Qdrant + app
docker compose up --build
```

Open `http://localhost:8000`.

### Local Dev

```bash
uv sync
uv run dataset.py
docker compose up -d qdrant
QDRANT_URL=http://localhost:6333 uv run main.py
```

## What To Expect

- The first run is slow because the app downloads the InsightFace model files into `./models/` and generates embeddings for the dataset.
- The extracted model pack must live at `models/antelopev2/*.onnx`.
- The app creates a Qdrant collection named `celebrities` with `size=512` and cosine distance.
- Query uploads must be `PNG`, `JPG`, or `JPEG`.

## Dataset

`uv run dataset.py` downloads the public Hugging Face dataset `ares1123/celebrity_dataset`, shuffles it, and writes 1,000 images into `./images/`.

You can also replace `./images/` with your own face images. Filenames are converted into display names by stripping trailing digits and replacing hyphens with spaces, so names like `Henry-Cavill8.jpg` display as `Henry Cavill`.

## Current Behavior

- If no face is detected in the uploaded image, the UI shows an error.
- If no similar face passes the score threshold, the UI shows an empty-state message.
- Search returns the top 5 matches with payload-backed names and similarity scores.

## Repo Layout

```text
vector-search/
├── main.py
├── dataset.py
├── Dockerfile
├── docker-compose.yaml
├── templates/
├── static/
├── images/
├── models/
└── data/qdrant/
```

## Qdrant Dashboard

Qdrant's web UI is available at `http://localhost:6333/dashboard`.

## Reset

To rebuild the collection from scratch:

```bash
docker compose down
rm -rf data/qdrant
docker compose up --build
```

To also clear the downloaded model cache:

```bash
rm -rf models
```

## Credits

- Dataset: [ares1123/celebrity_dataset](https://huggingface.co/datasets/ares1123/celebrity_dataset)
- Face embeddings: [InsightFace](https://github.com/deepinsight/insightface) with `antelopev2`
