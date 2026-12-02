from __future__ import annotations

from pathlib import Path
from threading import Lock
from uuid import uuid4

import cv2
import numpy as np

from app.core.config import get_settings
from app.services.quality import estimate_hydration_and_richness

settings = get_settings()


class ThinkerInferenceService:
    """Run a two-class YOLOv8 detection export with OpenCV DNN."""

    def __init__(self) -> None:
        self.model_path = Path(settings.thinker_model_path)
        self._net = None
        self._lock = Lock()
        self.max_analysis_dimension = 640

    @property
    def mode(self) -> str:
        return 'yolov8_onnx' if self.model_path.is_file() else 'color_fallback (YOLO model missing)'

    def _detect(self, image: np.ndarray) -> list[tuple[str, float, list[int]]]:
        h, w = image.shape[:2]
        scale = 640 / max(h, w)
        width, height = max(1, round(w * scale)), max(1, round(h * scale))
        left, top = (640 - width) // 2, (640 - height) // 2
        canvas = np.full((640, 640, 3), 114, dtype=np.uint8)
        canvas[top:top + height, left:left + width] = cv2.resize(image, (width, height))
        blob = cv2.dnn.blobFromImage(canvas, 1 / 255, swapRB=True)
        with self._lock:
            if self._net is None:
                self._net = cv2.dnn.readNetFromONNX(str(self.model_path))
            self._net.setInput(blob)
            output = self._net.forward().copy()
        if output.ndim != 3 or output.shape[:2] != (1, 6):
            raise ValueError('Expected a raw two-class YOLOv8 ONNX detection export')

        rows = output[0].T
        detections = []
        for class_id, name in enumerate(('weed', 'cotton')):
            candidates = rows[(rows[:, 4:].argmax(axis=1) == class_id) & (rows[:, 4 + class_id] > 0.4)]
            boxes, scores = [], []
            for x, y, bw, bh, *probabilities in candidates:
                x1 = max(0, min(w, round((x - bw / 2 - left) / scale)))
                y1 = max(0, min(h, round((y - bh / 2 - top) / scale)))
                x2 = max(0, min(w, round((x + bw / 2 - left) / scale)))
                y2 = max(0, min(h, round((y + bh / 2 - top) / scale)))
                if x2 > x1 and y2 > y1:
                    boxes.append([x1, y1, x2 - x1, y2 - y1])
                    scores.append(float(probabilities[class_id]))
            for index in cv2.dnn.NMSBoxes(boxes, scores, 0.4, 0.45):
                detections.append((name, scores[index], boxes[index]))
        return detections

    def _resize_for_analysis(self, image_bgr: np.ndarray) -> np.ndarray:
        height, width = image_bgr.shape[:2]
        largest_side = max(width, height)

        if largest_side <= self.max_analysis_dimension:
            return image_bgr

        scale = self.max_analysis_dimension / largest_side
        target_size = (max(1, int(width * scale)), max(1, int(height * scale)))
        return cv2.resize(image_bgr, target_size, interpolation=cv2.INTER_AREA)

    def _extract_classes(self, image_bgr: np.ndarray) -> list[str]:
        hsv = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2HSV)
        # crude vegetation proxy by hue/saturation mask
        veg_mask = cv2.inRange(hsv, (25, 40, 20), (95, 255, 255))
        veg_ratio = float(np.mean(veg_mask > 0))

        classes: list[str] = ['soil_zone']
        if veg_ratio > 0.03:
            classes.append('plant_presence')
        if veg_ratio > 0.18:
            classes.append('dense_vegetation')
        return classes

    def _render_overlay(self, image_bgr: np.ndarray) -> np.ndarray:
        hsv = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2HSV)
        veg_mask = cv2.inRange(hsv, (25, 40, 20), (95, 255, 255))

        overlay = image_bgr.copy()
        overlay[veg_mask > 0] = (40, 190, 40)
        return cv2.addWeighted(image_bgr, 0.75, overlay, 0.25, 0)

    def predict(self, image_path: Path) -> dict:
        raw_image = cv2.imread(str(image_path))
        if raw_image is None:
            raise ValueError('Unable to read uploaded image')

        return self.analyze_frame(raw_image, save_visual=True, visual_prefix='thinker')

    def analyze_frame(self, frame_bgr: np.ndarray, save_visual: bool = False, visual_prefix: str = 'frame') -> dict:
        analysis_frame = self._resize_for_analysis(frame_bgr)
        mode = self.mode
        detections = self._detect(analysis_frame) if mode == 'yolov8_onnx' else None
        warning = 'Hydration and richness are visual proxies.'
        if detections is None:
            warning += ' YOLO model missing; using color heuristics.'
        output_name = ''
        if save_visual:
            rendered = self._render_overlay(analysis_frame) if detections is None else analysis_frame.copy()
            for name, confidence, (x, y, width, height) in detections or []:
                color = (40, 190, 40) if name == 'cotton' else (30, 140, 240)
                cv2.rectangle(rendered, (x, y), (x + width - 1, y + height - 1), color, 2)
                cv2.putText(rendered, f'{name} {confidence:.2f}', (x, max(12, y - 4)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.45, color, 1, cv2.LINE_AA)
            output_name = f'{visual_prefix}_{uuid4().hex}.jpg'
            output_path = Path(settings.outputs_dir) / output_name
            cv2.imwrite(str(output_path), rendered)

        classes_detected = (
            self._extract_classes(analysis_frame) if detections is None
            else sorted({name for name, _, _ in detections})
        )
        hydration, richness, notes = estimate_hydration_and_richness(analysis_frame, soil_mask=None)
        notes.insert(0, f'Thinker mode: {mode}')

        return {
            'output_visual_name': output_name,
            'classes_detected': classes_detected,
            'detections': [
                {
                    'label': name,
                    'confidence': round(confidence, 4),
                    'x': x / analysis_frame.shape[1],
                    'y': y / analysis_frame.shape[0],
                    'width': width / analysis_frame.shape[1],
                    'height': height / analysis_frame.shape[0],
                }
                for name, confidence, (x, y, width, height) in detections or []
            ],
            'soil_hydration_pct_estimate': hydration,
            'soil_richness_score_estimate': richness,
            'soil_quality_notes': notes,
            'warning': warning,
        }
