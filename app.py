
import streamlit as st
import subprocess
import tempfile
import os
import re
import json
from pathlib import Path
from PIL import Image, ImageOps
import imageio_ffmpeg

st.set_page_config(
    page_title="RYAN VIDEO MAKER V2",
    page_icon="🎬",
    layout="wide"
)

st.title("🎬 RYAN VIDEO MAKER V2")
st.caption("Bulk Image + Voiceover Video Maker")

st.warning(
    "Free hosting has processing limits. "
    "Large video rendering may take time or fail."
)

images = st.file_uploader(
    "Upload Images (150–300+)",
    type=["png", "jpg", "jpeg", "webp"],
    accept_multiple_files=True
)

audio = st.file_uploader(
    "Upload Voiceover",
    type=["mp3", "wav", "m4a", "aac", "ogg"]
)

script_file = st.file_uploader(
    "Upload Script TXT (Optional)",
    type=["txt"]
)

script = st.text_area(
    "Or Paste Script — one section per image",
    height=180
)

if script_file and not script.strip():
    script = script_file.getvalue().decode(
        "utf-8", errors="ignore"
    )

resolution = st.selectbox(
    "Video Resolution",
    ["1920x1080", "1080x1920", "1080x1080"]
)

fps = st.selectbox("FPS", [24, 25, 30], index=2)

fit = st.selectbox(
    "Image Fit",
    ["Cover (Fill Screen)", "Contain (Show Full Image)"]
)

def natural_key(filename):
    return [
        int(part) if part.isdigit() else part.lower()
        for part in re.split(r"(\d+)", filename)
    ]

def get_duration(ffmpeg, audio_path):
    result = subprocess.run(
        [ffmpeg, "-i", audio_path],
        capture_output=True,
        text=True
    )
    match = re.search(
        r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)",
        result.stderr
    )
    if not match:
        raise ValueError("Audio duration could not be detected.")

    hours, minutes, seconds = match.groups()
    return (
        int(hours) * 3600
        + int(minutes) * 60
        + float(seconds)
    )

def make_video(image_files, audio_file, script_text,
               resolution, fps, fit):
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    width, height = map(int, resolution.split("x"))

    with tempfile.TemporaryDirectory() as temp:
        image_dir = Path(temp) / "images"
        image_dir.mkdir()

        audio_path = Path(temp) / "voiceover"
        audio_path.write_bytes(audio_file)

        duration = get_duration(ffmpeg, str(audio_path))

        lines = [
            line.strip()
            for line in script_text.splitlines()
            if line.strip()
        ]

        if lines and len(lines) != len(image_files):
            raise ValueError(
                f"Images: {len(image_files)} | "
                f"Script lines: {len(lines)}. "
                "Please use one non-empty script line per image."
            )

        if lines:
            weights = [max(1, len(line.split())) for line in lines]
        else:
            weights = [1] * len(image_files)

        total_weight = sum(weights)
        durations = [
            duration * weight / total_weight
            for weight in weights
        ]

        concat_path = Path(temp) / "images.txt"

        with open(concat_path, "w", encoding="utf-8") as file:
            for index, uploaded in enumerate(image_files):
                image = Image.open(uploaded).convert("RGB")

                if fit.startswith("Cover"):
                    image = ImageOps.fit(
                        image,
                        (width, height),
                        method=Image.Resampling.LANCZOS
                    )
                else:
                    image.thumbnail(
                        (width, height),
                        Image.Resampling.LANCZOS
                    )
                    canvas = Image.new(
                        "RGB", (width, height), "white"
                    )
                    canvas.paste(
                        image,
                        (
                            (width - image.width) // 2,
                            (height - image.height) // 2
                        )
                    )
                    image = canvas

                image_path = image_dir / f"{index:05d}.jpg"
                image.save(
                    image_path,
                    "JPEG",
                    quality=85,
                    optimize=True
                )

                safe_path = str(image_path).replace("\\", "/")
                file.write(f"file '{safe_path}'\n")
                file.write(f"duration {durations[index]:.6f}\n")

            last_path = str(
                image_dir / f"{len(image_files)-1:05d}.jpg"
            ).replace("\\", "/")
            file.write(f"file '{last_path}'\n")

        output_path = Path(temp) / "RYAN_VIDEO_MAKER_V2.mp4"

        command = [
            ffmpeg,
            "-y",
            "-f", "concat",
            "-safe", "0",
            "-i", str(concat_path),
            "-i", str(audio_path),
            "-map", "0:v:0",
            "-map", "1:a:0",
            "-vf", f"fps={fps},format=yuv420p",
            "-c:v", "libx264",
            "-preset", "ultrafast",
            "-crf", "24",
            "-c:a", "aac",
            "-b:a", "128k",
            "-t", str(duration),
            "-movflags", "+faststart",
            str(output_path)
        ]

        subprocess.run(
            command,
            check=True,
            capture_output=True,
            text=True
        )

        return output_path.read_bytes()

if st.button("🎬 CREATE VIDEO", type="primary"):
    if not images or not audio:
        st.error("Please upload images and voiceover.")
    elif len(images) > 350:
        st.error("Maximum 350 images per video.")
    else:
        try:
            images = sorted(images, key=lambda x: natural_key(x.name))

            with st.spinner(
                f"Preparing {len(images)} images and rendering video..."
            ):
                video = make_video(
                    images,
                    audio.getvalue(),
                    script,
                    resolution,
                    fps,
                    fit
                )

            st.success("Video created successfully!")
            st.video(video)

            st.download_button(
                "⬇️ DOWNLOAD MP4",
                data=video,
                file_name="RYAN_VIDEO_V2.mp4",
                mime="video/mp4"
            )

        except Exception as error:
            st.error(f"Video creation failed: {error}")
