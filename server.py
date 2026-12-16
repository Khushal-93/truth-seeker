import os
import shutil
import uvicorn
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from tempfile import NamedTemporaryFile
import sys

# Ensure video_deepfake is in path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from video_deepfake.inference.predict import DeepfakeDetector

app = FastAPI(title="DeepGuard AI Server")

# Configure trusted frontend origins through CORS_ORIGINS (comma-separated).
# Keep local Vite development available by default without allowing every origin.
cors_origins = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["POST"],
    allow_headers=["Content-Type"],
)

# Initialize Model (Lazy load or global)
# Using a global variable to load once
detector = None

@app.on_event("startup")
async def startup_event():
    global detector
    print("Loading AI Model...")
    try:
        # Assuming weights might be optional or auto-downloaded by timm/torch
        detector = DeepfakeDetector(device='cpu') # Default to CPU for safer compatibility, change to 'cuda' if sure
        print("AI Model Loaded Successfully!")
    except Exception as e:
        print(f"Failed to load model: {e}")
        # We don't exit, but inference will fail

@app.post("/api/analyze")
async def analyze_media(file: UploadFile = File(...)):
    global detector
    if detector is None:
        raise HTTPException(status_code=500, detail="Model not loaded")

    suffix = os.path.splitext(file.filename or "")[1]
    tmp_path = None

    try:
        with NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            tmp_path = tmp.name
            shutil.copyfileobj(file.file, tmp)

        print(f"Analyzing file: {file.filename} at {tmp_path}")
        result = detector.predict(tmp_path)

        if "error" in result:
            raise HTTPException(status_code=400, detail=result["error"])

        return result

    except HTTPException:
        # Preserve intentional API responses such as invalid-media (400).
        raise
    except Exception as e:
        print(f"Error analyzing {file.filename}: {e}")
        # Avoid returning internal exception details to API clients.
        raise HTTPException(
            status_code=500,
            detail="Failed to analyze uploaded media.",
        ) from e
    finally:
        # Remove the temporary upload on success and every error path.
        if tmp_path is not None:
            try:
                os.unlink(tmp_path)
            except FileNotFoundError:
                pass
            except OSError as cleanup_error:
                print(f"Failed to remove temporary upload: {cleanup_error}")

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
