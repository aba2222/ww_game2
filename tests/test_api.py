import asyncio
import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

import main


class ApiTests(unittest.TestCase):
    def setUp(self):
        main.game_start_event = asyncio.Event()

    def test_game_page_is_served(self):
        with TestClient(main.app) as client:
            response = client.get("/")

        self.assertEqual(200, response.status_code)
        self.assertIn("text/html", response.headers["content-type"])

    def test_start_endpoint_reports_started(self):
        with patch.object(main, "game_main", new_callable=AsyncMock) as game_main:
            with TestClient(main.app) as client:
                response = client.post("/start")

            game_main.assert_awaited_once_with(main.state)

        self.assertEqual(200, response.status_code)
        self.assertEqual({"status": "started"}, response.json())

    def test_websocket_rejects_invalid_player(self):
        with TestClient(main.app) as client:
            with self.assertRaises(WebSocketDisconnect) as raised:
                with client.websocket_connect("/ws/999?token=invalid") as websocket:
                    websocket.receive_json()

        self.assertEqual(1008, raised.exception.code)

    def test_websocket_accepts_valid_player_and_sends_snapshot(self):
        player = main.players[0]

        with TestClient(main.app) as client:
            with client.websocket_connect(
                f"/ws/{player.id}?token={player.token}"
            ) as websocket:
                snapshot = websocket.receive_json()

        self.assertEqual("sync", snapshot["type"])
        self.assertEqual(player.id, snapshot["player_id"])
        self.assertTrue(snapshot["players"][player.id]["alive"])


if __name__ == "__main__":
    unittest.main()
