"""Generate realistic multi-crop image, blurry, audio, and MP4 video fixtures for CropDesk."""

from pathlib import Path
import subprocess
import cv2
import numpy as np

FIXTURES_DIR = Path(__file__).resolve().parent.parent / "datasets" / "fixtures"
FIXTURES_DIR.mkdir(parents=True, exist_ok=True)


def _base_leaf_canvas(leaf_color=(45, 138, 55), narrow=False) -> np.ndarray:
    rng = np.random.default_rng(42)
    img = np.zeros((512, 512, 3), dtype=np.uint8)
    img[:] = (35, 50, 40)
    noise = rng.integers(-8, 9, size=img.shape, dtype=np.int16)
    img = np.clip(img.astype(np.int16) + noise, 0, 255).astype(np.uint8)

    if narrow:
        pts = np.array([[256, 30], [310, 140], [318, 280], [295, 440], [256, 480], [218, 440], [195, 280], [202, 140]], dtype=np.int32)
    else:
        pts = np.array([[256, 40], [340, 120], [420, 220], [390, 340], [310, 440], [256, 470], [200, 440], [120, 340], [95, 220], [170, 120]], dtype=np.int32)

    cv2.fillPoly(img, [pts], leaf_color)
    cv2.line(img, (256, 45), (256, 465), (75, 175, 85), 3)
    if not narrow:
        for y in range(110, 420, 55):
            cv2.line(img, (256, y), (140, y - 35), (70, 165, 80), 2)
            cv2.line(img, (256, y), (370, y - 35), (70, 165, 80), 2)
    return img


def make_clear_tomato_leaf(path: Path) -> None:
    img = _base_leaf_canvas()
    lesions = [(205, 195, 28), (310, 240, 24), (235, 315, 30), (175, 285, 20), (325, 345, 22), (285, 155, 18)]
    for cx, cy, r in lesions:
        cv2.circle(img, (cx, cy), r + 8, (40, 195, 225), -1)
        cv2.circle(img, (cx, cy), r, (28, 68, 125), -1)
        cv2.circle(img, (cx, cy), max(4, r // 2), (22, 42, 85), 2)
    cv2.imwrite(str(path), img, [cv2.IMWRITE_JPEG_QUALITY, 95])


def make_blurry_tomato_leaf(clear_path: Path, blurry_path: Path) -> None:
    img = cv2.imread(str(clear_path))
    blurred = cv2.GaussianBlur(img, (41, 41), 16.0)
    cv2.imwrite(str(blurry_path), blurred, [cv2.IMWRITE_JPEG_QUALITY, 85])


def make_rice_blast_leaf(path: Path) -> None:
    img = _base_leaf_canvas((50, 145, 55), narrow=True)
    diamonds = [(245, 160), (265, 245), (242, 330), (268, 390)]
    for cx, cy in diamonds:
        pts = np.array([[cx, cy - 22], [cx + 12, cy], [cx, cy + 22], [cx - 12, cy]], dtype=np.int32)
        cv2.fillPoly(img, [pts], (35, 70, 120))
        inner = np.array([[cx, cy - 13], [cx + 6, cy], [cx, cy + 13], [cx - 6, cy]], dtype=np.int32)
        cv2.fillPoly(img, [inner], (190, 195, 200))
    cv2.imwrite(str(path), img, [cv2.IMWRITE_JPEG_QUALITY, 95])


def make_wheat_rust_leaf(path: Path) -> None:
    img = _base_leaf_canvas((55, 140, 60), narrow=True)
    for x in (225, 242, 270, 286):
        for y in range(110, 410, 16):
            cv2.circle(img, (x, y), 4, (30, 185, 240), -1)
    cv2.imwrite(str(path), img, [cv2.IMWRITE_JPEG_QUALITY, 95])


def make_potato_blight_leaf(path: Path) -> None:
    img = _base_leaf_canvas((42, 130, 52))
    cv2.ellipse(img, (180, 240), (48, 32), 20, 0, 360, (25, 45, 75), -1)
    cv2.ellipse(img, (320, 300), (42, 28), -15, 0, 360, (220, 225, 225), 3)
    cv2.ellipse(img, (320, 300), (35, 22), -15, 0, 360, (30, 50, 80), -1)
    cv2.imwrite(str(path), img, [cv2.IMWRITE_JPEG_QUALITY, 95])


def make_chilli_spot_leaf(path: Path) -> None:
    img = _base_leaf_canvas((40, 135, 50), narrow=True)
    for cx, cy in [(245, 190), (265, 270), (240, 350)]:
        cv2.circle(img, (cx, cy), 14, (35, 180, 220), -1)
        cv2.circle(img, (cx, cy), 9, (25, 40, 75), -1)
    cv2.imwrite(str(path), img, [cv2.IMWRITE_JPEG_QUALITY, 95])


def make_grape_mildew_leaf(path: Path) -> None:
    img = _base_leaf_canvas((48, 132, 54))
    for cx, cy, r in [(200, 210, 42), (310, 270, 48), (240, 340, 36)]:
        cv2.circle(img, (cx, cy), r, (225, 230, 225), -1)
    cv2.imwrite(str(path), img, [cv2.IMWRITE_JPEG_QUALITY, 95])


def make_sample_video(clear_path: Path, video_path: Path) -> None:
    img = cv2.imread(str(clear_path))
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(video_path), fourcc, 5.0, (512, 512))
    for i in range(10):
        # Mix slightly blurred frames + crisp frames so video keyframe selector picks sharp frame
        frame = cv2.GaussianBlur(img, (15, 15), 4.0) if i < 3 else img
        writer.write(frame)
    writer.release()


def make_voice_wav(wav_path: Path) -> None:
    text = (
        "Tomato crop planted 45 days ago. "
        "Yellow brown spots seen on leaves after heavy rainfall last week."
    )
    ps_script = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        f"$s.SetOutputToWaveFile('{str(wav_path)}'); "
        f"$s.Speak('{text}'); "
        "$s.Dispose();"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", ps_script], check=True)


if __name__ == "__main__":
    clear_jpg = FIXTURES_DIR / "tomato_spots_clear.jpg"
    blurry_jpg = FIXTURES_DIR / "tomato_blurry.jpg"
    voice_wav = FIXTURES_DIR / "tomato_45days_rain.wav"
    sample_mp4 = FIXTURES_DIR / "tomato_sample_video.mp4"

    make_clear_tomato_leaf(clear_jpg)
    make_blurry_tomato_leaf(clear_jpg, blurry_jpg)
    make_rice_blast_leaf(FIXTURES_DIR / "rice_blast_clear.jpg")
    make_wheat_rust_leaf(FIXTURES_DIR / "wheat_rust_clear.jpg")
    make_potato_blight_leaf(FIXTURES_DIR / "potato_blight_clear.jpg")
    make_chilli_spot_leaf(FIXTURES_DIR / "chilli_spot_clear.jpg")
    make_grape_mildew_leaf(FIXTURES_DIR / "grape_mildew_clear.jpg")
    make_sample_video(clear_jpg, sample_mp4)
    make_voice_wav(voice_wav)
    print("Generated all multi-crop & video fixtures in", FIXTURES_DIR)
