"""Who may register, see and change what — over the real API and MySQL.

Opt-in like the other database tests: ``FAYSAL_RUN_DB_INTEGRATION=1``. Creates
uniquely named rows and removes them afterwards.
"""
from __future__ import annotations

import asyncio
import os
import shutil
import tempfile
import unittest
import uuid
from io import BytesIO
from unittest.mock import patch

from docx import Document as DocxDocument
from fastapi.testclient import TestClient
from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.config import get_settings
from app.db.models.ai_analysis import AIAnalysis
from app.db.models.case import Case
from app.db.models.document import Document
from app.db.models.user import User
from app.main import app

PASSWORD = "integration-password-123"


def _docx(text: str) -> bytes:
    document = DocxDocument()
    document.add_paragraph(text)
    document.add_table(rows=1, cols=2).rows[0].cells[1].text = "Jadvaldagi summa 700 so'm"
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


@unittest.skipUnless(
    os.getenv("FAYSAL_RUN_DB_INTEGRATION") == "1", "set FAYSAL_RUN_DB_INTEGRATION=1"
)
class AccessRulesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.storage_root = tempfile.mkdtemp(prefix="faysal-access-")
        cls.environ = patch.dict(
            os.environ,
            {"STORAGE_ROOT": cls.storage_root, "ALLOW_JUDGE_REGISTRATION": "true"},
        )
        cls.environ.start()
        get_settings.cache_clear()
        cls.client = TestClient(app)
        cls.client.__enter__()
        cls.user_ids: list[str] = []
        cls.assistant, _ = cls._register("assistant")
        cls.judge, cls.judge_id = cls._register("judge")
        cls.other_judge, _ = cls._register("judge")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.client.__exit__(None, None, None)
        asyncio.run(cls._cleanup())
        cls.environ.stop()
        get_settings.cache_clear()
        shutil.rmtree(cls.storage_root, ignore_errors=True)

    @classmethod
    async def _cleanup(cls) -> None:
        engine = create_async_engine(get_settings().database_url)
        async with AsyncSession(engine) as session:
            cases = select(Case.id).where(Case.assistant_id.in_(cls.user_ids))
            case_ids = list((await session.execute(cases)).scalars())
            await session.execute(
                delete(AIAnalysis).where(AIAnalysis.requested_by_id.in_(cls.user_ids))
            )
            await session.execute(
                delete(Document).where(
                    or_(Document.uploader_id.in_(cls.user_ids), Document.case_id.in_(case_ids))
                )
            )
            await session.execute(delete(Case).where(Case.id.in_(case_ids)))
            await session.execute(delete(User).where(User.id.in_(cls.user_ids)))
            await session.commit()
        await engine.dispose()

    @classmethod
    def _register(cls, role: str) -> tuple[dict[str, str], str]:
        email = f"access-{uuid.uuid4().hex}@example.com"
        created = cls.client.post(
            "/api/auth/register",
            json={"email": email, "password": PASSWORD, "fullName": "Access Test", "role": role},
        )
        assert created.status_code == 201, created.text
        user_id = created.json()["user"]["id"]
        cls.user_ids.append(user_id)
        login = cls.client.post(
            "/api/auth/login", data={"username": email, "password": PASSWORD}
        )
        return {"Authorization": f"Bearer {login.json()['accessToken']}"}, user_id

    def _case(self) -> str:
        response = self.client.post(
            "/api/cases",
            headers=self.assistant,
            json={
                "caseNumber": f"ACCESS-{uuid.uuid4().hex[:12]}",
                "citizenName": "Access Test",
                "description": "",
                "assignedJudgeId": self.judge_id,
            },
        )
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()["id"]

    def _upload(self, headers: dict[str, str], case_id: str | None = None):
        path = f"/api/cases/{case_id}/documents" if case_id else "/api/documents"
        text = "Da'vo arizasi. Qarz shartnomasi bo'yicha qarzni undirish so'raladi."
        return self.client.post(
            path, headers=headers, files={"file": ("da'vo arizasi.docx", _docx(text))}
        )

    def test_judge_sign_up_is_closed_by_default(self) -> None:
        with patch.dict(os.environ, {"ALLOW_JUDGE_REGISTRATION": "false"}):
            get_settings.cache_clear()
            response = self.client.post(
                "/api/auth/register",
                json={
                    "email": f"{uuid.uuid4().hex}@example.com",
                    "password": PASSWORD,
                    "fullName": "Stranger",
                    "role": "judge",
                },
            )
        get_settings.cache_clear()
        self.assertEqual(response.status_code, 403)

    def test_utilities_require_a_signed_in_user(self) -> None:
        for path in ("/api/sessions", "/api/ocr/engine", "/api/asr/local/health"):
            with self.subTest(path):
                self.assertEqual(self.client.get(path).status_code, 401)

    def test_documents_are_visible_only_to_uploader_and_case_participants(self) -> None:
        case_id = self._case()
        by_judge = self._upload(self.judge, case_id).json()["id"]
        orphan = self._upload(self.assistant).json()["id"]
        # The assistant sees what the judge added to their case.
        for suffix in ("", "/download", "/text"):
            response = self.client.get(f"/api/documents/{by_judge}{suffix}", headers=self.assistant)
            self.assertEqual(response.status_code, 200, suffix)
        self.assertIn("Jadvaldagi summa", response.json()["text"])
        # A judge without a role in the case sees neither document.
        for document_id in (by_judge, orphan):
            for suffix in ("", "/download", "/text", "/analysis"):
                response = self.client.get(
                    f"/api/documents/{document_id}{suffix}", headers=self.other_judge
                )
                self.assertEqual(response.status_code, 404, suffix)
        listed = self.client.get("/api/documents?scope=all", headers=self.other_judge)
        self.assertEqual(listed.json()["documents"], [])
        listed = self.client.get("/api/documents?scope=all", headers=self.judge)
        self.assertIn(by_judge, [item["id"] for item in listed.json()["documents"]])

    def test_case_with_documents_is_editable_until_submitted_then_locked(self) -> None:
        case_id = self._case()
        document_id = self._upload(self.assistant, case_id).json()["id"]
        path = f"/api/cases/{case_id}"
        listed = self.client.get("/api/cases", headers=self.assistant).json()["cases"]
        item = next(item for item in listed if item["id"] == case_id)
        self.assertEqual((item["status"], item["documentsCount"]), ("uploaded", 1))
        self.assertTrue(item["updatedAt"].endswith("Z"))

        edit = self.client.patch(path, headers=self.assistant, json={"citizenName": "Edited"})
        self.assertEqual(edit.status_code, 200, edit.text)

        self.client.post(f"{path}/submit", headers=self.assistant)
        self.assertEqual(self._upload(self.assistant, case_id).status_code, 409)
        self.assertEqual(self._upload(self.judge, case_id).status_code, 201)

        approve = self.client.post(f"{path}/approve", headers=self.judge)
        self.assertEqual(approve.status_code, 200, approve.text)
        self.assertEqual(self._upload(self.judge, case_id).status_code, 409)
        for headers in (self.assistant, self.judge):
            delete_ = self.client.delete(f"/api/documents/{document_id}", headers=headers)
            detach = self.client.post(f"/api/documents/{document_id}/detach", headers=headers)
            self.assertEqual((delete_.status_code, detach.status_code), (409, 409))

    def test_a_returned_case_keeps_the_reason_in_its_history(self) -> None:
        case_id = self._case()
        path = f"/api/cases/{case_id}"
        self._upload(self.assistant, case_id)
        self.client.post(f"{path}/submit", headers=self.assistant)
        self.client.post(f"{path}/return", headers=self.judge, json={"reason": "Tilxatni qo'shing"})
        self.client.post(f"{path}/submit", headers=self.assistant)
        events = self.client.get(f"/api/activity?caseId={case_id}", headers=self.judge).json()["events"]
        returned = next(event for event in events if event["type"] == "case_returned")
        self.assertEqual(returned["meta"], {"reason": "Tilxatni qo'shing"})

    def test_a_reopened_case_is_on_the_record_and_cannot_be_deleted(self) -> None:
        case_id = self._case()
        path = f"/api/cases/{case_id}"
        self._upload(self.assistant, case_id)
        self.client.post(f"{path}/submit", headers=self.assistant)
        self.client.post(f"{path}/approve", headers=self.judge)
        reopened = self.client.post(f"{path}/reopen", headers=self.judge)
        self.assertEqual(reopened.json()["case"]["status"], "draft")
        events = self.client.get(f"/api/activity?caseId={case_id}", headers=self.assistant).json()["events"]
        self.assertIn("activity.case_reopened", [event["messageKey"] for event in events])
        notices = self.client.get("/api/notifications", headers=self.assistant).json()["notifications"]
        self.assertIn((case_id, "notification.case_reopened"), [(n["caseId"], n["messageKey"]) for n in notices])
        self.assertEqual(self.client.delete(path, headers=self.assistant).status_code, 409)

    def test_a_case_can_be_approved_while_it_is_being_analysed(self) -> None:
        case_id = self._case()
        path = f"/api/cases/{case_id}"
        self._upload(self.assistant, case_id)
        self.client.post(f"{path}/submit", headers=self.assistant)
        seen: dict = {}

        async def slow(_sources):
            seen["running"] = await asyncio.to_thread(self.client.get, f"{path}/analysis", headers=self.judge)
            seen["approve"] = await asyncio.to_thread(self.client.post, f"{path}/approve", headers=self.judge)
            raise RuntimeError("stop here")

        with patch("app.services.ai_analyze_service.pipeline_analyze_case_documents", slow):
            self.client.post(f"{path}/analysis", headers=self.judge)
        self.assertEqual(seen["running"].json()["records"][0]["status"], "running")
        self.assertEqual(seen["approve"].status_code, 200, seen["approve"].text)

    def test_uploaded_case_can_be_deleted(self) -> None:
        case_id = self._case()
        self._upload(self.assistant, case_id)
        response = self.client.delete(f"/api/cases/{case_id}", headers=self.assistant)
        self.assertEqual(response.status_code, 204, response.text)

    def test_document_without_a_case_can_be_analysed(self) -> None:
        document_id = self._upload(self.assistant).json()["id"]
        response = self.client.post(
            f"/api/documents/{document_id}/analysis", headers=self.assistant
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual((response.json()["status"], response.json()["caseId"]), ("done", None))


if __name__ == "__main__":
    unittest.main()
