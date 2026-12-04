import json
import logging
from urllib import error, request

from django.conf import settings

logger = logging.getLogger('django')


def admin_chat_ids():
    raw = getattr(settings, 'TELEGRAM_ADMIN_CHAT_ID', '') or ''
    ids = []
    for part in str(raw).replace(';', ',').split(','):
        chat_id = part.strip()
        if chat_id and chat_id not in ids:
            ids.append(chat_id)
    return ids


def send_telegram_message(chat_id, text):
    token = getattr(settings, 'TELEGRAM_BOT_TOKEN', None)
    if not token or not chat_id or not text:
        return False

    payload = json.dumps({
        'chat_id': chat_id,
        'text': text[:4000],
        'disable_web_page_preview': True,
    }).encode('utf-8')
    url = f'https://api.telegram.org/bot{token}/sendMessage'
    req = request.Request(url, data=payload, headers={'Content-Type': 'application/json'})
    try:
        with request.urlopen(req, timeout=15) as response:
            return 200 <= getattr(response, 'status', 200) < 300
    except error.HTTPError as exc:
        logger.exception('Telegram send failed for chat %s: HTTP %s', chat_id, exc.code)
        return False
    except Exception:
        logger.exception('Telegram send failed for chat %s', chat_id)
        return False


def notify_admins(text):
    chats = admin_chat_ids()
    if not chats:
        logger.warning('TELEGRAM_ADMIN_CHAT_ID is not set; skipping admin Telegram alert.')
        return 0
    if not getattr(settings, 'TELEGRAM_BOT_TOKEN', None):
        logger.warning('TELEGRAM_BOT_TOKEN is not set; skipping admin Telegram alert.')
        return 0

    sent = 0
    for chat_id in chats:
        if send_telegram_message(chat_id, text):
            sent += 1
    return sent
