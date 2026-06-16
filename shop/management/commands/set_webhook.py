import requests
from django.core.management.base import BaseCommand
from django.conf import settings

class Command(BaseCommand):
    help = 'Sets the Telegram bot webhook to direct updates to the Django application'

    def add_arguments(self, parser):
        parser.add_argument('domain', type=str, help='The domain name of your site (e.g., mydomain.pythonanywhere.com)')

    def handle(self, *args, **options):
        domain = options['domain'].strip()
        # Clean domain
        if domain.startswith('http://'):
            domain = domain.replace('http://', '')
        if domain.startswith('https://'):
            domain = domain.replace('https://', '')
        if domain.endswith('/'):
            domain = domain[:-1]

        token = getattr(settings, 'TELEGRAM_BOT_TOKEN', '')
        if not token:
            self.stderr.write(self.style.ERROR('TELEGRAM_BOT_TOKEN is not configured in settings.py.'))
            return

        webhook_url = f"https://{domain}/telegram-webhook/"
        url = f"https://api.telegram.org/bot{token}/setWebhook"
        payload = {
            "url": webhook_url
        }

        self.stdout.write(f"Connecting to Telegram API to set Webhook to: {webhook_url} ...")
        try:
            response = requests.post(url, json=payload, timeout=10)
            result = response.json()
            if response.status_code == 200 and result.get('ok'):
                self.stdout.write(self.style.SUCCESS(f"Successfully registered Webhook: {result.get('description')}"))
            else:
                self.stderr.write(self.style.ERROR(f"Failed to set Webhook: {result.get('description', 'Unknown error')}\nFull API Response: {result}"))
        except Exception as e:
            self.stderr.write(self.style.ERROR(f"An error occurred while calling Telegram API: {e}"))
