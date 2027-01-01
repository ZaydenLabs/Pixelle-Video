"""Check each scene of a previously completed Standard static video without inference."""
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
from PIL import Image


def verify(folder):
    frames = json.loads((folder / "storyboard.json").read_text(encoding="utf8"))["frames"]
    video = str(folder / "final.mp4")
    rate = int(subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=sample_rate",
        "-of", "csv=p=0", video,
    ]))
    audio = np.frombuffer(subprocess.check_output([
        "ffmpeg", "-v", "error", "-i", video, "-vn", "-ac", "1",
        "-f", "f32le", "-",
    ]), dtype="<f4")
    references = []
    for i in range(len(frames)):
        with Image.open(folder / "frames" / f"{i+1:02d}_composed.png") as img:
            references.append(np.array(img.convert("L").resize((270, 480)), dtype=float))
    start = 0
    for i, frame in enumerate(frames):
        end = start + frame["duration"]
        speech = audio[round(start*rate):round(end*rate)]
        rms = 20 * np.log10(np.sqrt(np.mean(speech ** 2)))
        assert rms > -50 and frame["narration"].strip()
        pixels = subprocess.check_output([
            "ffmpeg", "-v", "error", "-ss", str((start + end)/2), "-i", video,
            "-frames:v", "1", "-vf", "scale=270:480", "-pix_fmt", "gray", "-f", "rawvideo", "-",
        ])
        sample = np.frombuffer(pixels, dtype=np.uint8).reshape(480, 270)
        distances = np.mean(np.abs(np.stack(references) - sample), axis=(1, 2))
        assert np.argmin(distances) == i and distances[i] < 5
        print(f"Scene {i+1}: RMS {rms:.1f} dBFS, matched frame {i+1}, MAE {distances[i]:.2f}")
        start = end


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
