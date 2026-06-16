# SmartBook - PythonAnywhere Deploy Yo'li

## Loyiha tuzilishi
```
SmartBook/
├── config/          # Django settings, urls
├── shop/            # Asosiy app (views, models, urls)
├── templates/       # HTML templatelar
├── static/          # CSS, JS, rasmlar
├── media/           # Yuklangan rasmlar
├── bot.py           # Telegram bot (aiogram)
├── manage.py
├── requirements.txt
└── db.sqlite3       # Ma'lumotlar bazasi
```

---

## 1-QADAM: PythonAnywhere hisob yaratish
1. https://www.pythonanywhere.com/ ga kiring
2. **Boshqa bepul hisob** yarating (masalan: `SmartBoook`)
3. Email tasdiqlang

---

## 2-QADAM: Loyihani yuklash
1. Loyihani ZIP ga siqing (`.venv`, `.git`, `db.sqlite3` ni qo'shmang)
2. PythonAnywhere **Files** tab → **Upload a file** → ZIP ni yuklang
3. **Bash Console** oching va:

```bash
unzip SmartBook.zip -d ~/SmartBook
```

---

## 3-QADAM: Virtual muhit va kutubxonalar
```bash
mkvirtualenv --python=/usr/bin/python3.10 smartbook-env
pip install -r ~/SmartBook/requirements.txt
```

---

## 4-QADAM: Ma'lumotlar bazasi
```bash
cd ~/SmartBook
python manage.py makemigrations shop
python manage.py migrate
```

> **Eslatma:** `db.sqlite3` ni kompyuteringizdan yuklab, PythonAnywhere ga ko'chirishingiz ham mumkin. Shunda barcha mahsulotlar, bannerlar va buyurtmalar saqlanadi.

---

## 5-QADAM: Web App sozlash
1. **Web** tab → **Add a new web app**
2. **Manual Configuration** tanlang (Django emas!)
3. **Python 3.10** tanlang
4. **Virtualenv** path:
   ```
   /home/SmartBoook/.virtualenvs/smartbook-env
   ```
5. **WSGI configuration file** ni oching, ichini tozalab shu kodni yozing:

```python
import os
import sys

path = '/home/SmartBoook/SmartBook'
if path not in sys.path:
    sys.path.append(path)

os.environ['DJANGO_SETTINGS_MODULE'] = 'config.settings'

from django.core.wsgi import get_wsgi_application
application = get_wsgi_application()
```

> **Diqqat:** `SmartBoook` o'rniga o'z usernameingizni yozing!

---

## 6-QADAM: Static va Media fayllar
**Web** tab → **Static files** bo'limiga qo'shing:

| URL mapping | Directory |
|---|---|
| `/static/` | `/home/SmartBoook/SmartBook/staticfiles/` |
| `/media/` | `/home/SmartBoook/SmartBook/media/` |

Keyin console da:
```bash
cd ~/SmartBook
python manage.py collectstatic --noinput
```

---

## 7-QADAM: Django settings sozlash
`config/settings.py` da `ALLOWED_HOSTS` ni yangilang:

```python
ALLOWED_HOSTS = ['SmartBoook.pythonanywhere.com']
```

---

## 8-QADAM: Web App ni ishga tushirish
**Web** tab → **Reload** tugmasini bosing.

Sayt ishlashi kerak: `https://SmartBoook.pythonanywhere.com`

---

## 9-QADAM: Telegram Bot (2 usul)

### Usul 1: Polling (Osonroq)
**Tasks** tab → **Add new task**:

| Field | Value |
|---|---|
| Schedule | `Daily` |
| Command | `/home/SmartBoook/.virtualenvs/smartbook-env/bin/python /home/SmartBoook/SmartBook/bot.py` |

> **Eslatma:** PythonAnywhere bepul hisobda `always-on task` yo'q. Faqat **Tasks** (cron) orqali ishlaydi.

### Usul 2: Webhook
Console da:
```bash
cd ~/SmartBook
python manage.py set_webhook SmartBoook.pythonanywhere.com
```

---

## 10-QADAM: Telegram Bot Token yangilash
Agar bot token o'zgargan bo'lsa, `config/settings.py` da yangilang:

```python
TELEGRAM_BOT_TOKEN = 'YANGI_TOKEN'
```

Keyin **Web** tab → **Reload**

---

## Xatoliklarni tuzatish

| Muammo | Yechim |
|---|---|
| 500 xato | WSGI faylini tekshiring |
| Static topilmadi | `collectstatic` ishga tushing |
| Bot ishlamayapti | Token tekshiring, task ni qayta ishga tushing |
| Media rasm ko'rinmayapti | Static files mapping to'g'ri ekanligini tekshiring |
| CSRF xato | `ALLOWED_HOSTS` ga domain qo'shing |

---

## Server URL
```
https://SmartBoook.pythonanywhere.com
```
