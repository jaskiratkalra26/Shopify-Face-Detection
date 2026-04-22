from typing import Optional
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import cv2
import numpy as np
import logging

from app.head_pose import HeadMeasurer
from app.config import settings

# Configure logging
log_level = getattr(logging, settings.log_level.upper(), logging.INFO)
logging.basicConfig(level=log_level)
logger = logging.getLogger(__name__)

app = FastAPI(
    title=settings.api_title,
    description=settings.api_description,
    version=settings.api_version,
)

# CORS Configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_allow_origins,
    allow_credentials=settings.cors_allow_credentials,
    allow_methods=settings.cors_allow_methods,
    allow_headers=settings.cors_allow_headers,
)

# Initialize measurer (loaded once)
try:
    measurer = HeadMeasurer()
    logger.info("HeadMeasurer initialized successfully")
except Exception as e:
    logger.error(f"Failed to initialize HeadMeasurer: {e}")
    measurer = None

def validate_image(image: np.ndarray) -> tuple[bool, Optional[str]]:
    height, width = image.shape[:2]
    if width < settings.min_image_dim or height < settings.min_image_dim:
        return (
            False,
            f"Image resolution too low. Minimum {settings.min_image_dim}x"
            f"{settings.min_image_dim} pixels required.",
        )
    return True, None

@app.get("/")
def health():
    return {
        "status": "running",
        "message": "Head Measurement API",
        "measurer_loaded": measurer is not None
    }

@app.get("/size-chart")
def get_size_chart():
    if not measurer:
        raise HTTPException(status_code=500, detail="Measurer not initialized")
    return {
        "success": True,
        "size_chart": measurer.size_chart
    }

@app.post("/detect")
async def detect(
    image: UploadFile = File(...),
    angle: str = "front",
    width_mm: Optional[float] = None,
):
    if not measurer:
        raise HTTPException(status_code=500, detail="Measurer not initialized")

    angle = angle.lower().strip()
    if angle not in {"front", "side"}:
        raise HTTPException(status_code=400, detail="Invalid angle value")

    try:
        img_bytes = await image.read()
        np_img = np.frombuffer(img_bytes, np.uint8)
        frame = cv2.imdecode(np_img, cv2.IMREAD_COLOR)
        
        if frame is None:
            raise HTTPException(status_code=400, detail="Invalid image format")
        
        is_valid, error_msg = validate_image(frame)
        if not is_valid:
            return {"success": False, "error": error_msg}
        
        measurements = measurer.measure_head(
            frame, angle=angle, width_mm=width_mm
        )
        
        if measurements is None:
            return {
                "success": False,
                "error": "Face not detected. Please ensure your face is clearly visible."
            }
        
        return {
            "success": True,
            "measurements": measurements
        }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Unexpected error: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=settings.host, port=settings.port)
