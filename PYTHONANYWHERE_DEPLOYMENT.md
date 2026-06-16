# SmartBook - PythonAnywhere Deployment Guide

This guide provides step-by-step instructions to deploy the **SmartBook** project on PythonAnywhere.

---

## Step 1: Upload the Project files
1. Compress your `SmartBook` directory (excluding `.venv`, `.git`, or `db.sqlite3` to keep it lightweight).
2. Log in to your PythonAnywhere account.
3. Go to the **Files** tab and upload the ZIP file.
4. Open a **Bash Console** on PythonAnywhere and unzip it:
   ```bash
   unzip SmartBook.zip -d ~/SmartBook
   ```

---

## Step 2: Create a Virtual Environment and Install Dependencies
In the PythonAnywhere Bash Console, run:
```bash
mkvirtualenv --python=/usr/bin/python3.10 smartbook-env
pip install -r ~/SmartBook/requirements.txt
```

---

## Step 3: Run Database Migrations
Create a superuser account for the administration panel and generate the database:
```bash
cd ~/SmartBook
python manage.py makemigrations shop
python manage.py migrate
python manage.py createsuperuser
```
*(Enter your desired admin username, email, and password)*

---

## Step 4: Configure the Web App
1. Go to the **Web** tab on the PythonAnywhere Dashboard and click **Add a new web app**.
2. Select **Manual Configuration** (do NOT choose Django, manual is cleaner and lets you specify the virtualenv path).
3. Select **Python 3.10** (matching the env version).
4. Under the **Virtualenv** section, set the path to:
   ```
   /home/YOUR_USERNAME/.virtualenvs/smartbook-env
   ```
5. Under the **Code** section:
   - Source code path: `/home/YOUR_USERNAME/SmartBook`
   - Working directory: `/home/YOUR_USERNAME/SmartBook`
6. Edit the **WSGI configuration file** (click the link under the WSGI section) and replace its contents with the following:
   ```python
   import os
   import sys

   # Add project path to PYTHONPATH
   path = '/home/YOUR_USERNAME/SmartBook'
   if path not in sys.path:
       sys.path.append(path)

   os.environ['DJANGO_SETTINGS_MODULE'] = 'config.settings'

   # Setup Django
   from django.core.wsgi import get_wsgi_application
   application = get_wsgi_application()
   ```
   *(Be sure to replace `YOUR_USERNAME` with your actual PythonAnywhere username!)*

---

## Step 5: Configure Static and Media Files
To ensure PythonAnywhere serves CSS, JS, and product image uploads correctly, go to the **Web** tab, scroll to the **Static files** section, and add these mappings:

| URL | Path |
|---|---|
| `/static/` | `/home/YOUR_USERNAME/SmartBook/staticfiles/` |
| `/media/` | `/home/YOUR_USERNAME/SmartBook/media/` |

After configuring this, run static gathering inside the console:
```bash
python manage.py collectstatic --noinput
```

---

## Step 6: Configure Environment Variables
You can configure your Telegram Bot credentials directly inside `/home/YOUR_USERNAME/SmartBook/config/settings.py` or set them as environment variables in PythonAnywhere's dashboard.

Required variables:
- `TELEGRAM_BOT_TOKEN`: The token you received from `@BotFather`.
- `ADMIN_TELEGRAM_ID`: Your personal Telegram ID where new orders should be sent.

---

## Step 7: Register Telegram Bot Webhook
Once your site is live (e.g., `https://yourusername.pythonanywhere.com`), run the following command in your Bash Console to link your Telegram Bot directly to your Django application:
```bash
python manage.py set_webhook yourusername.pythonanywhere.com
```

Click **Reload Web App** in the PythonAnywhere Web tab. Your system is now 100% configured, secure, and ready!
