"""Console and optional Telegram notifications in plain Spanish."""

import json
import logging
import urllib.request
import urllib.error

logger = logging.getLogger("FXCloudNotifier")


class Notifier:
    def __init__(self, telegram_bot_token: str = "", telegram_chat_id: str = ""):
        self.bot_token = telegram_bot_token
        self.chat_id = telegram_chat_id

    def send(self, message: str) -> bool:
        logger.info(message)
        if not self.bot_token or not self.chat_id:
            return False

        url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
        payload = json.dumps({"chat_id": self.chat_id, "text": message}).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=8) as resp:
                return 200 <= resp.status < 300
        except urllib.error.URLError as exc:
            logger.warning("No se pudo enviar notificación a Telegram: %s", exc)
            return False
