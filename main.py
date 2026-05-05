from dotenv import load_dotenv
load_dotenv()   # carga .env si existe

from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from typing import Optional
from pathlib import Path
import uuid

from core.noise_profiles import NOISE_PROFILES, estimate_noise_reduction
from core.enclosure_generator import EnclosureParams, generate_enclosure, enclosure_stats
from core.audio_analyzer import analyze_audio
from core.product_identifier import identify_product

BASE_DIR = Path(__file__).parent
OUTPUTS_DIR = BASE_DIR / "outputs"
OUTPUTS_DIR.mkdir(exist_ok=True)

app = FastAPI(title="AcoustiGen", version="1.0.0")


# ── Models ────────────────────────────────────────────────────────────────────

class GenerateRequest(BaseModel):
    object_width: float  = Field(..., gt=10, lt=2000, description="Anchura del objeto (mm)")
    object_height: float = Field(..., gt=10, lt=2000, description="Alto del objeto (mm)")
    object_depth: float  = Field(..., gt=10, lt=2000, description="Fondo del objeto (mm)")
    category: str        = Field(..., description="Categoría del dispositivo")
    margin: Optional[float]       = Field(None, gt=5, lt=100)
    wall_thickness: float         = Field(4.0, gt=2.0, lt=20.0)
    has_front: bool               = False
    has_bottom: bool              = False
    has_left: bool                = True
    has_right: bool               = True
    has_top: bool                 = True
    double_wall: bool             = False


# ── Routes ────────────────────────────────────────────────────────────────────

@app.get("/")
def root():
    return FileResponse(BASE_DIR / "static" / "index.html")


@app.get("/api/profiles")
def get_profiles():
    return {
        key: {
            "name": p["name"],
            "emoji": p["emoji"],
            "noise_level_db": p["noise_level_db"],
            "dominant_frequencies": p["dominant_frequencies"],
            "recommended_margin": p["recommended_margin"],
            "description": p["description"],
            "default_has_front": p["default_has_front"],
            "default_has_bottom": p["default_has_bottom"],
        }
        for key, p in NOISE_PROFILES.items()
    }


@app.post("/api/generate")
def generate(req: GenerateRequest):
    if req.category not in NOISE_PROFILES:
        raise HTTPException(400, f"Categoría desconocida: {req.category}")

    profile = NOISE_PROFILES[req.category]
    margin = req.margin if req.margin is not None else profile["recommended_margin"]

    params = EnclosureParams(
        obj_w=req.object_width,
        obj_h=req.object_height,
        obj_d=req.object_depth,
        category=req.category,
        margin=margin,
        base_wall_t=req.wall_thickness,
        has_front=req.has_front,
        has_bottom=req.has_bottom,
        has_left=req.has_left,
        has_right=req.has_right,
        has_top=req.has_top,
        double_wall=req.double_wall,
    )

    try:
        mesh = generate_enclosure(params)
    except Exception as e:
        raise HTTPException(500, f"Error generando la malla: {e}")

    filename = f"acoustigen_{req.category}_{uuid.uuid4().hex[:8]}.stl"
    filepath = OUTPUTS_DIR / filename

    try:
        mesh.export(str(filepath))
    except Exception as e:
        raise HTTPException(500, f"Error exportando STL: {e}")

    stats = enclosure_stats(params)
    noise = estimate_noise_reduction(req.wall_thickness, profile, double_wall=req.double_wall)

    return {
        "filename": filename,
        "download_url": f"/api/download/{filename}",
        "stats": stats,
        "noise_reduction": noise,
        "wall_factors": profile["wall_factor"],
        "profile": {
            "name": profile["name"],
            "dominant_frequencies": profile["dominant_frequencies"],
            "noise_level_db": profile["noise_level_db"],
        },
    }


@app.post("/api/identify")
async def identify(file: UploadFile = File(...)):
    allowed = {"image/jpeg", "image/png", "image/webp", "image/gif"}
    media_type = file.content_type or "image/jpeg"
    if media_type not in allowed:
        raise HTTPException(400, "Formato de imagen no soportado. Usa JPG, PNG o WebP.")
    data = await file.read()
    if len(data) > 10 * 1024 * 1024:
        raise HTTPException(400, "Imagen demasiado grande (máx. 10 MB).")
    result = identify_product(data, media_type)
    if "error" in result and not result.get("brand"):
        raise HTTPException(422, result["error"])
    return result


@app.post("/api/analyze-audio")
async def analyze_audio_endpoint(file: UploadFile = File(...)):
    if not file.filename.lower().endswith(".wav"):
        raise HTTPException(400, "Solo se aceptan archivos WAV")
    data = await file.read()
    result = analyze_audio(data)
    if "error" in result:
        raise HTTPException(422, result["error"])
    return result


@app.get("/api/download/{filename}")
def download(filename: str):
    # Sanitize: only allow alphanumeric, underscores, hyphens, dots
    safe = all(c.isalnum() or c in "_-." for c in filename)
    if not safe or ".." in filename:
        raise HTTPException(400, "Nombre de archivo inválido")
    filepath = OUTPUTS_DIR / filename
    if not filepath.exists():
        raise HTTPException(404, "Archivo no encontrado")
    return FileResponse(
        str(filepath),
        media_type="application/octet-stream",
        filename=filename,
    )


# ── Static files (must be last) ───────────────────────────────────────────────
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
