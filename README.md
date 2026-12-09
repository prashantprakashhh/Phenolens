# PhenoLens

Cloud-native bioimaging segmentation, acquisition-drift evaluation, and multimodal phenotypic profiling platform.

## Architecture

```
+-------------------------------------------------------------------------+
|                    React 18 + TypeScript Workstation                    |
|  [Slide Inspector]  [Benchmark & Drift Lab]  [Cohort Explorer]  [Zarr]  |
+------------------------------------+------------------------------------+
                                     | REST / PNG Tiles
                                     v
+-------------------------------------------------------------------------+
|                        FastAPI Backend (/api/*)                         |
|  +------------------+  +-------------------+  +----------------------+  |
|  | Pluggable CV Zoo |  | Evaluation Engine |  | Multimodal Query Eng |  |
|  | - Cellpose cyto3 |  | - Hungarian IoU   |  | - Phenotype filters  |  |
|  | - MicroSAM ViT-B |  | - PQ, AJI, Dice   |  | - Compound / Cell    |  |
|  | - UNet-2D Base   |  | - Split / Merge   |  | - Transcriptomics    |  |
|  +------------------+  +-------------------+  +----------------------+  |
|  +------------------+  +-------------------+                            |
|  | Drift Simulator  |  | OME-NGFF v0.4     |  /metrics (Prometheus)     |
|  | - PSF Defocus    |  | Multiscale Store  |  /health  (K8s probes)     |
|  | - Vignette/Noise |  | (3-level pyramid) |                            |
|  +------------------+  +-------------------+                            |
+-------------------------------------------------------------------------+
```

## Key Capabilities

- **OME-NGFF v0.4 Multiscale Storage**: Writes and inspects 3-channel `(C, Y, X)` fluorescence microscopy stacks (`DAPI`, `GFP`, `TRITC`) with `.zgroup`, `.zattrs` (multiscales + OMERO LUT metadata), and chunked pyramid levels.
- **Interactive Microscopy Inspector**: Pan/zoom canvas, independent channel LUT gain sliders, toggleable Ground Truth vs. model mask overlays, click-on-cell morphological telemetry, and live acquisition drift preview.
- **Instance Segmentation & Drift Stress-Testing**: Hungarian optimal matching (`scipy.optimize.linear_sum_assignment`) computing **Panoptic Quality (PQ = SQ x RQ)**, **Aggregated Jaccard Index (AJI)**, **Dice**, **F1**, **Split/Merge errors**, and **Area Under Drift Curve (AUDC)** across 5 optical/sensor perturbations.
- **Multimodal Cohort Explorer**: Jointly queries quantitative cell morphology (`scikit-image` + `cKDTree` spatial distance), fluorescence intensity, compound treatment, and transcriptomic expression (`TP53`, `MKI67`, `CASP3`, `VEGFA`) with transparent execution plans.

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
