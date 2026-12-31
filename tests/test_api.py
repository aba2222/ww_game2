import asyncio
import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

import main


class ApiTests(unittest.TestCase):
    def setUp(self):
        main.game_start_event = asyncio.Event()
        main.game_started = False
        main.game_config_complete = True
        main.admin_token = "test-admin-token"

    def test_game_page_is_served(self):
        with TestClient(main.app) as client:
            response = client.get("/")

        self.assertEqual(200, response.status_code)
        self.assertIn("text/html", response.headers["content-type"])

    def test_admin_pages_are_served_without_redirect(self):
        with TestClient(main.app) as client:
            root_response = client.get("/admin")
            slash_response = client.get("/admin/")

        self.assertEqual(200, root_response.status_code)
        self.assertEqual(200, slash_response.status_code)
        self.assertIn("管理员控制台", root_response.text)
        self.assertIn("管理员控制台", slash_response.text)

    def test_admin_password_setup_requires_at_least_six_characters(self):
        with patch.object(main, "admin_password_hash", None), \
             patch.object(main, "admin_password_salt", None), \
             patch.object(main, "admin_token", None):
            with TestClient(main.app) as client:
                bootstrap = client.get("/admin/bootstrap")
                invalid = client.post("/admin/password", json={"password": "123"})
                valid = client.post("/admin/password", json={"password": "123456"})

        self.assertFalse(bootstrap.json()["password_configured"])
        self.assertEqual(400, invalid.status_code)
        self.assertEqual(200, valid.status_code)
        self.assertTrue(valid.json()["token"])

    def test_start_endpoint_reports_started(self):
        with patch.object(main, "game_main", new_callable=AsyncMock) as game_main:
            with TestClient(main.app) as client:
                response = client.post("/start", headers={"X-Admin-Token": main.admin_token})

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
        main.game_started = True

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
