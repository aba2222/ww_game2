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
        main.identities_visible = True
        main.role_assignment_mode = "manual"
        main.role_counts = {"Wolf": 1, "WolfKing": 1, "Witch": 1, "Seer": 1, "Guard": 1, "Villager": 1}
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

    def test_admin_can_hide_all_player_identities(self):
        with TestClient(main.app) as client:
            response = client.post(
                "/admin/identity-visibility",
                headers={"X-Admin-Token": main.admin_token},
                json={"visible": False},
            )
            status = client.get(
                "/admin/status",
                headers={"X-Admin-Token": main.admin_token},
            )

        self.assertEqual(200, response.status_code)
        self.assertFalse(status.json()["identities_visible"])
        self.assertEqual("未知", status.json()["players"][0]["identity"])
        self.assertEqual([], status.json()["players"][0]["tags"])

    def test_random_role_assignment_hides_configuration_but_respects_identity_visibility(self):
        role_names = ["Villager"] * len(main.players)
        with TestClient(main.app) as client:
            configured = client.post(
                "/admin/roles",
                headers={"X-Admin-Token": main.admin_token},
                json={
                    "roles": role_names,
                    "assignment": "random",
                    "role_counts": main.role_counts,
                },
            )
            status = client.get(
                "/admin/status",
                headers={"X-Admin-Token": main.admin_token},
            )

        self.assertEqual(200, configured.status_code)
        self.assertEqual("random", status.json()["role_assignment_mode"])
        self.assertTrue(status.json()["role_config_hidden"])
        self.assertNotEqual("未知", status.json()["players"][0]["identity"])

    def test_manual_role_assignment_reveals_roles_when_identity_visibility_is_on(self):
        role_names = ["Wolf"] * len(main.players)
        with TestClient(main.app) as client:
            configured = client.post(
                "/admin/roles",
                headers={"X-Admin-Token": main.admin_token},
                json={"roles": role_names, "assignment": "manual", "role_counts": {
                    "Wolf": len(main.players),
                    "WolfKing": 0,
                    "Seer": 0,
                    "Guard": 0,
                    "Villager": 0,
                }},
            )
            status = client.get(
                "/admin/status",
                headers={"X-Admin-Token": main.admin_token},
            )

        self.assertEqual(200, configured.status_code)
        self.assertEqual("manual", status.json()["role_assignment_mode"])
        self.assertFalse(status.json()["role_config_hidden"])
        self.assertEqual("Wolf", status.json()["players"][0]["identity"])

    def test_witch_role_can_be_assigned(self):
        role_names = ["Witch", "Wolf", "WolfKing", "Seer", "Guard", "Villager"]
        role_counts = {
            "Wolf": 1,
            "WolfKing": 1,
            "Witch": 1,
            "Seer": 1,
            "Guard": 1,
            "Villager": 1,
        }
        with TestClient(main.app) as client:
            response = client.post(
                "/admin/roles",
                headers={"X-Admin-Token": main.admin_token},
                json={
                    "roles": role_names,
                    "assignment": "manual",
                    "role_counts": role_counts,
                },
            )
            status = client.get(
                "/admin/status",
                headers={"X-Admin-Token": main.admin_token},
            )

        self.assertEqual(200, response.status_code)
        witch = next(player for player in status.json()["players"] if player["identity"] == "Witch")
        self.assertIn("WITCH", witch["tags"])
        self.assertIn("GOD", witch["tags"])

    def test_random_role_assignment_does_not_require_hidden_role_selects(self):
        role_counts = {
            "Wolf": 1,
            "WolfKing": 1,
            "Seer": 1,
            "Guard": 1,
            "Villager": len(main.players) - 4,
        }
        with TestClient(main.app) as client:
            response = client.post(
                "/admin/roles",
                headers={"X-Admin-Token": main.admin_token},
                json={"roles": [], "assignment": "random", "role_counts": role_counts},
            )

        self.assertEqual(200, response.status_code)
        self.assertTrue(main.game_config_complete)

    def test_hidden_identity_saving_defaults_to_random_assignment(self):
        main.identities_visible = False
        role_counts = {
            "Wolf": 1,
            "WolfKing": 1,
            "Seer": 1,
            "Guard": 1,
            "Villager": len(main.players) - 4,
        }
        with TestClient(main.app) as client:
            response = client.post(
                "/admin/roles",
                headers={"X-Admin-Token": main.admin_token},
                json={"roles": [], "assignment": "manual", "role_counts": role_counts},
            )
            status = client.get(
                "/admin/status",
                headers={"X-Admin-Token": main.admin_token},
            )

        self.assertEqual(200, response.status_code)
        self.assertEqual("random", status.json()["role_assignment_mode"])
        self.assertTrue(status.json()["role_config_hidden"])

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

    def test_opening_lobby_requires_saved_role_configuration(self):
        main.game_config_complete = False
        main.lobby_open = False

        with TestClient(main.app) as client:
            response = client.post(
                "/admin/lobby",
                headers={"X-Admin-Token": main.admin_token},
                json={"open": True},
            )
            status = client.get(
                "/admin/status",
                headers={"X-Admin-Token": main.admin_token},
            )

        self.assertEqual(409, response.status_code)
        self.assertEqual("请先保存角色配置", response.json()["detail"])
        self.assertFalse(status.json()["lobby_open"])

    def test_start_endpoint_reports_started(self):
        with patch.object(main, "game_main", new_callable=AsyncMock) as game_main, \
             patch.object(main.asyncio, "sleep", new_callable=AsyncMock):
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
