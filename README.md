# Auto Post Agent

Telegram se chalne wala agent: topic bhejo, AI text aur image banata hai, har step pe aapka approval leta hai, phir Instagram ya Telegram channel pe post karta hai.

## 1. Architecture

```
          Aap (Telegram private chat)
                    |  topic + button approvals
                    v
            telegram_bot.py          (control + approval)
                    |
                    v
            content_agent.py         (saara asli kaam)
        /        |            \                  \
     Groq    Cloudflare     Cloudinary        Publish
    (text)   FLUX.1 schnell  (image ka         - Instagram Graph API
              (image)        public URL,       - Telegram Bot API
                             sirf Instagram)   - WhatsApp (sirf "post done")
                    |
                    v
          output/<date_time>/  (content.md, image.jpg)
```

| Service | Kaam | Model / API |
|---|---|---|
| Groq | Post text aur image prompt | `openai/gpt-oss-120b` |
| Cloudflare Workers AI | Image | `@cf/black-forest-labs/flux-1-schnell` |
| Cloudinary | Image ko public URL dena | Unsigned upload |
| Instagram | Post publish | Graph API `v26.0` |
| Telegram | Approval aur channel post | Bot API |
| WhatsApp | Notification | Cloud API template |

## 2. Workflow

```
Topic
  -> Type chuno: Blog / Instagram / Telegram
  -> Language chuno: Hinglish / English / Hindi
  -> "Generate karu?" ------------ Nahi -> Cancel
  -> Groq text likhta hai
  -> "Text pasand hai?" ---------- Dobara -> naya text
  -> content.md save
  -> Blog hai? ------------------- Haan -> khatam (publish nahi hota)
  -> "Image generate karu?"
       -> Groq image prompt -> FLUX image
       -> "Image pasand hai?" ---- Dobara -> nayi image
                                   Bina image (sirf Telegram post)
  -> "Publish karu?" ------------- Cancel -> ruk jata hai
       Instagram: Cloudinary upload -> container -> status check -> publish
       Telegram : channel pe message / photo
  -> "Post ho gaya!" + WhatsApp notification (agar set hai)
```

Publish se pehle hamesha approval hota hai.

## 3. Files

```
auto_post_python/
  content_agent.py   # generate, image, post, notify + terminal mode
  telegram_bot.py    # Telegram se control
  .env               # secret keys (share mat karo)
  .gitignore
  output/            # har post ka folder
```

## 4. Functions

### content_agent.py

| Function | Kya karta hai |
|---|---|
| `yes(question)` | Terminal mein y/n approval |
| `new_post_dir()` | `output/<date_time>/` folder banata hai |
| `generate(topic, name, style, lang)` | Groq se text likhwata hai |
| `generate_image(post, path)` | Post se image prompt banata hai, FLUX se image bana kar save karta hai |
| `upload_image(path)` | Image Cloudinary pe upload, public URL wapas |
| `make_image(text, folder)` | Terminal mode: image banao, dikhao, approval lo |
| `post_telegram(text, image)` | Channel pe post (lamba text tukdon mein) |
| `ig_call(method, path, ...)` | Instagram API request aur error handling |
| `post_instagram(text, image_url)` | Container banao, ready hone ka wait, publish |
| `notify_whatsapp(detail)` | `post_done` template bhejta hai; fail ho to warning, post par asar nahi |
| `main()` | Terminal mode ka poora flow |

`TYPES` mein har post type ka style likha hai. Style badalna ho to wahin badlo.

### telegram_bot.py

| Function | Kya karta hai |
|---|---|
| `api(method, ...)` | Telegram Bot API call |
| `say(text)` | Aapko message bhejta hai |
| `updates()` | Long polling; sirf `TELEGRAM_OWNER_ID` ke private messages leta hai |
| `ask(events, question, options)` | Buttons dikhata hai aur jawab ka wait karta hai; purane buttons ignore |
| `run_flow(events, topic)` | Ek topic ka poora approval flow |
| `main()` | Bot start karta hai aur topics sunta hai |
| `Cancel` | `/cancel` ya Cancel button pe flow rokta hai |

## 5. Setup

```powershell
pip install groq requests python-dotenv
```

`.env` file:

```
# Text
GROQ_API_KEY=

# Image
CF_ACCOUNT_ID=
CF_API_TOKEN=

# Telegram
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=          # channel ID, jahan post hoga
TELEGRAM_OWNER_ID=         # aapki ID, jo approve karega

# Instagram
IG_USER_ID=
IG_ACCESS_TOKEN=
CLOUDINARY_CLOUD_NAME=
CLOUDINARY_UPLOAD_PRESET=

# WhatsApp (optional)
WA_TOKEN=
WA_PHONE_NUMBER_ID=
WA_TO=                     # 91XXXXXXXXXX
WA_TEMPLATE=post_done
WA_LANG=en
```

`.gitignore`:

```
.env
output/
```

## 6. Chalana

```powershell
python telegram_bot.py      # Telegram se control
python content_agent.py     # ya terminal se
```

Bot ko topic bhejo. `/cancel` se flow rukta hai. `Ctrl+C` se bot band hota hai.

## 7. Common errors

| Error | Fix |
|---|---|
| `.env mein missing: 'X'` | `.env` mein `X` add karo, bot restart karo |
| Telegram `chat not found` | `TELEGRAM_CHAT_ID` mein sahi channel ID, bot channel ka admin |
| Bot reply nahi karta | Script chal rahi ho, `TELEGRAM_OWNER_ID` sahi ho |
| Instagram token error | Token check karo; Unified Login token `graph.facebook.com` pe chalta hai |
| WhatsApp notification fail | Template Approved ho, token expire na hua ho (temporary token jaldi expire hota hai) |

## 8. Limitations

- Bot tabhi chalta hai jab computer on ho aur script chal rahi ho.
- Ek time pe ek hi post ka flow.
- Restart karne pe adhoora flow yaad nahi rehta.
- Scheduling abhi nahi hai.
- AI ka text post karne se pehle facts khud check karo.