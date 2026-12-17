#!/usr/bin/env python3
"""Content agent: Groq text + Cloudflare FLUX image, with approvals, then post.

Setup:  pip install groq requests python-dotenv
Environment variables:
    GROQ_API_KEY
    CF_ACCOUNT_ID, CF_API_TOKEN            (Cloudflare Workers AI)
    CLOUDINARY_CLOUD_NAME, CLOUDINARY_UPLOAD_PRESET   (Instagram only)
    TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID   (chat id: @channelname or number)
    WA_TOKEN, WA_PHONE_NUMBER_ID, WA_TO    (optional WhatsApp notification)
    IG_USER_ID, IG_ACCESS_TOKEN (optional: IG_API_HOST)
Run:    python content_agent.py
"""
import base64
import os
import time
import webbrowser
from datetime import datetime
from pathlib import Path

import groq
import requests
from dotenv import load_dotenv

load_dotenv()

TYPES = {
    "1": ("Blog", "600-800 word blog with title, intro, subheadings and conclusion, plain text"),
    "2": ("Instagram post", "catchy hook, short lines, emojis, 8 hashtags, under 1800 characters"),
    "3": ("Telegram post", "short, clear, emojis, under 900 characters, plain text"),
}
# Unified Login tokens use graph.facebook.com; old "Instagram login" tokens use graph.instagram.com
OUTPUT = Path(__file__).resolve().parent / "output"
IG_API = os.environ.get("IG_API_HOST", "https://graph.facebook.com") + "/v26.0"


def yes(question):
    return input(f"{question} (y/n): ").strip().lower() == "y"


def new_post_dir():
    """One folder per post: output/<date_time>/"""
    folder = OUTPUT / f"{datetime.now():%Y-%m-%d_%H-%M-%S}"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def notify_whatsapp(detail):
    """Send 'post done' on WhatsApp. Returns a warning, or "" if fine or not set up."""
    token, phone_id, to = (os.environ.get(k) for k in ("WA_TOKEN", "WA_PHONE_NUMBER_ID", "WA_TO"))
    if not (token and phone_id and to):
        return ""
    detail = " ".join(detail.split())[:200]  # template variables cannot contain new lines
    template = {
        "name": os.environ.get("WA_TEMPLATE", "post_done"),
        "language": {"code": os.environ.get("WA_LANG", "en")},
        "components": [{"type": "body", "parameters": [{"type": "text", "text": detail}]}],
    }
    try:
        result = requests.post(
            f"https://graph.facebook.com/v26.0/{phone_id}/messages",
            headers={"Authorization": f"Bearer {token}"},
            json={"messaging_product": "whatsapp", "to": to, "type": "template",
                  "template": template},
            timeout=30,
        ).json()
    except requests.RequestException as e:
        return f"WhatsApp notification fail: {type(e).__name__}"
    if "error" in result:
        return f"WhatsApp notification fail: {result['error'].get('message')}"
    return ""


def generate(topic, name, style, lang):
    response = groq.Groq().chat.completions.create(
        model="openai/gpt-oss-120b",
        max_completion_tokens=4000,
        messages=[{
            "role": "user",
            "content": (
                f"Write a {name} on '{topic}' in {lang}. Style: {style}. "
                "Return only the content. Do not invent facts or statistics."
            ),
        }],
    )
    return (response.choices[0].message.content or "").strip()


def generate_image(post, path):
    prompt = generate(
        post[:1500], "image prompt",
        "one English sentence describing a photo or illustration, no text or logos in the image",
        "English",
    )
    result = requests.post(
        f"https://api.cloudflare.com/client/v4/accounts/{os.environ['CF_ACCOUNT_ID']}"
        "/ai/run/@cf/black-forest-labs/flux-1-schnell",
        headers={"Authorization": f"Bearer {os.environ['CF_API_TOKEN']}"},
        json={"prompt": prompt[:2000], "steps": 4},
        timeout=120,
    ).json()
    if not result.get("success"):
        raise RuntimeError(result.get("errors"))
    path.write_bytes(base64.b64decode(result["result"]["image"]))


def upload_image(path):
    cloud = os.environ["CLOUDINARY_CLOUD_NAME"]
    with path.open("rb") as f:
        result = requests.post(
            f"https://api.cloudinary.com/v1_1/{cloud}/image/upload",
            data={"upload_preset": os.environ["CLOUDINARY_UPLOAD_PRESET"]},
            files={"file": f},
            timeout=60,
        ).json()
    if "error" in result:
        raise RuntimeError(result["error"].get("message"))
    return result["secure_url"]


def make_image(text, folder):
    """Return the approved image path, or None if skipped."""
    path = folder / "image.jpg"
    while yes("Image generate karu?"):
        try:
            generate_image(text, path)
        except KeyError as e:
            print(f"Environment variable missing: {e}")
            return None
        except (requests.RequestException, RuntimeError, groq.GroqError) as e:
            print(f"Image fail: {e}")
            continue
        print(f"Image saved: {path}")
        webbrowser.open(path.resolve().as_uri())
        if yes("Image pasand hai?"):
            return path
    return None


def post_telegram(text, image=None):
    base = f"https://api.telegram.org/bot{os.environ['TELEGRAM_BOT_TOKEN']}"
    chat = os.environ["TELEGRAM_CHAT_ID"]
    # Photo caption limit is 1024, message limit is 4096
    files = None
    if image:
        files = {"photo": image.read_bytes()}
        caption = text if len(text) <= 1024 else ""
        calls = [("sendPhoto", {"chat_id": chat, "caption": caption})]
        rest = "" if caption else text
    else:
        calls, rest = [], text
    calls += [("sendMessage", {"chat_id": chat, "text": rest[i:i + 4096]})
              for i in range(0, len(rest), 4096)]
    for method, data in calls:
        result = requests.post(
            f"{base}/{method}", data=data, timeout=60,
            files=files if method == "sendPhoto" else None,
        ).json()
        if not result.get("ok"):
            raise RuntimeError(result.get("description"))


def ig_call(method, path, **params):
    params["access_token"] = os.environ["IG_ACCESS_TOKEN"]
    key = "params" if method == "GET" else "data"
    result = requests.request(method, f"{IG_API}/{path}", timeout=60, **{key: params}).json()
    if "error" in result:
        raise RuntimeError(result["error"].get("message"))
    return result


def post_instagram(text, image_url):
    user = os.environ["IG_USER_ID"]
    container = ig_call("POST", f"{user}/media", image_url=image_url,
                        caption=text[:2200], is_ai_generated="true")["id"]
    for _ in range(12):
        status = ig_call("GET", container, fields="status_code").get("status_code")
        if status == "FINISHED":
            break
        if status in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Image processing: {status}")
        time.sleep(5)
    else:
        raise RuntimeError("Image processing timeout")
    ig_call("POST", f"{user}/media_publish", creation_id=container)


def main():
    topic = input("Topic: ").strip()
    print("\n1. Blog  2. Instagram  3. Telegram")
    choice = input("Type (1-3): ").strip()
    if not topic or choice not in TYPES:
        print("Topic ya type galat hai.")
        return
    lang = input("Language (default Hinglish): ").strip() or "Hinglish"
    name, style = TYPES[choice]

    print(f"\nPlan: {name} | Topic: {topic} | Language: {lang}")
    if not yes("Generate karu?"):
        return

    try:
        text = generate(topic, name, style, lang)
    except groq.GroqError as e:
        print(f"Error: {e}")
        return
    if not text:
        print("Khali response aaya, dobara try karo.")
        return

    folder = new_post_dir()
    filename = folder / "content.md"
    filename.write_text(text, encoding="utf-8")
    print(f"\n{text}\n\nSaved: {filename}")

    if choice == "1":
        return
    image = make_image(text, folder)
    if choice == "2" and not image:
        print("Instagram ke liye image zaroori hai.")
        return
    if not yes(f"Ye post {name.split()[0]} par publish karu?"):
        return

    try:
        if choice == "2":
            post_instagram(text, upload_image(image))
        else:
            post_telegram(text, image)
        print("Post ho gaya!")
        warning = notify_whatsapp(f"{name} - {topic}")
        if warning:
            print(warning)
    except KeyError as e:
        print(f"Environment variable missing: {e}")
    except requests.RequestException as e:
        # exception text can contain the bot token, so print only its type
        print(f"Network error: {type(e).__name__}")
    except RuntimeError as e:
        print(f"Post fail: {e}")


if __name__ == "__main__":
    main()