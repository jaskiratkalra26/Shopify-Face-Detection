from __future__ import annotations

from dataclasses import dataclass, field
import os
from typing import List, Tuple


@dataclass(frozen=True)
class AppConfig:
    api_title: str = "Professional Head Measurement API"
    api_description: str = "AI-powered head measurement"
    api_version: str = "3.0.0"

    cors_allow_origins: List[str] = field(default_factory=lambda: ["*"])
    cors_allow_credentials: bool = True
    cors_allow_methods: List[str] = field(default_factory=lambda: ["*"])
    cors_allow_headers: List[str] = field(default_factory=lambda: ["*"])

    min_image_dim: int = 240
    log_level: str = os.getenv("LOG_LEVEL", "INFO")

    host: str = "0.0.0.0"
    port: int = int(os.getenv("PORT", "8000"))

    model_path_env_var: str = "MEDIAPIPE_FACE_MODEL_PATH"
    aruco_marker_size_mm: float = 50.0
    avg_inner_eye_distance_mm: float = 32.0
    min_depth_width_ratio: float = 0.6
    max_depth_width_ratio: float = 1.8
    refine_margin_cm: float = 0.4
    wide_face_ratio: float = 0.95
    narrow_face_ratio: float = 0.85
    jaw_round_ratio: float = 0.88
    jaw_square_ratio: float = 0.9
    forehead_square_ratio: float = 0.78

    fallback_rotation_angles: List[int] = field(
        default_factory=lambda: [12, -12, 20, -20]
    )

    front_depth_multiplier: float = 1.2
    raw_depth_multiplier: float = 2.0
    height_depth_multiplier: float = 0.85
    profile_blend_raw_weight: float = 0.4
    profile_blend_height_weight: float = 0.6

    size_chart: List[Tuple[str, str, int, int]] = field(
        default_factory=lambda: [
            ("X-Small", "6-5/8 - 6-3/4", 53, 54),
            ("Small", "6-7/8 - 7", 55, 56),
            ("Medium", "7-1/8 - 7-1/4", 57, 58),
            ("Large", "7-3/8 - 7-1/2", 59, 60),
            ("X-Large", "7-5/8 - 7-3/4", 61, 62),
            ("2X-Large", "7-7/8 - 8", 63, 64),
            ("3X-Large", "8-1/8 - 8-1/4", 65, 66),
        ]
    )


settings = AppConfig()
