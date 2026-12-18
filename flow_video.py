"""30 sec AI-presenter video using your Google Flow credits (browser automation).

Needs flow_generate.py (your Playwright script with generate_video) in the same folder.
Setup: pip install playwright ; flow_generate.py first login must be done once with headless=False.
"""
import json
import subprocess

import groq
import imageio_ffmpeg

SPOKEN = {"Hinglish": "Hindi (Roman letters are fine inside the quote)",
          "Hindi": "Hindi", "English": "English"}


def generate_script(topic, lang):
    response = groq.Groq().chat.completions.create(
        model="openai/gpt-oss-120b",
        max_completion_tokens=4000,
        response_format={"type": "json_object"},
        messages=[{"role": "user", "content": (
            f"Plan a 32 second vertical video where ONE presenter explains: {topic}\n"
            'Return JSON: {"caption": "post caption with 5 hashtags", "character": "", '
            '"scenes": [{"subtitle": "", "prompt": ""}]}\n'
            "character: one detailed visual description of the presenter (age, clothes, hair, room) "
            "reused in every clip.\n"
            "Exactly 4 scenes. subtitle: the exact line spoken, about 16 words, "
            f"in {SPOKEN[lang]}. Scene 1 is a hook, scene 4 ends with a call to follow.\n"
            "prompt: ONE paragraph for a video model: the character description, vertical 9:16, "
            "speaking to camera with natural gestures and lip sync, saying exactly "
            'the subtitle line in quotes. 8 seconds. No text overlays.\n'
            "Do not invent facts or statistics."
        )}],
    )
    try:
        script = json.loads(response.choices[0].message.content)
        scenes = script["scenes"][:4]
        if len(scenes) < 2 or not all(s["subtitle"] and s["prompt"] for s in scenes):
            raise ValueError
        return {"caption": str(script["caption"]), "scenes": scenes}
    except (ValueError, KeyError, TypeError):
        raise RuntimeError("Script sahi format mein nahi aayi, dobara try karo")


def make_video(script, folder, progress=print):
    from flow_generate import generate_video  # imported late: needs playwright

    clips = []
    total = len(script["scenes"])
    for i, scene in enumerate(script["scenes"], 1):
        progress(f"Flow clip {i}/{total} bana raha hoon (kuch minute lagte hain)...")
        clips.append(generate_video(scene["prompt"].replace("\n", " ")))
    progress("Clips jod raha hoon...")
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    command = [ffmpeg, "-y", "-hide_banner"]
    for clip in clips:
        command += ["-i", clip]
    fit = ("scale=1080:1920:force_original_aspect_ratio=decrease,"
           "pad=1080:1920:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30,format=yuv420p")
    parts = "".join(f"[{i}:v]{fit}[v{i}];[{i}:a]aresample=44100,aformat=channel_layouts=stereo[a{i}];"
                    for i in range(len(clips)))
    joined = "".join(f"[v{i}][a{i}]" for i in range(len(clips)))
    command += ["-filter_complex", f"{parts}{joined}concat=n={len(clips)}:v=1:a=1[v][a]",
                "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast",
                "-c:a", "aac", "-movflags", "+faststart", str(folder / "video.mp4")]
    done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if done.returncode:
        raise RuntimeError(f"FFmpeg fail: {done.stderr[-300:]}")
    return folder / "video.mp4"