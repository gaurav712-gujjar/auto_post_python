# #!/usr/bin/env python3
# """Control the content agent from Telegram, with approval buttons.

# Needs content_agent.py in the same folder, and TELEGRAM_OWNER_ID in .env
# (send /start to the bot once, it replies with your id).
# Run:  python telegram_bot.py
# """
# import itertools
# import os
# import time

# import groq
# import requests

# import content_agent as agent  # also loads .env
# import video_agent as video

# API = f"https://api.telegram.org/bot{os.environ['TELEGRAM_BOT_TOKEN']}"
# OWNER = os.environ.get("TELEGRAM_OWNER_ID", "")
# ids = itertools.count(int(time.time()))
# offset = 0


# class Cancel(Exception):
#     pass


# def api(method, files=None, **data):
#     result = requests.post(f"{API}/{method}", data=None if method == "getUpdates" else data,
#                            json=data if method == "getUpdates" else None,
#                            files=files, timeout=300 if files else 70).json()
#     if not result.get("ok"):
#         raise RuntimeError(result.get("description"))
#     return result["result"]


# def say(text, **extra):
#     for i in range(0, len(text), 4096):
#         api("sendMessage", chat_id=OWNER, text=text[i:i + 4096], **extra)


# def updates():
#     """Yield the owner's messages and button presses, private chat only."""
#     global offset
#     while True:
#         try:
#             batch = api("getUpdates", offset=offset, timeout=50,
#                         allowed_updates=["message", "callback_query"])
#         except (requests.RequestException, RuntimeError) as e:
#             print(f"Polling error: {type(e).__name__}")
#             time.sleep(5)
#             continue
#         for u in batch:
#             offset = u["update_id"] + 1
#             press = u.get("callback_query")
#             item = press or u.get("message") or {}
#             chat = (item.get("message", {}) if press else item).get("chat", {})
#             if chat.get("type") != "private":
#                 continue
#             user = str(item["from"]["id"])
#             print(f"Message mila: user={user}, TELEGRAM_OWNER_ID={OWNER or 'set nahi'}", flush=True)
#             if not OWNER:
#                 api("sendMessage", chat_id=user, text=f"TELEGRAM_OWNER_ID={user}")
#             elif user == OWNER:
#                 if press:
#                     try:
#                         api("answerCallbackQuery", callback_query_id=press["id"])
#                     except (requests.RequestException, RuntimeError):
#                         pass  # old button press; safe to ignore
#                     yield "button", press["data"]
#                 else:
#                     if "voice" in item:
#                         yield "voice", item["voice"]["file_id"]
#                     else:
#                         yield "text", item.get("text", "").strip()


# def ask(events, question, options):
#     """Show buttons and wait for a press on this question."""
#     qid = str(next(ids))
#     rows = [[{"text": o, "callback_data": f"{qid}:{o}"} for o in options]]
#     api("sendMessage", chat_id=OWNER, text=question,
#         reply_markup=requests.compat.json.dumps({"inline_keyboard": rows}))
#     for kind, value in events:
#         if value == "/cancel":
#             raise Cancel
#         if kind == "button" and value.startswith(qid + ":"):
#             return value.split(":", 1)[1]
#         say("Upar wale button dabao, ya /cancel bhejo.")


# def voice_to_text(file_id):
#     info = api("getFile", file_id=file_id)
#     token = os.environ["TELEGRAM_BOT_TOKEN"]
#     audio = requests.get(f"https://api.telegram.org/file/bot{token}/{info['file_path']}",
#                          timeout=60)
#     audio.raise_for_status()
#     return video.transcribe(audio.content)


# def video_flow(events, topic):
#     lang = ask(events, "Language?", ["Hinglish", "English", "Hindi"])
#     if ask(events, f"Video script banau?\nTopic: {topic} | {lang}", ["Haan", "Nahi"]) == "Nahi":
#         raise Cancel
#     while True:
#         say("Script likh raha hoon...")
#         script = video.generate_script(topic, lang)
#         say(video.preview(script))
#         choice = ask(events, "Script pasand hai? Haan dabate hi video banega.",
#                      ["Haan", "Dobara", "Cancel"])
#         if choice == "Cancel":
#             raise Cancel
#         if choice == "Haan":
#             break

#     folder = agent.new_post_dir()
#     (folder / "content.md").write_text(video.preview(script), encoding="utf-8")
#     path = video.make_video(script, lang, folder, progress=say)
#     api("sendVideo", chat_id=OWNER, files={"video": path.read_bytes()})

#     target = ask(events, "Video kahan publish karu?",
#                  ["Instagram", "Telegram", "Sirf save"])
#     if target == "Sirf save":
#         say(f"Save ho gaya: {path}")
#         return
#     say("Publish kar raha hoon...")
#     if target == "Instagram":
#         video.post_reel(path, script["caption"])
#     else:
#         video.post_telegram_video(path, script["caption"])
#     say("Post ho gaya!")
#     warning = agent.notify_whatsapp(f"{target} video - {topic}")
#     if warning:
#         say(warning)


# def run_flow(events, topic):
#     name = ask(events, f"Topic: {topic}\nKya banana hai?", ["Blog", "Instagram", "Telegram", "Video"])
#     if name == "Video":
#         video_flow(events, topic)
#         return
#     lang = ask(events, "Language?", ["Hinglish", "English", "Hindi"])
#     name, style = next(v for v in agent.TYPES.values() if v[0].startswith(name))

#     if ask(events, f"Plan: {name} | {topic} | {lang}\nGenerate karu?", ["Haan", "Nahi"]) == "Nahi":
#         raise Cancel
#     while True:
#         say("Likh raha hoon...")
#         text = agent.generate(topic, name, style, lang)
#         if not text:
#             raise RuntimeError("Khali response aaya")
#         say(text)
#         choice = ask(events, "Text pasand hai?", ["Haan", "Dobara", "Cancel"])
#         if choice == "Cancel":
#             raise Cancel
#         if choice == "Haan":
#             break

#     folder = agent.new_post_dir()
#     (folder / "content.md").write_text(text, encoding="utf-8")
#     if name == "Blog":
#         say("Blog save ho gaya.")
#         return

#     image = None
#     if ask(events, "Image generate karu?", ["Haan", "Nahi"]) == "Haan":
#         path = folder / "image.jpg"
#         while True:
#             say("Image bana raha hoon...")
#             agent.generate_image(text, path)
#             api("sendPhoto", chat_id=OWNER, files={"photo": path.read_bytes()})
#             choice = ask(events, "Image pasand hai?", ["Haan", "Dobara", "Bina image", "Cancel"])
#             if choice == "Cancel":
#                 raise Cancel
#             if choice != "Dobara":
#                 image = path if choice == "Haan" else None
#                 break

#     if name.startswith("Instagram") and not image:
#         say("Instagram ke liye image zaroori hai. Post cancel.")
#         return
#     if ask(events, f"{name.split()[0]} par publish karu?", ["Publish", "Cancel"]) != "Publish":
#         raise Cancel
#     if name.startswith("Instagram"):
#         agent.post_instagram(text, agent.upload_image(image))
#     else:
#         agent.post_telegram(text, image)
#     say("Post ho gaya!")
#     warning = agent.notify_whatsapp(f"{name} - {topic}")
#     if warning:
#         say(warning)


# def main():
#     events = updates()
#     print(f"Bot chal raha hai: @{api('getMe')['username']}. Band karne ke liye Ctrl+C.", flush=True)
#     for kind, value in events:
#         if kind == "button" or not value:
#             continue
#         if kind == "text" and value.startswith("/"):
#             say("Topic likho ya voice note bhejo. Rokne ke liye /cancel.")
#             continue
#         try:
#             if kind == "voice":
#                 say("Sun raha hoon...")
#                 value = voice_to_text(value)
#                 if not value or ask(events, f"Topic: {value}\nSahi hai?", ["Haan", "Nahi"]) == "Nahi":
#                     say("Dobara bolo ya likho.")
#                     continue
#             run_flow(events, value)
#         except Cancel:
#             say("Cancel kar diya. Naya topic bhejo.")
#         except KeyError as e:
#             say(f".env mein missing: {e}")
#         except requests.RequestException as e:
#             # exception text can contain tokens, so send only its type
#             say(f"Network error: {type(e).__name__}")
#         except (RuntimeError, groq.GroqError) as e:
#             say(f"Error: {e}")


# if __name__ == "__main__":
#     main()
#!/usr/bin/env python3
#!/usr/bin/env python3

#!/usr/bin/env python3

#!/usr/bin/env python3

#!/usr/bin/env python3
"""Control the content agent from Telegram, with approval buttons.

Needs content_agent.py in the same folder, and TELEGRAM_OWNER_ID in .env
(send /start to the bot once, it replies with your id).
Run:  python telegram_bot.py
"""
#!/usr/bin/env python3
"""Control the content agent from Telegram, with approval buttons.

Needs content_agent.py in the same folder, and TELEGRAM_OWNER_ID in .env
(send /start to the bot once, it replies with your id).
Run:  python telegram_bot.py
"""
import itertools
import os
import time

import groq
import requests

import content_agent as agent  # also loads .env
import video_agent as video
import flow_video

API = f"https://api.telegram.org/bot{os.environ['TELEGRAM_BOT_TOKEN']}"
OWNER = os.environ.get("TELEGRAM_OWNER_ID", "")
ids = itertools.count(int(time.time()))
offset = 0


class Cancel(Exception):
    pass


def api(method, files=None, **data):
    result = requests.post(f"{API}/{method}", data=None if method == "getUpdates" else data,
                           json=data if method == "getUpdates" else None,
                           files=files, timeout=300 if files else 70).json()
    if not result.get("ok"):
        raise RuntimeError(result.get("description"))
    return result["result"]


def say(text, **extra):
    for i in range(0, len(text), 4096):
        api("sendMessage", chat_id=OWNER, text=text[i:i + 4096], **extra)


def updates():
    """Yield the owner's messages and button presses, private chat only."""
    global offset
    while True:
        try:
            batch = api("getUpdates", offset=offset, timeout=50,
                        allowed_updates=["message", "callback_query"])
        except (requests.RequestException, RuntimeError) as e:
            print(f"Polling error: {type(e).__name__}")
            time.sleep(5)
            continue
        for u in batch:
            offset = u["update_id"] + 1
            press = u.get("callback_query")
            item = press or u.get("message") or {}
            chat = (item.get("message", {}) if press else item).get("chat", {})
            if chat.get("type") != "private":
                continue
            user = str(item["from"]["id"])
            print(f"Message mila: user={user}, TELEGRAM_OWNER_ID={OWNER or 'set nahi'}", flush=True)
            if not OWNER:
                api("sendMessage", chat_id=user, text=f"TELEGRAM_OWNER_ID={user}")
            elif user == OWNER:
                if press:
                    try:
                        api("answerCallbackQuery", callback_query_id=press["id"])
                    except (requests.RequestException, RuntimeError):
                        pass  # old button press; safe to ignore
                    yield "button", press["data"]
                else:
                    if "voice" in item:
                        yield "voice", item["voice"]["file_id"]
                    else:
                        yield "text", item.get("text", "").strip()


def ask(events, question, options):
    """Show buttons and wait for a press on this question."""
    qid = str(next(ids))
    rows = [[{"text": o, "callback_data": f"{qid}:{o}"} for o in options]]
    api("sendMessage", chat_id=OWNER, text=question,
        reply_markup=requests.compat.json.dumps({"inline_keyboard": rows}))
    for kind, value in events:
        if value == "/cancel":
            raise Cancel
        if kind == "button" and value.startswith(qid + ":"):
            return value.split(":", 1)[1]
        say("Upar wale button dabao, ya /cancel bhejo.")


def voice_to_text(file_id):
    info = api("getFile", file_id=file_id)
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    audio = requests.get(f"https://api.telegram.org/file/bot{token}/{info['file_path']}",
                         timeout=60)
    audio.raise_for_status()
    return video.transcribe(audio.content)


def video_flow(events, topic):
    lang = ask(events, "Language?", ["Hinglish", "English", "Hindi"])
    use_flow = ask(events, "Kaise banau? Flow = AI insaan bolta hua (~40 Flow credits)",
                   ["Flow", "Slideshow"]) == "Flow"
    if ask(events, f"Video script banau?\nTopic: {topic} | {lang}", ["Haan", "Nahi"]) == "Nahi":
        raise Cancel
    while True:
        say("Script likh raha hoon...")
        script = (flow_video if use_flow else video).generate_script(topic, lang)
        say(video.preview(script))
        choice = ask(events, "Script pasand hai? Haan dabate hi video banega.",
                     ["Haan", "Dobara", "Cancel"])
        if choice == "Cancel":
            raise Cancel
        if choice == "Haan":
            break

    presenter = "Nahi" if use_flow else ask(
        events, "Presenter? (D-ID har video pe credits leta hai)", ["D-ID", "Cartoon", "Nahi"])
    folder = agent.new_post_dir()
    (folder / "content.md").write_text(video.preview(script), encoding="utf-8")
    if use_flow:
        path = flow_video.make_video(script, folder, progress=say)
    else:
        path = video.make_video(script, lang, folder, progress=say, presenter=presenter)
    api("sendVideo", chat_id=OWNER, files={"video": path.read_bytes()})

    target = ask(events, "Video kahan publish karu?",
                 ["Instagram", "Telegram", "Sirf save"])
    if target == "Sirf save":
        say(f"Save ho gaya: {path}")
        return
    say("Publish kar raha hoon...")
    if target == "Instagram":
        video.post_reel(path, script["caption"])
    else:
        video.post_telegram_video(path, script["caption"])
    say("Post ho gaya!")
    warning = agent.notify_whatsapp(f"{target} video - {topic}")
    if warning:
        say(warning)


def run_flow(events, topic):
    name = ask(events, f"Topic: {topic}\nKya banana hai?", ["Blog", "Instagram", "Telegram", "Video"])
    if name == "Video":
        video_flow(events, topic)
        return
    lang = ask(events, "Language?", ["Hinglish", "English", "Hindi"])
    name, style = next(v for v in agent.TYPES.values() if v[0].startswith(name))

    if ask(events, f"Plan: {name} | {topic} | {lang}\nGenerate karu?", ["Haan", "Nahi"]) == "Nahi":
        raise Cancel
    while True:
        say("Likh raha hoon...")
        text = agent.generate(topic, name, style, lang)
        if not text:
            raise RuntimeError("Khali response aaya")
        say(text)
        choice = ask(events, "Text pasand hai?", ["Haan", "Dobara", "Cancel"])
        if choice == "Cancel":
            raise Cancel
        if choice == "Haan":
            break

    folder = agent.new_post_dir()
    (folder / "content.md").write_text(text, encoding="utf-8")
    if name == "Blog":
        say("Blog save ho gaya.")
        return

    image = None
    if ask(events, "Image generate karu?", ["Haan", "Nahi"]) == "Haan":
        path = folder / "image.jpg"
        while True:
            say("Image bana raha hoon...")
            agent.generate_image(text, path)
            api("sendPhoto", chat_id=OWNER, files={"photo": path.read_bytes()})
            choice = ask(events, "Image pasand hai?", ["Haan", "Dobara", "Bina image", "Cancel"])
            if choice == "Cancel":
                raise Cancel
            if choice != "Dobara":
                image = path if choice == "Haan" else None
                break

    if name.startswith("Instagram") and not image:
        say("Instagram ke liye image zaroori hai. Post cancel.")
        return
    if ask(events, f"{name.split()[0]} par publish karu?", ["Publish", "Cancel"]) != "Publish":
        raise Cancel
    if name.startswith("Instagram"):
        agent.post_instagram(text, agent.upload_image(image))
    else:
        agent.post_telegram(text, image)
    say("Post ho gaya!")
    warning = agent.notify_whatsapp(f"{name} - {topic}")
    if warning:
        say(warning)


def main():
    events = updates()
    print(f"Bot chal raha hai: @{api('getMe')['username']}. Band karne ke liye Ctrl+C.", flush=True)
    for kind, value in events:
        if kind == "button" or not value:
            continue
        if kind == "text" and value.startswith("/"):
            say("Topic likho ya voice note bhejo. Rokne ke liye /cancel.")
            continue
        try:
            if kind == "voice":
                say("Sun raha hoon...")
                value = voice_to_text(value)
                if not value or ask(events, f"Topic: {value}\nSahi hai?", ["Haan", "Nahi"]) == "Nahi":
                    say("Dobara bolo ya likho.")
                    continue
            run_flow(events, value)
        except Cancel:
            say("Cancel kar diya. Naya topic bhejo.")
        except KeyError as e:
            say(f".env mein missing: {e}")
        except requests.RequestException as e:
            # exception text can contain tokens, so send only its type
            say(f"Network error: {type(e).__name__}")
        except (RuntimeError, groq.GroqError) as e:
            say(f"Error: {e}")


if __name__ == "__main__":
    main()