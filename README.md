# Shopify Face Detection

AI-powered head measurement and sizing recommendation app. The backend exposes a FastAPI service that measures head dimensions from an image and recommends hat sizes. The frontend is a React + Vite UI that calls the API.

## Project layout

- FaceDetection-Backend/ - FastAPI service for head measurement
- FaceDetection-Frontend/ - React + Vite frontend

## Backend

### Requirements

The backend uses FastAPI, Uvicorn, OpenCV, MediaPipe, and NumPy. The current requirements.txt is empty, so install dependencies manually:

```
cd FaceDetection-Backend
pip install -r requirements.txt
```

### Model file

The MediaPipe face landmarker model is expected at:

- FaceDetection-Backend/app/models/face_landmarker.task

You can override the path using the MEDIAPIPE_FACE_MODEL_PATH environment variable.

### Run the API

```
cd FaceDetection-Backend
python -m venv .venv
.\.venv\Scripts\activate
pip install fastapi uvicorn opencv-python mediapipe numpy
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### Environment variables

- MEDIAPIPE_FACE_MODEL_PATH: override the model file path
- PORT: API port (default 8000)
- LOG_LEVEL: logging level (default INFO)

### API endpoints

- GET / - health check
- GET /size-chart - size chart used for recommendations
- POST /detect - measure head dimensions

The detect endpoint expects a multipart form with:

- image: uploaded image file (min 240x240)
- angle: front or side (default front)
- width_mm: optional front width in mm (used to refine side profile)

Example:

```
curl -X POST "http://localhost:8000/detect?angle=front" \
  -H "accept: application/json" \
  -F "image=@/path/to/photo.jpg"
```

## Frontend

```
cd FaceDetection-Frontend
npm install
npm run dev
```

The frontend expects the backend to be running locally. Configure the API base URL in the frontend service if needed.

## Notes

- For side-profile measurements, using an ArUco marker in the image improves scale accuracy.
- If you store the model file in OneDrive, the backend copies it to a local cache to avoid permission issues.
