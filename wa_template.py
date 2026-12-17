"""Create the post_done template in the right WhatsApp account and show status.

Run: python wa_template.py
"""
import os

import requests
from dotenv import load_dotenv

load_dotenv(override=True)

WABA_ID = "1684268263075826"
url = f"https://graph.facebook.com/v26.0/{WABA_ID}/message_templates"
headers = {"Authorization": f"Bearer {os.environ['WA_TOKEN']}"}


def list_templates():
    result = requests.get(url, headers=headers, timeout=30,
                          params={"fields": "name,language,status"}).json()
    if "error" in result:
        raise SystemExit(result["error"].get("message"))
    return result["data"]


if not any(t["name"] == "post_done" for t in list_templates()):
    created = requests.post(url, headers=headers, timeout=30, json={
        "name": "post_done",
        "language": "en",
        "category": "UTILITY",
        "components": [{
            "type": "BODY",
            "text": "Post done: {{1}}. Auto post agent se bheja gaya.",
            "example": {"body_text": [["Instagram post - data science"]]},
        }],
    }).json()
    print("Create:", created)

for t in list_templates():
    print(t["name"], t["language"], t["status"])
