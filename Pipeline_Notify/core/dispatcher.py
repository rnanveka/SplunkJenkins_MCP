"""Webex message dispatcher."""

import os
import logging
import time
from typing import Dict, Any, List, Optional

import requests

# Configure logger
logger = logging.getLogger('dispatcher')


class WebexDispatcher:
    """Handles sending messages to Webex rooms and people."""

    def __init__(self, token: str):
        """
        Initialize dispatcher with Webex token.

        Args:
            token: Webex bot access token
        """
        self.token = token
        self.base_url = "https://webexapis.com/v1/messages"
        self.headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json"
        }

    def _post_with_retries(self, payload: Dict[str, Any], target_label: str, max_retries: int = 2, backoff_seconds: float = 1.0) -> bool:
        """Send a payload to Webex with limited retry on transient failures.

        Retries are attempted for 5xx responses and network exceptions; 4xx are treated as permanent.
        """
        attempt = 0
        while True:
            attempt += 1
            try:
                response = requests.post(
                    self.base_url,
                    headers=self.headers,
                    json=payload,
                    timeout=10
                )
                status = response.status_code

                # Success (Webex typically returns 200)
                if status == 200:
                    logger.info(f"Sent to {target_label} (attempt {attempt})")
                    return True

                # Retry only on 5xx
                if 500 <= status < 600 and attempt <= max_retries:
                    logger.warning(
                        f"Transient HTTP {status} sending to {target_label}; retrying in {backoff_seconds}s (attempt {attempt}/{max_retries})"
                    )
                    time.sleep(backoff_seconds)
                    backoff_seconds *= 2
                    continue
                else:
                    logger.error(
                        f"Failed to send to {target_label}: HTTP {status} - {response.text} (attempt {attempt})"
                    )
                    return False
            except requests.RequestException as e:
                if attempt <= max_retries:
                    logger.warning(
                        f"Network exception sending to {target_label}: {e}; retrying in {backoff_seconds}s (attempt {attempt}/{max_retries})"
                    )
                    time.sleep(backoff_seconds)
                    backoff_seconds *= 2
                    continue
                logger.error(f"Permanent failure sending to {target_label}: {e} (attempt {attempt})")
                return False

    def send_to_room(self, room_id: str, markdown: str, room_name: str = None, max_retries: int = 2) -> bool:
        """
        Send markdown message to a Webex room.

        Args:
            room_id: Webex room ID
            markdown: Markdown-formatted message
            room_name: Optional room name for logging

        Returns:
            True if successful, False otherwise
        """
        payload = {"roomId": room_id, "markdown": markdown}
        label = f"room {room_name or room_id}"
        return self._post_with_retries(payload, label, max_retries=max_retries)

    def send_to_person(self, email: str, markdown: str, person_name: str = None, max_retries: int = 2) -> bool:
        """
        Send markdown message to a Webex user by email.

        Args:
            email: User's email address
            markdown: Markdown-formatted message
            person_name: Optional person name for logging

        Returns:
            True if successful, False otherwise
        """
        payload = {"toPersonEmail": email, "markdown": markdown}
        label = f"person {person_name or email}"
        return self._post_with_retries(payload, label, max_retries=max_retries)

    def dispatch(self, markdown: str, channels_config: Dict[str, Any]) -> Dict[str, Any]:
        """
        Dispatch markdown message to all configured channels.

        Args:
            markdown: Formatted message
            channels_config: Configuration from channels.yml

        Returns:
            Dictionary with success/failure counts
        """
        results = {
            "rooms_sent": 0,
            "rooms_failed": 0,
            "people_sent": 0,
            "people_failed": 0
        }

        webex_config = channels_config.get('webex', {})

        # Send to rooms
        for room in webex_config.get('rooms', []):
            if not room.get('enabled', True):
                logger.info(f"Skipping disabled room {room.get('name')}")
                continue
            room_id = room.get('roomId')
            room_name = room.get('name')

            if not room_id or room_id == 'REPLACE_WITH_ACTUAL_ROOM_ID':
                logger.warning(f"Skipping room {room_name}: invalid or placeholder roomId")
                continue

            if self.send_to_room(room_id, markdown, room_name):
                results['rooms_sent'] += 1
            else:
                results['rooms_failed'] += 1

        # Send to people
        for person in webex_config.get('people', []):
            if not person.get('enabled', True):
                logger.info(f"Skipping disabled person {person.get('name')}")
                continue
            email = person.get('email')
            person_name = person.get('name')

            if not email or '@example.com' in email:
                logger.warning(f"Skipping person {person_name}: invalid or placeholder email")
                continue

            if self.send_to_person(email, markdown, person_name):
                results['people_sent'] += 1
            else:
                results['people_failed'] += 1

        return results


def create_dispatcher() -> WebexDispatcher:
    """
    Create dispatcher instance from environment variable.

    Returns:
        WebexDispatcher instance

    Raises:
        ValueError: If WEBEX_TOKEN is not set
    """
    token = os.getenv('WEBEX_TOKEN')
    if not token or token == 'YOUR_WEBEX_BOT_TOKEN_HERE':
        raise ValueError(
            "WEBEX_TOKEN environment variable not set. "
            "Please set it in .env file or environment."
        )

    return WebexDispatcher(token)
