# Image Search with Qdrant — Demo

A small face-recognition image search app. Upload a photo, and the app returns the five closest celebrity faces from an indexed dataset of ~1,000 images, ranked by cosine similarity.

Stack: **FastAPI** (Python 3.14) · **Qdrant** (vector DB, via Docker) · **InsightFace / antelopev2** (512-dim face embeddings) · **Jinja2 + vanilla JS** (minimal editorial-style frontend).

## Prerequisites

- **Docker** + **Docker Compose** — the simplest path. Docker Desktop, OrbStack, or plain Docker Engine all work.
- *(Optional, for dev)* **Python 3.14** and **[uv](https://github.com/astral-sh/uv)** — only needed if you want to hack on the code without rebuilding a container each time.

## Quick start (Docker Compose)

```bash
# 1. Clone
git clone <this-repo> vector-search && cd vector-search

# 2. Populate ./images/ (see "Getting the dataset" below)
uv run dataset.py        # or: copy your own images into ./images/

# 3. Start everything — Qdrant + FastAPI + InsightFace
docker compose up --build
```

Then open **http://localhost:8000**, drop in any photo of a face, and you'll see the five closest matches from the dataset with similarity scores.

> **First run is slow.** On the first `docker compose up`, the app container downloads the InsightFace model weights (~hundreds of MB into `./models/`) and generates embeddings for every image in `./images/`. Expect several minutes. Subsequent runs are instant because the Qdrant collection and model cache both persist on disk.
>
> **Model folder layout matters.** When the app starts, the extracted `antelopev2` directory should sit directly under `./models/`, with the ONNX files inside it, for example: `models/antelopev2/*.onnx`. If those files are nested one level deeper or left zipped, InsightFace will not load the model pack correctly.

### Without Docker (local dev loop)

If you'd rather run the Python app directly against a containerized Qdrant — useful for fast iteration, `--reload`, and avoiding rebuilds:

```bash
# Install deps
uv sync

# Start Qdrant only
docker compose up -d qdrant

# Populate ./images/ if you haven't
uv run dataset.py

# Run the app on the host
QDRANT_URL=http://localhost:6333 uv run main.py
```

This is also the path to take on Apple Silicon if you want CoreML acceleration — the Docker container uses CPU-only because CoreML isn't reachable from Linux containers. Running the Python app natively on your Mac is noticeably faster.

## Getting the dataset

The app indexes whatever is in `./images/`. You have three options.

### Option A — Use the default celebrity dataset (what `dataset.py` does)

```bash
uv run dataset.py
```

This pulls `ares1123/celebrity_dataset` from Hugging Face, shuffles it, and writes a random sample of **1,000 images** directly into `./images/`. No auth required — the dataset is public. Each file lands as `Person-Name<N>.jpg` (e.g. `Aaron-Eckhart3.jpg`, `Henry-Cavill8.jpg`).

To change the sample size, edit the `head(1000)` call in `dataset.py`. To reshuffle and re-download, just delete `./images/` and run it again.

### Option B — Bring your own images

Any set of image files dropped into `./images/` will be picked up on the next seed.

**Requirements:**

- Query uploads must be `.png`, `.jpg`, or `.jpeg`.
- Seed images in `./images/` should also be standard image files that OpenCV can decode. In practice, sticking to `.png`, `.jpg`, and `.jpeg` is the safest path.
- Each image needs a detectable face — the current setup uses InsightFace, so non-face photos are skipped at seed time.
- Filename stem becomes the display name via `clean_person_name` in `main.py`, which strips trailing digits and converts hyphens to spaces. For the nicest output, follow the `Person-Name<N>.ext` convention (e.g. `Rosa-Parks0.jpg` → "Rosa Parks"). If you can't, edit `clean_person_name` to match your naming scheme — or store the display name you want in the Qdrant payload directly by tweaking the seed loop.

**Workflow:**

```bash
# Wipe any existing data
rm -rf images data/qdrant
docker compose restart qdrant

# Drop your files into ./images/
mkdir -p images
cp /path/to/your/photos/*.jpg images/

# Start the app — it will seed on first run
QDRANT_URL=http://localhost:6333 uv run main.py
```

### Option C — Use a different Hugging Face dataset

If you want the "download-into-`./images/`" convenience but with a different dataset, adapt `dataset.py`:

```python
import pandas as pd

def get_datasets():
    df = pd.read_parquet(
        "hf://datasets/<user>/<dataset-name>/data/<shard>.parquet"
    )
    df = df.sample(frac=1).reset_index(drop=True).head(1000)
    for row in df["image"].tolist():
        with open(f"images/{row['path']}", "wb") as f:
            f.write(row["bytes"])
```

Prerequisites for this shortcut:

- The dataset must be public, or you must be logged in via `huggingface-cli login`.
- The column structure must match (`image` column containing `{path, bytes}` objects). Most HF image datasets follow this shape, but some use `image` as a PIL object or a URL — in that case you'll need to adapt the loop to materialize bytes on disk.

### Switching away from face recognition

If your dataset isn't faces (products, landscapes, fashion, scenes, etc.), the default InsightFace pipeline won't work — it will reject everything as "no face detected." You have two choices:

1. **Swap the embedding model.** Replace the `FaceAnalysis` setup and `generate_embeddings` in `main.py` with a general-purpose vision model (DINOv2, SigLIP, CLIP — any of them will do). Match your Qdrant `size=` to the new model's output dimension (e.g. DINOv2-base is 768, not 512).
2. **Stick with faces, swap the dataset.** If you just want a different set of faces (your own photos, a different celebrity set, a specific subculture), keep the code and only change the images.

The embedding model choice determines what kind of "similarity" the system finds. With the current InsightFace setup, similarity means face similarity, not general product or scene similarity.

## Project Structure

```
vector-search/
├── main.py                  # FastAPI app: lifespan seed + /photos/search endpoint
├── dataset.py               # One-shot: download the celebrity dataset from Hugging Face
├── templates/
│   └── index.html           # Single-page Jinja2 template
├── static/
│   ├── styles.css           # Frontend styles
│   └── main.js              # Upload validation, loading state, messages, and result rendering
├── images/                  # Dataset (populated by `uv run dataset.py`)
├── data/qdrant/             # Qdrant persistent storage (gitignored)
├── docker-compose.yaml      # Qdrant + app container config
└── Dockerfile               # App image build
```

## How it works

1. **Seeding** (one-time, on first start): `main.py`'s lifespan creates the `celebrities` collection in Qdrant with `size=512, distance=Cosine`, then walks `./images/`, runs each face through InsightFace, and upserts the embedding + payload `{filename, name, timestamp}` into Qdrant.
2. **Serving**: `GET /` returns the Jinja2 template. `/static/*` and `/images/*` are mounted as static directories.
3. **Searching**: `POST /photos/search` accepts a PNG/JPG upload, extracts a face embedding, calls `client.query_points(limit=5, score_threshold=0.4, with_payload=True)`, and returns JSON shaped for the frontend: `{query_filename, matches: [{name, filename, score}]}`.
4. **Frontend states**: the UI validates file type before upload, shows a loading panel during search, shows an error when no face is detected, and shows an empty-state message when no similar face passes the score threshold.

## Qdrant dashboard

Qdrant ships with a web UI at **http://localhost:6333/dashboard**. Once the collection is seeded, you can browse points, inspect payloads, and open the embedding-space view used in the article.

## Running on different hardware

The InsightFace provider list is controlled by the `INSIGHTFACE_PROVIDERS` env var, with a sensible default per launch mode:

| Setup | `INSIGHTFACE_PROVIDERS` | Notes |
|---|---|---|
| Docker Compose (default) | `CPUExecutionProvider` | Set in `docker-compose.yaml`. Works on any host. |
| Native Mac (Apple Silicon) | `CoreMLExecutionProvider,CPUExecutionProvider` | The code-level default — CoreML accelerates face detection. |
| Native Linux with NVIDIA GPU | `CUDAExecutionProvider,CPUExecutionProvider` | Also swap `onnxruntime` → `onnxruntime-gpu` in `pyproject.toml`. |

You can override the Compose default on the fly:

```bash
INSIGHTFACE_PROVIDERS="CUDAExecutionProvider,CPUExecutionProvider" docker compose up
```

## Re-seeding from scratch

The Qdrant collection persists on disk, so a code change that affects how points are stored (e.g. payload shape) won't take effect until you wipe the collection:

```bash
docker compose down
rm -rf data/qdrant
docker compose up --build
# The next app start re-runs the seed loop.
```

To wipe the InsightFace model cache too (rare — only if the download is corrupted), also `rm -rf models/`.

## Credits

The default dataset is [ares1123/celebrity_dataset](https://huggingface.co/datasets/ares1123/celebrity_dataset) on Hugging Face. Not all images contain a detectable face, so the final point count in Qdrant is typically lower than your raw sample size.

Face detection and recognition are powered by [InsightFace](https://github.com/deepinsight/insightface) with the `antelopev2` model pack.

## License

MIT for the code in this repo. The celebrity dataset is distributed under its own license — check the Hugging Face dataset page before redistributing.
