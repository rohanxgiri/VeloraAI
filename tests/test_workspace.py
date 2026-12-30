import unittest

from test_api import ApiHarness


class WorkspaceTests(ApiHarness, unittest.TestCase):
    def create_client(self, name="Synthetic client", principal=None):
        return self.api.post("/workspace/clients", headers=self.ca, json={
            "display_name": name, "principal_id": principal,
        }).raise_for_status().json()

    def test_directory_case_isolation_and_legacy_discovery(self):
        legacy = self.path()
        client = self.create_client()
        self.assertEqual(client["access"], "CA_ONLY")
        case = self.path(client_id=client["id"])
        self.assertEqual(self.api.get(case, headers=self.client).status_code, 404)
        self.assertEqual(self.api.get(f"/workspace{case}", headers=self.other_ca).status_code, 404)
        self.assertEqual(self.api.get(f"/workspace{case}", headers=self.client).status_code, 403)
        self.assertEqual(self.api.get("/workspace/session").status_code, 401)
        self.assertEqual(self.api.get("/workspace/session", headers=self.client).status_code, 403)
        unauthorized = self.api.post("/cases", headers=self.other_ca, json={
            "client_id": client["id"], "target_form": "ITR-1",
        })
        self.assertEqual(unauthorized.status_code, 422)
        self.assertEqual(self.api.get(f"/workspace/clients/{client['id']}", headers=self.other_ca).status_code, 404)
        self.assertEqual(self.api.get("/workspace/counts", headers=self.other_ca).json(), {"clients": 0, "cases": 0})
        directory = self.api.get("/workspace/clients", headers=self.ca).raise_for_status().json()["items"]
        self.assertEqual({entry["id"] for entry in directory}, {client["id"], "client-demo"})
        linked = self.create_client("Named legacy client", "client-demo")
        self.assertEqual(linked["case_count"], 1)
        self.assertEqual(self.api.get(legacy, headers=self.client).status_code, 200)
        self.assertEqual(self.api.get("/workspace/counts", headers=self.ca).json(), {"clients": 2, "cases": 2})
        activity = self.api.get("/workspace/activity", headers=self.ca, params={"client_id": client["id"]}).json()
        self.assertEqual({item["case_id"] for item in activity["items"]}, {case.rsplit("/", 1)[-1]})
        self.assertEqual(self.api.get("/workspace/activity", headers=self.other_ca,
                                      params={"client_id": client["id"]}).json()["items"], [])
        self.assertEqual(self.api.post("/workspace/clients/search?has_cases=true", headers=self.ca,
                                       json={"name_or_reference": "NAMED"})
                         .json()["items"][0]["display_name"], "Named legacy client")
        self.assertEqual(self.api.post("/workspace/clients/search", headers=self.ca,
                                       json={"name_or_reference": "%"}).json()["items"], [])

    def test_workspace_profile_conflicts_and_sanitized_views(self):
        case = self.path(taxpayer_pan="ZZZPZ9999Z")
        url = f"/workspace{case}"
        result = self.api.get(url, headers=self.ca).raise_for_status()
        self.assertEqual(result.headers["cache-control"], "private, no-store")
        detail = result.json()
        self.assertEqual(detail["stage"], "COLLECT_DOCUMENTS")
        self.assertNotIn("taxpayer_pan", detail["profile"])
        saved = self.api.patch(url + "/profile", headers=self.ca, json={
            "expected_revision": detail["profile_revision"], "salary": False,
        }).raise_for_status().json()
        self.assertEqual(saved["profile_revision"], 2)
        self.assertIs(saved["profile"]["salary"], False)
        self.assertEqual(self.api.patch(url + "/profile", headers=self.ca, json={
            "expected_revision": 1, "salary": True,
        }).status_code, 409)
        result = self.api.patch(url + "/profile", headers=self.ca, json={
            "expected_revision": 2, "taxpayer_pan": "ZZZPZ9999Z",
        })
        self.assertEqual(result.status_code, 422)
        self.assertNotIn("ZZZPZ9999Z", result.text)
        audit = self.api.get("/workspace/activity", headers=self.ca).raise_for_status()
        self.assertTrue(any(item["event"] == "PROFILE_UPDATED" for item in audit.json()["items"]))
        self.assertNotIn("ZZZPZ9999Z", audit.text)
        self.assertNotIn("actor_id", audit.text)
        self.assertEqual(self.api.get("/workspace/activity", headers=self.other_ca).json()["items"], [])

    def test_activity_is_paginated_and_notification_acknowledgment_is_scoped(self):
        case = self.path()
        query = "/workspace/activity?kind=NOTIFICATIONS&limit=1"
        page = self.api.get(query, headers=self.ca).raise_for_status().json()
        self.assertEqual(page["next_offset"], 1)
        notification = page["items"][0]
        url = f"{case}/notifications/{notification['id']}/acknowledge"
        self.assertEqual(self.api.post(url, headers=self.client).status_code, 404)
        self.assertEqual(self.api.post(url, headers=self.other_ca).status_code, 404)
        self.api.post(url, headers=self.ca).raise_for_status()
        active = self.api.get("/workspace/activity?kind=NOTIFICATIONS", headers=self.ca).json()["items"]
        self.assertTrue(next(item for item in active if item["id"] == notification["id"])["acknowledged"])
