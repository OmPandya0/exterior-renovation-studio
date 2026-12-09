# Exterior Renovation Studio

Exterior Renovation Studio is a local Windows application for planning one-building exterior renovations. It combines image-specific building regions, material assignments, deterministic overlays, measurements, material quantities, cost estimates, optional SAM 3.1 suggestions, optional Cloudflare FLUX.2 Klein previews, and a multi-image PDF report.

## Features

- Projects representing one physical building.
- Up to five named exterior photographs per project.
- Manual polygon region creation, editing, vertex controls, pan and zoom.
- Optional SAM 3.1 text and box-assisted component suggestions.
- Materials catalogue and image-specific region assignments.
- Deterministic material-overlay previews.
- Image-wise measurements, quantities, material costs and labour estimates.
- Duplicate-surface exclusion from consolidated project totals.
- Optional Cloudflare Workers AI conceptual renovation previews.
- Multi-image PDF reports with per-image and consolidated sections.

## Technology stack

- Frontend: React, TypeScript, Vite, Axios, React Konva and Lucide React.
- Backend: Python 3.12, FastAPI, Pydantic, SQLAlchemy and Uvicorn.
- Storage: SQLite metadata plus project-local filesystem storage.
- Images: Pillow, NumPy and local deterministic rendering.
- Reports: ReportLab.
- Testing: pytest and Vitest.
- Optional segmentation: official SAM 3.1 in a separate `.sam3-venv`.

## Architecture

The React/Vite frontend communicates with the FastAPI backend on `127.0.0.1:8000`. SQLite stores projects, images, regions, assignments, measurements, quantities, cost lines, renders and AI refinement metadata. Original images and derived files are stored under `data/projects/{project_id}`. The frontend never talks directly to SAM or Cloudflare; those integrations are mediated by backend services.

Image-specific data follows:

```text
Project -> ImageAsset -> BuildingRegion -> Measurement / Assignment / Quantity / Cost
                         \-> Render / AI refinement
```

The project supports one physical building and a maximum of five photographs. Each image has its own named context and image-scoped results.

## Application workflow

1. Create or open a project for one building.
2. Upload up to five JPEG, PNG or WebP photographs and name them.
3. Select an image from the project image cards.
4. Draw manual regions or request optional SAM suggestions.
5. Assign materials to saved regions.
6. Generate a deterministic material overlay for the selected image.
7. Measure regions using direct dimensions, manual area, direct length or calibration workflows.
8. Configure quantities, wastage and rates.
9. Exclude duplicate physical surfaces from project totals when the same surface appears in multiple photos.
10. Download the multi-image renovation report.

## Windows installation

Prerequisites:

- Windows 11 64-bit.
- Python 3.12.8.
- Node.js and npm.
- Git.

Create the application environment and install the backend dependency manifest. Install frontend dependencies from the `frontend` directory:

```powershell
Set-Location D:\ExteriorRenovationStudio
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
Set-Location frontend
npm.cmd install
```

Copy `.env.example` to `.env` and replace only the values you intend to configure. Never commit `.env`.

## Three-terminal startup

Terminal 1 — backend:

```powershell
Set-Location D:\ExteriorRenovationStudio
\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --reload --host 127.0.0.1 --port 8000
```

Terminal 2 — frontend:

```powershell
Set-Location D:\ExteriorRenovationStudio\frontend
npm.cmd run dev -- --host 127.0.0.1
```

Terminal 3 — optional SAM 3.1 service:

```powershell
Set-Location D:\ExteriorRenovationStudio
\.sam3-venv\Scripts\python.exe -m uvicorn artifacts.sam3_service.main:app --host 127.0.0.1 --port 8001
```

The application backend is available at `http://127.0.0.1:8000`, the frontend at `http://127.0.0.1:5173`, and the optional SAM service at `http://127.0.0.1:8001`.

## SAM 3.1 requirements

SAM is optional and isolated from the application environment. The official repository and checkpoint must be installed in `.sam3-src` and `.sam3-venv`. The working setup uses Python 3.12, CUDA-enabled PyTorch, the compatible Windows Triton package and the official SAM 3.1 checkpoint. Do not add SAM, CUDA or model packages to `.venv`. Do not commit `.sam3-src`, `.sam3-venv` or checkpoint files.

The SAM service exposes health, text segmentation and box-guided segmentation to the backend only. Manual region creation works with the SAM service stopped.

## Cloudflare configuration

Cloudflare Workers AI is optional. Set these backend environment variables in `.env`:

```text
CLOUDFLARE_ACCOUNT_ID=your_account_id
CLOUDFLARE_API_TOKEN=your_workers_ai_token
CLOUDFLARE_IMAGE_MODEL=@cf/black-forest-labs/flux-2-klein-4b
```

Find the Account ID in the Cloudflare dashboard for the account that owns Workers AI. Create a scoped API token in the dashboard with the Workers AI run permission. Keep the token only in `.env` or a secure environment manager. It must never be placed in frontend code, source control, logs or chat.

The integration sends the original photograph, deterministic overlay and generated prompt in one backend request. Reference copies are resized below 512×512; originals remain unchanged.

## Measurement methodology

Measurements are stored canonically in metres, square metres and running metres. Direct dimensions, manual area, direct length, reference-line calibration and planar calibration preserve method, provenance and status. Stale or missing measurements are not treated as confirmed.

Wall net area is calculated as gross wall area minus confirmed associated window and door openings. Duplicate opening deductions are prevented by the saved parent association. Pillar exposed-face choices, balcony dimensions and railing lengths reuse the shared measurement service.

## Quantity and cost methodology

The existing Decimal-based quantity service is authoritative:

- Paint/coatings: `(area × coats / coverage) × (1 + wastage)`.
- Tiles: `(area / tile coverage) × (1 + wastage)`, rounded up to whole tiles.
- Stone cladding and area materials: `area × (1 + wastage)`.
- Railings: measured running length.

Cost estimation applies saved material and labour rates to confirmed quantities. Image-level results remain visible even when a region is excluded from consolidated project totals. Consolidated totals include only regions marked `Include in Project Totals`.

## Testing

Backend tests:

```powershell
Set-Location D:\ExteriorRenovationStudio
$env:PYTHONPATH = "backend"
.\.venv\Scripts\python.exe -m pytest backend\tests -q
```

Frontend tests and production build:

```powershell
Set-Location D:\ExteriorRenovationStudio\frontend
npm.cmd test -- --run
npm.cmd run build
```

Verified in the current workspace:

- Backend: 111 passed, 0 failed, 2 warnings.
- Frontend: 27 passed.
- TypeScript validation and Vite production build: passed.
- SAM service health and real text/box service checks: passed when the isolated service is running.

## Assumptions and limitations

- Each project represents one physical building; photographs should show that same building.
- Measurements and rates are planning inputs, not certified surveys or binding quotations.
- Multiple photographs may show the same physical surface; users must exclude duplicates from consolidated totals.
- Deterministic overlays are conceptual material previews, not photorealistic construction drawings.
- Cloudflare AI images are conceptual previews and require user-supplied credentials.
- SAM suggestions require the isolated service and are always reviewable; manual editing remains independent.
- Browser interaction and visual PDF review should be performed on the target Windows machine before release.
