# PhenoLens

Cloud-native bioimaging segmentation, acquisition-drift evaluation, and multimodal phenotypic profiling platform.

![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)
![RDFLib](https://img.shields.io/badge/RDFLib-7.1.1-4B5563)

Repository: [https://github.com/prashantprakashhh/Phenolens.git](https://github.com/prashantprakashhh/Phenolens.git)

## Architecture

```mermaid
flowchart LR
    UI["React + TypeScript workstation<br/>Slide Inspector · Benchmark & Drift<br/>Cohort Explorer · Knowledge Graph · OME-Zarr Store"]
    API["FastAPI REST API"]
    CV["Segmentation models<br/>Cellpose · MicroSAM · UNet"]
    EVAL["Evaluation + drift<br/>PQ · AJI · Dice · split/merge"]
    QUERY["Multimodal cohort query"]
    ZARR["OME-NGFF multiscale store"]
    KG["RDFLib knowledge graph"]
    SPARQL["SPARQL summary + query"]
    TTL["Turtle export"]
    UI -->|"REST / PNG"| API
    API --> CV
    API --> EVAL
    API --> QUERY
    API --> ZARR
    API --> KG
    KG --> SPARQL
    KG --> TTL
```

## Key Capabilities

- **OME-NGFF v0.4 Multiscale Storage**: Writes and inspects 3-channel `(C, Y, X)` fluorescence microscopy stacks (`DAPI`, `GFP`, `TRITC`) with `.zgroup`, `.zattrs` (multiscales + OMERO LUT metadata), and chunked pyramid levels.
- **Interactive Microscopy Inspector**: Pan/zoom canvas, independent channel LUT gain sliders, toggleable Ground Truth vs. model mask overlays, click-on-cell morphological telemetry, and live acquisition drift preview.
- **Instance Segmentation & Drift Stress-Testing**: Hungarian optimal matching (`scipy.optimize.linear_sum_assignment`) computing **Panoptic Quality (PQ = SQ x RQ)**, **Aggregated Jaccard Index (AJI)**, **Dice**, **F1**, **Split/Merge errors**, and **Area Under Drift Curve (AUDC)** across 5 optical/sensor perturbations.
- **Multimodal Cohort Explorer**: Jointly queries quantitative cell morphology (`scikit-image` + `cKDTree` spatial distance), fluorescence intensity, compound treatment, and transcriptomic expression (`TP53`, `MKI67`, `CASP3`, `VEGFA`) with transparent execution plans.
- **Multimodal Knowledge Graph (RDF / SPARQL 1.1)**: Materializes slides, compounds, biological pathways, transcriptomics, single-cell phenotypes, and segmentation run provenance into a thread-safe `RDFLib` graph (`pheno:` + `prov:`) with an interactive SPARQL workbench (`/api/kg/summary`, `/api/kg/sparql`) and Turtle export (`/api/kg/export.ttl`).
- **Trainable PyTorch / MONAI 2D UNet**: Includes a 2-channel nuclear foreground + distance-map `NucleiUNet2D` model ([unet.py](backend/app/imaging/unet.py)) and training script ([train_unet.py](backend/train_unet.py)) alongside `Cellpose (cyto3)` and `MicroSAM (ViT-B)`.

## Sample Benchmark Results (`SLD-002`, HeLa Paclitaxel 50nM, 82 nuclei)

| Model | Clean PQ | Clean AJI | Defocus 100% PQ | AUDC (PQ) | Resilience |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Cellpose (cyto3)** | 0.918 | 0.899 | **0.726** | **0.829** | **90.3%** |
| **MicroSAM (ViT-B)** | **0.967** | **0.969** | 0.571 | 0.821 | 84.9% |
| **UNet-2D Baseline** | 0.897 | 0.880 | 0.653 | 0.819 | 91.3% |

## Quickstart (macOS / Linux)

### Option A: Local Development (Recommended)

1. **Start the Backend (FastAPI + OME-Zarr + CV Pipeline)**
   ```bash
   cd backend
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   uvicorn app.main:app --reload --port 8000
   ```

2. **Start the Frontend (React + Vite)**
   ```bash
   cd frontend
   npm install
   npm run dev
   ```

3. Open **http://localhost:5173** (API docs at **http://localhost:8000/docs**, Prometheus metrics at **http://localhost:8000/metrics**).

### Option B: Docker Compose

```bash
docker compose up --build
```
Open **http://localhost:3000**.

### Run Tests

```bash
cd backend
pytest -v
```
