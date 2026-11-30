import json
import logging
import threading
import time
import websocket
from typing import Dict, List, Optional, Callable

logger = logging.getLogger(__name__)

# Enable low-level websocket trace if needed
# websocket.enableTrace(True)

class LogStreamManager:
    def __init__(self, ws_url: str, api_token: str):
        self.ws_url = ws_url
        self.api_token = api_token
        self.ws: Optional[websocket.WebSocketApp] = None
        self.is_connected = False
        self.reconnect_delay = 5.0
        self.subscriptions: Dict[str, Dict] = {}
        self.callbacks: Dict[str, List[Callable]] = {}
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def start(self):
        if not self.ws_url:
            logger.warning("No CRCON WebSocket URL provided, log stream will not start.")
            return

        token_hint = self.api_token[:4] + "..." if self.api_token else "MISSING"
        logger.info(f"Starting log stream (Token: {token_hint}, URL: {self.ws_url})")
        self._thread = threading.Thread(target=self._run_forever, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop_event.set()
        if self.ws:
            self.ws.close()
        if self._thread:
            self._thread.join(timeout=2)

    def subscribe(self, action: str, callback: Callable):
        if action not in self.subscriptions:
            self.subscriptions[action] = {"last_seen_id": None}
            logger.info(f"Subscribed to {action}")
        
        if action not in self.callbacks:
            self.callbacks[action] = []
        self.callbacks[action].append(callback)

        if self.is_connected:
            self._send_filter_criteria()

    def _send_filter_criteria(self):
        if self.is_connected and self.ws:
            actions = list(self.subscriptions.keys())
            filter_criteria = {
                "last_seen_id": None,
                "actions": actions,
            }
            try:
                self.ws.send(json.dumps(filter_criteria))
                logger.debug(f"Sent filter criteria: {filter_criteria}")
            except Exception as e:
                logger.error(f"Failed to send filter criteria: {e}")

    def _run_forever(self):
        while not self._stop_event.is_set():
            try:
                logger.info(f"Attempting to connect to CRCON WebSocket: {self.ws_url}")
                headers = {"Authorization": f"Bearer {self.api_token}"}
                self.ws = websocket.WebSocketApp(
                    self.ws_url,
                    header=headers,
                    on_open=self._on_open,
                    on_message=self._on_message,
                    on_error=self._on_error,
                    on_close=self._on_close
                )
                self.ws.run_forever()
            except Exception as e:
                logger.error(f"WebSocket run_forever error: {e}")
            
            if not self._stop_event.is_set():
                time.sleep(self.reconnect_delay)

    def _on_open(self, ws):
        logger.info("Connected to CRCON WebSocket log stream.")
        self.is_connected = True
        self._send_filter_criteria()

    def _on_message(self, ws, message):
        if isinstance(message, bytes):
            try:
                message = message.decode('utf-8')
            except Exception as e:
                logger.error(f"Failed to decode bytes message: {e}")
                return

        try:
            data = json.loads(message)
            logs = data.get("logs", [])
            if logs:
                for entry in logs:
                    log_data = entry.get("log", {})
                    log_id = entry.get("id")
                    action = log_data.get("action", "").upper().strip()
                    
                    if "[" in action:
                        action = action.split("[")[0].strip()

                    sub = self.subscriptions.get(action)
                    if sub:
                        last_seen_id = sub.get("last_seen_id")
                        # Basic ID comparison if numerical, otherwise just process
                        if last_seen_id is None or str(log_id) > str(last_seen_id):
                            sub["last_seen_id"] = log_id
                            for callback in self.callbacks.get(action, []):
                                try:
                                    callback(log_data)
                                except Exception as e:
                                    logger.error(f"Error in log callback: {e}")
            elif data.get("error"):
                logger.error(f"CRCON Log Stream Error: {data['error']}")
        except Exception as e:
            logger.error(f"Failed to process log message: {e}")

    def _on_error(self, ws, error):
        logger.error(f"WebSocket error: {error}")

    def _on_close(self, ws, close_status_code, close_msg):
        logger.info(f"WebSocket connection closed: {close_status_code} - {close_msg}")
        self.is_connected = False
