# app/services/notification.py
import logging

from fastapi import BackgroundTasks
from fastapi_mail import ConnectionConfig, FastMail, MessageSchema, MessageType
from httpx import AsyncClient
from pydantic import EmailStr, NameEmail

from app.config import notification_settings
from app.utils import TEMPLATE_DIR

logger = logging.getLogger(__name__)


def _to_recipients(emails: list[EmailStr]) -> list[NameEmail]:
    return [NameEmail(name=email.split("@")[0], email=email) for email in emails]


class NotificationService:
    def __init__(self, tasks: BackgroundTasks):
        self.tasks = tasks
        self.fastmail = FastMail(
            ConnectionConfig(
                **notification_settings.model_dump(
                    exclude={"TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"}
                ),
                TEMPLATE_FOLDER=TEMPLATE_DIR,
            )
        )

    async def send_email(self, recipients: list[EmailStr], subject: str, body: str):
        self.tasks.add_task(
            self.fastmail.send_message,
            message=MessageSchema(
                recipients=_to_recipients(recipients),
                subject=subject,
                body=body,
                subtype=MessageType.plain,
            ),
        )