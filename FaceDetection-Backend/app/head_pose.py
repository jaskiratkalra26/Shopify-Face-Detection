import os
from dataclasses import dataclass

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision

from app.config import settings


@dataclass
class SizeRange:
    size: str
    hat_size: str
    min_cm: int
    max_cm: int


class _LegacyLandmarkList:
    def __init__(self, landmarks):
        self.landmark = landmarks


class _LegacyResult:
    def __init__(self, landmarks):
        self.multi_face_landmarks = (
            [_LegacyLandmarkList(landmarks)] if landmarks else None
        )


class HeadMeasurer:
    AVG_INNER_EYE_DISTANCE_MM = settings.avg_inner_eye_distance_mm
    MIN_DEPTH_WIDTH_RATIO = settings.min_depth_width_ratio
    MAX_DEPTH_WIDTH_RATIO = settings.max_depth_width_ratio
    REFINE_MARGIN_CM = settings.refine_margin_cm
    WIDE_FACE_RATIO = settings.wide_face_ratio
    NARROW_FACE_RATIO = settings.narrow_face_ratio
    JAW_ROUND_RATIO = settings.jaw_round_ratio
    JAW_SQUARE_RATIO = settings.jaw_square_ratio
    FOREHEAD_SQUARE_RATIO = settings.forehead_square_ratio

    def __init__(self, model_path=None):
        model_path = self._resolve_model_path(model_path)

        options = vision.FaceLandmarkerOptions(
            base_options=mp_python.BaseOptions(model_asset_path=model_path),
            output_face_blendshapes=False,
            output_facial_transformation_matrixes=False,
            num_faces=1,
        )
        self.landmarker = vision.FaceLandmarker.create_from_options(options)

        self.aruco_dict = cv2.aruco.getPredefinedDictionary(
            cv2.aruco.DICT_5X5_50
        )
        self.aruco_params = cv2.aruco.DetectorParameters()

        # Provide a legacy-compatible attribute used elsewhere in main.py
        self.face_mesh = self

        self.size_chart = [
            SizeRange(size, hat, min_cm, max_cm)
            for size, hat, min_cm, max_cm in settings.size_chart
        ]

    def _resolve_model_path(self, model_path):
        if model_path is None:
            model_path = os.environ.get(settings.model_path_env_var)

        if model_path is None:
            model_path = os.path.join(
                os.path.dirname(__file__),
                "models",
                "face_landmarker.task",
            )

        if not os.path.exists(model_path):
            raise FileNotFoundError(
                "Face landmarker model not found. Download the task model "
                "and place it at: "
                f"{model_path}"
            )
        local_cache = os.path.join(
            os.path.expanduser("~"),
            ".mediapipe_models",
            "face_landmarker.task",
        )

        if "onedrive" in model_path.lower():
            os.makedirs(os.path.dirname(local_cache), exist_ok=True)
            with open(model_path, "rb") as src, open(local_cache, "wb") as dst:
                dst.write(src.read())
            return local_cache

        try:
            with open(model_path, "rb") as _model_file:
                _model_file.read(1)
        except PermissionError:
            os.makedirs(os.path.dirname(local_cache), exist_ok=True)
            with open(model_path, "rb") as src, open(local_cache, "wb") as dst:
                dst.write(src.read())
            model_path = local_cache

        return model_path

    def _detect_landmarks(self, image_bgr):
        image_rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=image_rgb)
        result = self.landmarker.detect(mp_image)
        if not result.face_landmarks:
            return None
        return result.face_landmarks[0]

    def _detect_landmarks_with_fallback(self, image_bgr):
        landmarks = self._detect_landmarks(image_bgr)
        if landmarks is not None:
            return landmarks

        h, w = image_bgr.shape[:2]
        center = (w / 2.0, h / 2.0)
        for angle in settings.fallback_rotation_angles:
            rot = cv2.getRotationMatrix2D(center, angle, 1.0)
            rotated = cv2.warpAffine(
                image_bgr,
                rot,
                (w, h),
                flags=cv2.INTER_LINEAR,
                borderMode=cv2.BORDER_REPLICATE,
            )
            landmarks = self._detect_landmarks(rotated)
            if landmarks is not None:
                return landmarks

        return None

    def process(self, image_rgb):
        image_bgr = cv2.cvtColor(image_rgb, cv2.COLOR_RGB2BGR)
        landmarks = self._detect_landmarks(image_bgr)
        return _LegacyResult(landmarks)

    def get_pixels_per_mm(self, image, marker_size_mm=None):
        if marker_size_mm is None:
            marker_size_mm = settings.aruco_marker_size_mm
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        if hasattr(cv2.aruco, "ArucoDetector"):
            detector = cv2.aruco.ArucoDetector(self.aruco_dict, self.aruco_params)
            corners, ids, _ = detector.detectMarkers(gray)
        else:
            corners, ids, _ = cv2.aruco.detectMarkers(
                gray, self.aruco_dict, parameters=self.aruco_params
            )
        if ids is None:
            return None
        c = corners[0][0]
        px_width = np.linalg.norm(c[0] - c[1])
        return px_width / marker_size_mm

    def _estimate_scale_from_landmarks(self, landmarks, width, height):
        left_inner = np.array([
            landmarks[133].x * width,
            landmarks[133].y * height,
        ])
        right_inner = np.array([
            landmarks[362].x * width,
            landmarks[362].y * height,
        ])
        inner_eye_px = np.linalg.norm(left_inner - right_inner)
        if inner_eye_px <= 0:
            return None
        return inner_eye_px / self.AVG_INNER_EYE_DISTANCE_MM

    def _estimate_scale_from_aruco(self, image):
        px_per_mm = self.get_pixels_per_mm(image)
        if px_per_mm is None or px_per_mm <= 0:
            return None
        return px_per_mm

    def _recommend_size(self, circumference_cm):
        rounded_circ = round(circumference_cm)
        for size_data in self.size_chart:
            if size_data.min_cm <= rounded_circ <= size_data.max_cm:
                return {
                    "recommended_size": size_data.size,
                    "hat_size": size_data.hat_size,
                    "circumference_range": f"{size_data.min_cm}-{size_data.max_cm} cm",
                    "fit_description": "A snug, comfortable fit.",
                    "accuracy": "90%",
                }
        if rounded_circ < self.size_chart[0].min_cm:
            return {
                "recommended_size": self.size_chart[0].size,
                "hat_size": self.size_chart[0].hat_size,
                "circumference_range": f"{self.size_chart[0].min_cm}-{self.size_chart[0].max_cm} cm",
                "fit_description": "May be too small. Consider youth sizes.",
                "accuracy": "80%",
            }
        return {
            "recommended_size": f"{self.size_chart[-1].size}+",
            "hat_size": self.size_chart[-1].hat_size,
            "circumference_range": f"{self.size_chart[-1].min_cm}+ cm",
            "fit_description": "Custom sizing may be required.",
            "accuracy": "85%",
        }

    def _extract_facial_details(self, landmarks, width, height, scale):
        if scale is None or scale <= 0:
            return None

        def _pt(idx):
            return np.array([landmarks[idx].x * width, landmarks[idx].y * height])

        left = _pt(234)
        right = _pt(454)
        top = _pt(10)
        chin = _pt(152)
        jaw_left = _pt(172)
        jaw_right = _pt(397)
        forehead_left = _pt(127)
        forehead_right = _pt(356)

        face_width_mm = np.linalg.norm(left - right) / scale
        face_height_mm = np.linalg.norm(top - chin) / scale
        jaw_width_mm = np.linalg.norm(jaw_left - jaw_right) / scale
        forehead_width_mm = np.linalg.norm(forehead_left - forehead_right) / scale

        if face_height_mm <= 0 or face_width_mm <= 0:
            return None

        face_ratio = face_width_mm / face_height_mm
        jaw_ratio = jaw_width_mm / face_width_mm if face_width_mm > 0 else None
        forehead_ratio = (
            forehead_width_mm / face_width_mm if face_width_mm > 0 else None
        )

        shape = "Intermediate Oval"
        if face_ratio >= self.WIDE_FACE_RATIO and jaw_ratio is not None:
            if jaw_ratio >= self.JAW_ROUND_RATIO:
                shape = "Round"
            else:
                shape = "Wide Oval"
        elif face_ratio <= self.NARROW_FACE_RATIO:
            shape = "Oval"
        elif jaw_ratio is not None and forehead_ratio is not None:
            if (
                jaw_ratio >= self.JAW_SQUARE_RATIO
                and forehead_ratio <= self.FOREHEAD_SQUARE_RATIO
            ):
                shape = "Square"

        return {
            "face_width_mm": round(face_width_mm, 2),
            "face_height_mm": round(face_height_mm, 2),
            "jaw_width_mm": round(jaw_width_mm, 2),
            "forehead_width_mm": round(forehead_width_mm, 2),
            "face_width_height_ratio": round(face_ratio, 3),
            "jaw_width_ratio": round(jaw_ratio, 3) if jaw_ratio is not None else None,
            "forehead_width_ratio": (
                round(forehead_ratio, 3) if forehead_ratio is not None else None
            ),
            "shape": shape,
        }

    def _refine_size_recommendation(self, circumference_cm, base, facial_details):
        if facial_details is None:
            return base

        rounded = round(circumference_cm, 2)
        current_idx = None
        for idx, size_data in enumerate(self.size_chart):
            if size_data.min_cm <= rounded <= size_data.max_cm:
                current_idx = idx
                break

        if current_idx is None:
            return base

        current = self.size_chart[current_idx]
        upper_margin = current.max_cm - rounded
        lower_margin = rounded - current.min_cm

        face_ratio = facial_details.get("face_width_height_ratio")
        shape = facial_details.get("shape")

        should_upsize = (
            face_ratio is not None
            and face_ratio >= self.WIDE_FACE_RATIO
            or shape in {"Round", "Square", "Wide Oval"}
        )
        should_downsize = (
            face_ratio is not None
            and face_ratio <= self.NARROW_FACE_RATIO
            or shape == "Oval"
        )

        adjusted_idx = current_idx
        adjustment_reason = None

        if should_upsize and upper_margin <= self.REFINE_MARGIN_CM:
            adjusted_idx = min(current_idx + 1, len(self.size_chart) - 1)
            if adjusted_idx != current_idx:
                adjustment_reason = "wide_face_bias"
        elif should_downsize and lower_margin <= self.REFINE_MARGIN_CM:
            adjusted_idx = max(current_idx - 1, 0)
            if adjusted_idx != current_idx:
                adjustment_reason = "narrow_face_bias"

        if adjusted_idx == current_idx:
            return base

        adjusted = self.size_chart[adjusted_idx]
        return {
            "recommended_size": adjusted.size,
            "hat_size": adjusted.hat_size,
            "circumference_range": f"{adjusted.min_cm}-{adjusted.max_cm} cm",
            "fit_description": "Adjusted for facial proportions from the photo.",
            "accuracy": "92%",
            "adjustment_reason": adjustment_reason,
        }

    def _compute_circumference_cm(self, width_mm, depth_mm):
        if width_mm is None or depth_mm is None:
            return None
        if width_mm <= 0 or depth_mm <= 0:
            return None
        a = width_mm / 2
        b = depth_mm / 2
        circumference_mm = np.pi * (
            3 * (a + b) - np.sqrt((3 * a + b) * (a + 3 * b))
        )
        return round(circumference_mm / 10, 2)

    def measure_head(self, image, scale=None, angle="front", width_mm=None):
        if angle == "side":
            return self.measure_side_profile(image, scale=scale, width_mm=width_mm)

        h, w, _ = image.shape
        landmarks = self._detect_landmarks(image)

        if landmarks is None:
            return None

        if scale is None:
            scale = self._estimate_scale_from_landmarks(landmarks, w, h)

        if scale is None or scale <= 0:
            return None

        left = np.array([landmarks[234].x * w, landmarks[234].y * h])
        right = np.array([landmarks[454].x * w, landmarks[454].y * h])
        chin = np.array([landmarks[152].x * w, landmarks[152].y * h])
        top = np.array([landmarks[10].x * w, landmarks[10].y * h])

        width_mm = np.linalg.norm(left - right) / scale
        height_mm = np.linalg.norm(top - chin) / scale

        depth_mm = width_mm * settings.front_depth_multiplier
        a = width_mm / 2
        b = depth_mm / 2
        circumference_mm = np.pi * (
            3 * (a + b) - np.sqrt((3 * a + b) * (a + 3 * b))
        )
        circumference_cm = round(circumference_mm / 10, 2)

        base_recommendation = self._recommend_size(circumference_cm)
        facial_details = self._extract_facial_details(landmarks, w, h, scale)
        refined_recommendation = self._refine_size_recommendation(
            circumference_cm, base_recommendation, facial_details
        )

        return {
            "width_mm": round(width_mm, 2),
            "height_mm": round(height_mm, 2),
            "depth_mm": round(depth_mm, 2),
            "circumference_cm": circumference_cm,
            "shape": (
                facial_details.get("shape")
                if facial_details is not None
                else "Intermediate Oval"
            ),
            "facial_details": facial_details,
            "size_recommendation": refined_recommendation,
            "calibration_method": "inner_eye_distance",
            "view": "front",
        }

    def measure_side_profile(self, image, scale=None, width_mm=None):
        h, w, _ = image.shape
        landmarks = self._detect_landmarks_with_fallback(image)

        if landmarks is None:
            return None

        calibration_method = "aruco_marker"
        marker_detected = False
        if scale is None:
            aruco_scale = self._estimate_scale_from_aruco(image)
            if aruco_scale is not None:
                marker_detected = True
            scale = aruco_scale

        if scale is None:
            calibration_method = "inner_eye_distance"
            scale = self._estimate_scale_from_landmarks(landmarks, w, h)

        if scale is None or scale <= 0:
            return None

        nose = np.array([landmarks[1].x * w, landmarks[1].y * h])
        left_ear = np.array([landmarks[234].x * w, landmarks[234].y * h])
        right_ear = np.array([landmarks[454].x * w, landmarks[454].y * h])

        left_ear_z = landmarks[234].z
        right_ear_z = landmarks[454].z
        ear = left_ear if left_ear_z < right_ear_z else right_ear

        top = np.array([landmarks[10].x * w, landmarks[10].y * h])
        chin = np.array([landmarks[152].x * w, landmarks[152].y * h])

        nose_to_ear_px = np.linalg.norm(nose - ear)
        height_px = np.linalg.norm(top - chin)

        nose_to_ear_mm = nose_to_ear_px / scale
        height_mm = height_px / scale

        raw_depth_mm = nose_to_ear_mm * settings.raw_depth_multiplier
        height_based_depth_mm = height_mm * settings.height_depth_multiplier
        profile_depth_mm = (
            raw_depth_mm * settings.profile_blend_raw_weight
            + height_based_depth_mm * settings.profile_blend_height_weight
        )

        refined_circumference_cm = None
        refined_size = None
        refinement_reason = None
        if width_mm is None:
            refinement_reason = "missing_front_width"
        else:
            ratio = profile_depth_mm / width_mm if width_mm > 0 else None
            if ratio is None:
                refinement_reason = "invalid_ratio"
            elif ratio < self.MIN_DEPTH_WIDTH_RATIO or ratio > self.MAX_DEPTH_WIDTH_RATIO:
                refinement_reason = "depth_out_of_range"
            else:
                refined_circumference_cm = self._compute_circumference_cm(
                    width_mm, profile_depth_mm
                )
                if refined_circumference_cm is None:
                    refinement_reason = "compute_failed"
                else:
                    refined_size = self._recommend_size(refined_circumference_cm)
        return {
            "profile_depth_mm": round(profile_depth_mm, 2),
            "height_mm": round(height_mm, 2),
            "calibration_method": calibration_method,
            "profile_quality": "approximate",
            "refined_circumference_cm": refined_circumference_cm,
            "refined_size_recommendation": refined_size,
            "refinement_reason": refinement_reason,
            "debug": {
                "scale": scale,
                "nose_to_ear_px": round(float(nose_to_ear_px), 2),
                "marker_detected": marker_detected,
                "raw_depth_mm": round(float(raw_depth_mm), 2),
                "height_based_depth_mm": round(float(height_based_depth_mm), 2),
            },
            "view": "side",
        }
