import logging

import httpx
from asgiref.sync import async_to_sync
from celery import Celery
from fastapi_mail import ConnectionConfig, FastMail, MessageSchema, MessageType
from pydantic import NameEmail

from app.config import db_settings, notification_settings
from app.utils import TEMPLATE_DIR

logger = logging.getLogger(__name__)

# Mailtrap's test plan rejects bursts of mail
MAIL_RATE_LIMIT = "6/m"

fast_mail = FastMail(
    ConnectionConfig(
        **notification_settings.model_dump(exclude={"TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"}),
        TEMPLATE_FOLDER=TEMPLATE_DIR,
    )
)

send_message = async_to_sync(fast_mail.send_message)

app = Celery("api_tasks", broker=db_settings.REDIS_URL(9), backend=db_settings.REDIS_URL(9))


@app.task(rate_limit=MAIL_RATE_LIMIT)
def send_email_with_template(recipients: list[str], subject: str, context: dict, template_name: str):
    send_message(
        MessageSchema(
            recipients=[NameEmail(name=e.split("@")[0], email=e) for e in recipients],
            subject=subject,
            template_body=context,
            subtype=MessageType.html,
        ),
        template_name=template_name,
    )
    # template name is enough, no need to put customer emails in the logs
    logger.info("Sent %s", template_name)


@app.task
def send_telegram(text: str):
    url = f"https://api.telegram.org/bot{notification_settings.TELEGRAM_BOT_TOKEN}/sendMessage"
    response = httpx.post(
        url,
        json={"chat_id": notification_settings.TELEGRAM_CHAT_ID, "text": text},
        timeout=10,
    )
    if response.is_error:
        # don't log the URL, it contains the bot token
        logger.error("Telegram failed: %s %s", response.status_code, response.text)
    else:
        logger.info("Telegram message sent")
