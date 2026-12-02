"""Video intake processor: extracts sharpest plant keyframe + audio track for ASR."""

import logging
from pathlib import Path
import subprocess
from typing import Optional, Tuple
import cv2

logger = logging.getLogger(__name__)


def extract_best_frame_and_audio(
    video_path: Path,
    out_image_path: Path,
    out_audio_path: Path,
) -> Tuple[bool, Optional[Path]]:
    """
    Samples up to 12 frames from video_path, picks the sharpest frame (highest Laplacian variance),
    and extracts an optional 16kHz mono WAV audio track using imageio_ffmpeg.
    """
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        return False, None

    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    step = max(1, total_frames // 12) if total_frames > 0 else 5

    best_frame = None
    best_sharpness = -1.0
    idx = 0
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        if idx % step == 0:
            gray = cv2.cvtColor(cv2.resize(frame, (512, 512)), cv2.COLOR_BGR2GRAY)
            sharp = float(cv2.Laplacian(gray, cv2.CV_64F).var())
            if sharp > best_sharpness:
                best_sharpness = sharp
                best_frame = frame
        idx += 1
        if idx > 360:
            break
    cap.release()

    if best_frame is None:
        return False, None

    cv2.imwrite(str(out_image_path), best_frame, [cv2.IMWRITE_JPEG_QUALITY, 92])

    # Extract audio track if present
    extracted_audio: Optional[Path] = None
    try:
        import imageio_ffmpeg
        ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
        res = subprocess.run(
            [
                ffmpeg_exe,
                "-y",
                "-i",
                str(video_path),
                "-vn",
                "-ar",
                "16000",
                "-ac",
                "1",
                "-c:a",
                "pcm_s16le",
                str(out_audio_path),
            ],
            capture_output=True,
            timeout=25,
        )
        if res.returncode == 0 and out_audio_path.exists() and out_audio_path.stat().st_size > 2000:
            extracted_audio = out_audio_path
    except Exception as exc:
        logger.info("No audio extracted from video (%s): %s", video_path.name, exc)

    return out_image_path.exists(), extracted_audio
