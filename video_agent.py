#!/usr/bin/env python3
"""Free 30 sec vertical video: Groq script + FLUX images + edge-tts voice + FFmpeg.

Setup:  pip install groq requests python-dotenv edge-tts imageio-ffmpeg
Needs content_agent.py in the same folder.

Optional talking presenter (SadTalker installed locally), set in .env:
    SADTALKER_DIR, SADTALKER_PYTHON, SADTALKER_CPU=1 (only without NVIDIA GPU)
and keep presenter.jpg (a clear front face photo) next to this file.
"""
import asyncio
import json
import os
import re
import subprocess
import time
from pathlib import Path

import edge_tts
import groq
import imageio_ffmpeg
import requests

import content_agent as agent  # also loads .env

VOICES = {"Hinglish": "hi-IN-SwaraNeural", "Hindi": "hi-IN-SwaraNeural",
          "English": "en-IN-NeerjaNeural"}
SPOKEN = {
    "Hinglish": "Hindi written in Devanagari (common English words allowed)",
    "Hindi": "Hindi in Devanagari",
    "English": "English",
}
SHOWN = {
    "Hinglish": "the same sentence in Hinglish using Roman letters",
    "Hindi": "the same sentence in Devanagari",
    "English": "the same sentence",
}


def generate_script(topic, lang):
    response = groq.Groq().chat.completions.create(
        model="openai/gpt-oss-120b",
        max_completion_tokens=4000,
        response_format={"type": "json_object"},
        messages=[{"role": "user", "content": (
            f"Write a script for a 30 second vertical video about: {topic}\n"
            "Return JSON: {\"caption\": \"post caption with 5 hashtags\", \"scenes\": "
            "[{\"voice\": \"\", \"subtitle\": \"\", \"image\": \"\"}]}\n"
            "Exactly 6 scenes, each about 11 spoken words. Scene 1 is a strong hook.\n"
            f"voice: {SPOKEN[lang]}. subtitle: {SHOWN[lang]}.\n"
            "image: English description of a picture, main subject centered, no text.\n"
            "Do not invent facts or statistics."
        )}],
    )
    try:
        script = json.loads(response.choices[0].message.content)
        scenes = script["scenes"][:8]
        if not scenes or not all(s["voice"] and s["subtitle"] and s["image"] for s in scenes):
            raise ValueError
        return {"caption": str(script["caption"]), "scenes": scenes}
    except (ValueError, KeyError, TypeError):
        raise RuntimeError("Script sahi format mein nahi aayi, dobara try karo")


def preview(script):
    lines = [f"{i}. {s['subtitle']}" for i, s in enumerate(script["scenes"], 1)]
    return "\n".join(lines) + f"\n\nCaption: {script['caption']}"


def speak(text, voice, path):
    try:
        asyncio.run(edge_tts.Communicate(text, voice).save(str(path)))
    except Exception as e:  # unofficial service, many possible error types
        raise RuntimeError(f"Voice fail: {type(e).__name__}. 'pip install -U edge-tts' try karo")


def make_image(prompt, path):
    result = requests.post(
        f"https://api.cloudflare.com/client/v4/accounts/{os.environ['CF_ACCOUNT_ID']}"
        "/ai/run/@cf/black-forest-labs/flux-1-schnell",
        headers={"Authorization": f"Bearer {os.environ['CF_API_TOKEN']}"},
        json={"prompt": f"vertical composition, centered subject, {prompt}"[:2000], "steps": 4},
        timeout=120,
    ).json()
    if not result.get("success"):
        raise RuntimeError(f"Image fail: {result.get('errors')}")
    path.write_bytes(agent.base64.b64decode(result["result"]["image"]))


def ffmpeg(folder, *args):
    # run inside the folder so the subtitle filter needs no Windows path escaping
    done = subprocess.run(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-hide_banner", *args],
        cwd=folder, capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    return done


def duration(folder, name):
    info = ffmpeg(folder, "-i", name).stderr
    match = re.search(r"Duration: (\d+):(\d+):([\d.]+)", info)
    if not match:
        raise RuntimeError(f"Audio read fail: {name}")
    h, m, s = match.groups()
    return int(h) * 3600 + int(m) * 60 + float(s)


def render_scene(folder, i, subtitle):
    seconds = duration(folder, f"voice{i}.mp3") + 0.3
    (folder / f"sub{i}.srt").write_text(
        f"1\n00:00:00,000 --> 00:01:00,000\n{subtitle}\n", encoding="utf-8")
    video = (
        "scale=1620:2880:force_original_aspect_ratio=increase,crop=1620:2880,"
        "zoompan=z='1+0.0007*on':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
        ":s=1080x1920:fps=30,"
        f"subtitles=sub{i}.srt:force_style='FontSize=13,Bold=1,Outline=2,MarginV=55',"
        "format=yuv420p"
    )
    done = ffmpeg(
        folder, "-loop", "1", "-framerate", "30", "-i", f"scene{i}.jpg", "-i", f"voice{i}.mp3",
        "-vf", video, "-af", "apad", "-t", f"{seconds:.2f}",
        "-c:v", "libx264", "-preset", "veryfast", "-c:a", "aac", "-ar", "44100", "-ac", "2",
        f"clip{i}.mp4",
    )
    if done.returncode:
        raise RuntimeError(f"FFmpeg fail: {done.stderr[-300:]}")


def add_presenter(folder, progress):
    """Overlay a talking head (SadTalker) on the video. Skipped if not set up."""
    home = os.environ.get("SADTALKER_DIR")
    if not home:
        return
    photo = Path(__file__).resolve().parent / "presenter.jpg"
    python = os.environ.get("SADTALKER_PYTHON", "")
    if not (photo.exists() and Path(python).exists() and (Path(home) / "inference.py").exists()):
        progress("Presenter skip: presenter.jpg, SADTALKER_PYTHON ya SADTALKER_DIR check karo")
        return
    progress("Presenter bana raha hoon (isme kaafi time lag sakta hai)...")
    if ffmpeg(folder, "-i", "video.mp4", "-vn", "-ar", "16000", "-ac", "1", "speech.wav").returncode:
        raise RuntimeError("Audio nikalne mein fail")
    command = [python, "inference.py", "--driven_audio", str(folder / "speech.wav"),
               "--source_image", str(photo), "--result_dir", str(folder / "talk"),
               "--still", "--preprocess", "crop", "--size", "256"]
    if os.environ.get("SADTALKER_CPU") == "1":
        command.append("--cpu")
    done = subprocess.run(command, cwd=home)  # SadTalker's progress shows in the terminal
    results = sorted((folder / "talk").glob("*.mp4"), key=lambda p: p.stat().st_mtime)
    if done.returncode or not results:
        progress("Presenter fail hua, bina presenter wala video de raha hoon. Terminal dekho.")
        return
    done = ffmpeg(
        folder, "-i", "video.mp4", "-i", str(results[-1]),
        "-filter_complex", "[1:v]scale=-2:340[p];[0:v][p]overlay=W-w-20:H-h-10:eof_action=repeat[v]",
        "-map", "[v]", "-map", "0:a", "-c:v", "libx264", "-preset", "veryfast",
        "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", "final.mp4",
    )
    if done.returncode:
        raise RuntimeError(f"FFmpeg fail: {done.stderr[-300:]}")
    (folder / "final.mp4").replace(folder / "video.mp4")


def make_video(script, lang, folder, progress=print):
    for i, scene in enumerate(script["scenes"]):
        progress(f"Scene {i + 1}/{len(script['scenes'])} bana raha hoon...")
        make_image(scene["image"], folder / f"scene{i}.jpg")
        speak(scene["voice"], VOICES[lang], folder / f"voice{i}.mp3")
        render_scene(folder, i, scene["subtitle"])
    (folder / "clips.txt").write_text(
        "".join(f"file clip{i}.mp4\n" for i in range(len(script["scenes"]))), encoding="utf-8")
    done = ffmpeg(folder, "-f", "concat", "-safe", "0", "-i", "clips.txt",
                  "-c", "copy", "-movflags", "+faststart", "video.mp4")
    if done.returncode:
        raise RuntimeError(f"FFmpeg fail: {done.stderr[-300:]}")
    add_presenter(folder, progress)
    return folder / "video.mp4"


def post_telegram_video(path, caption):
    with path.open("rb") as f:
        result = requests.post(
            f"https://api.telegram.org/bot{os.environ['TELEGRAM_BOT_TOKEN']}/sendVideo",
            data={"chat_id": os.environ["TELEGRAM_CHAT_ID"], "caption": caption[:1024]},
            files={"video": f}, timeout=300,
        ).json()
    if not result.get("ok"):
        raise RuntimeError(result.get("description"))


def post_reel(path, caption):
    user = os.environ["IG_USER_ID"]
    with path.open("rb") as f:
        upload = requests.post(
            f"https://api.cloudinary.com/v1_1/{os.environ['CLOUDINARY_CLOUD_NAME']}/video/upload",
            data={"upload_preset": os.environ["CLOUDINARY_UPLOAD_PRESET"]},
            files={"file": f}, timeout=300,
        ).json()
    if "error" in upload:
        raise RuntimeError(upload["error"].get("message"))
    container = agent.ig_call(
        "POST", f"{user}/media", media_type="REELS", video_url=upload["secure_url"],
        caption=caption[:2200], is_ai_generated="true")["id"]
    for _ in range(60):  # video processing can take a few minutes
        status = agent.ig_call("GET", container, fields="status_code").get("status_code")
        if status == "FINISHED":
            break
        if status in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Video processing: {status}")
        time.sleep(5)
    else:
        raise RuntimeError("Video processing timeout")
    agent.ig_call("POST", f"{user}/media_publish", creation_id=container)


def transcribe(audio_bytes):
    """Telegram voice note -> text (Groq Whisper)."""
    result = groq.Groq().audio.transcriptions.create(
        file=("voice.ogg", audio_bytes), model="whisper-large-v3-turbo")
    return result.text.strip()