import json

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.http import HttpResponse
from django.test import Client, RequestFactory, TestCase
from django.urls import reverse
from rest_framework.exceptions import Throttled

from .api_errors import CSRF_MESSAGE, api_error_middleware, unified_exception_handler
from .models import Application, Review
from .roles import CURATOR, ROLE_GROUPS, STUDENT


class ApiContractTests(TestCase):
    fixtures = ["demo_catalog"]

    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        student_group = Group.objects.get(name=ROLE_GROUPS[STUDENT])
        curator_group = Group.objects.get(name=ROLE_GROUPS[CURATOR])
        cls.student = User.objects.create_user(username="contract_student", password="student-password")
        cls.peer = User.objects.create_user(username="contract_peer")
        cls.curator = User.objects.create_user(username="contract_curator")
        cls.staff = User.objects.create_user(username="contract_staff", is_staff=True)
        cls.dual = User.objects.create_user(username="contract_dual", is_staff=True)
        cls.inactive = User.objects.create_user(username="contract_inactive", is_active=False)
        cls.student.groups.add(student_group)
        cls.peer.groups.add(student_group)
        cls.curator.groups.add(curator_group)
        cls.dual.groups.add(student_group, curator_group)
        cls.inactive.groups.add(student_group)

    def post(self, url, payload, client=None, **extra):
        return (client or self.client).post(url, payload, content_type="application/json", **extra)

    def assert_error(self, response, status, code, fields=None):
        self.assertEqual(response.status_code, status, response.content)
        self.assertEqual(response.headers["Content-Type"].split(";")[0], "application/json")
        body = response.json()
        self.assertEqual(body["code"], code)
        self.assertIsInstance(body["detail"], str)
        self.assertTrue(body["detail"].strip())
        self.assertIsInstance(body["errors"], dict)
        for messages in body["errors"].values():
            self.assertIsInstance(messages, list)
            self.assertTrue(messages)
            self.assertTrue(all(isinstance(message, str) for message in messages))
        if fields is not None:
            self.assertEqual(set(body["errors"]), set(fields))
        self.assertIn("no-store", response.headers["Cache-Control"])
        return body

    def test_public_success_shapes_and_field_validation_alias(self):
        rows = self.client.get(reverse("placement-list")).json()
        self.assertEqual(len(rows), 3)
        detail = self.client.get(reverse("placement-detail", args=[rows[0]["id"]])).json()
        self.assertEqual(rows[0], {**detail, "average_rating": None, "review_count": 0})
        self.assertEqual(self.client.get(reverse("placement-list"), {"work_format": "remote"}).json(), [])
        matches = self.client.get(reverse("placement-match"), {"course": 2})
        self.assertEqual(matches.status_code, 200)
        self.assertNotIn("code", matches.json())

        response = self.client.get(reverse("placement-list"), {"work_format": "bad"})
        body = self.assert_error(response, 400, "validation_error", {"work_format"})
        self.assertEqual(body["errors"]["work_format"], body["work_format"])
        response = self.client.get(reverse("placement-match"), {"course": 7, "work_format": "bad"})
        body = self.assert_error(response, 400, "validation_error", {"course", "work_format"})
        self.assertEqual(body["errors"]["course"], body["course"])

    def test_body_validation_malformed_json_and_content_type(self):
        self.client.force_login(self.student)
        endpoint = reverse("student-applications")
        body = self.assert_error(self.post(endpoint, {}), 400, "validation_error", {"placement", "motivation"})
        for name in ("placement", "motivation"):
            self.assertEqual(body[name], body["errors"][name])
        self.assert_error(self.post(endpoint, []), 400, "validation_error", {"non_field_errors"})
        body = self.assert_error(
            self.post(endpoint, {"placement": 1, "motivation": "Work", "code": "forged",
                                 "detail": "forged", "errors": "forged", "student": self.peer.pk}),
            400, "validation_error", {"code", "detail", "errors", "student"},
        )
        self.assertEqual(body["errors"]["student"], [body["student"]])
        self.assertNotEqual(body["detail"], "forged")
        self.assert_error(self.post(endpoint, "{invalid"), 400, "parse_error", set())
        self.assert_error(self.client.post(endpoint, "text", content_type="text/plain"),
                          415, "unsupported_media_type", set())
        self.assertFalse(Application.objects.exists())

    def test_django_and_drf_auth_errors_csrf_and_method_allow(self):
        client = Client(enforce_csrf_checks=True)
        login = reverse("auth-login")
        logout = reverse("auth-logout")
        session = reverse("auth-session")
        self.assert_error(self.post(login, {}, client), 403, "csrf_failed", set())
        token = client.get(reverse("auth-csrf")).json()["csrf_token"]
        headers = {"X-CSRFToken": token}
        self.assert_error(self.post(login, "{invalid", client, headers=headers), 400, "parse_error", set())
        self.assert_error(client.post(login, "text", content_type="text/plain", headers=headers),
                          415, "unsupported_media_type", set())
        self.assert_error(self.post(login, {}, client, headers=headers),
                          400, "validation_error", {"non_field_errors"})
        self.assert_error(self.post(login, {"username": self.student.username, "password": "bad"}, client,
                                    headers=headers), 401, "invalid_credentials", set())
        self.assertEqual(client.get(session).json(), {"authenticated": False, "user": None})
        good = self.post(login, {"username": self.student.username, "password": "student-password"}, client,
                         headers=headers)
        self.assertEqual(good.json(), {"authenticated": True,
                                       "user": {"username": self.student.username, "role": STUDENT}})
        body = self.assert_error(self.post(reverse("student-applications"),
                                           {"placement": 1, "motivation": "Work"}, client),
                                 403, "csrf_failed", set())
        self.assertEqual(body["detail"], CSRF_MESSAGE)
        self.assertFalse(Application.objects.exists())
        wrong_method = client.get(logout)
        self.assert_error(wrong_method, 405, "method_not_allowed", set())
        self.assertEqual(wrong_method.headers["Allow"], "POST")
        invalid_csrf = self.post(logout, {}, client, headers={"X-CSRFToken": "invalid"})
        self.assert_error(invalid_csrf, 403, "csrf_failed", set())
        self.assertTrue(client.get(session).json()["authenticated"])
        token = client.get(reverse("auth-csrf")).json()["csrf_token"]
        self.assertEqual(self.post(logout, {}, client, headers={"X-CSRFToken": token}).json(),
                         {"authenticated": False, "user": None})

    def test_unknown_routes_methods_and_content_negotiation(self):
        self.assert_error(self.client.get("/api/unknown-path/"), 404, "not_found", set())
        self.assert_error(self.client.get(reverse("placement-detail", args=[999999])), 404, "not_found", set())
        self.assert_error(self.client.get(reverse("organization-stats", args=[999999])), 404, "not_found", set())
        response = self.post(reverse("placement-list"), {})
        self.assert_error(response, 405, "method_not_allowed", set())
        self.assertIn("GET", response.headers["Allow"])
        self.assert_error(self.client.get(reverse("placement-list"), headers={"Accept": "text/html"}),
                          406, "not_acceptable", set())
        # Admin and ordinary Django pages retain their HTML behavior.
        page = self.client.get("/unknown-non-api-path/")
        self.assertEqual(page.status_code, 404)
        self.assertTrue(page.headers["Content-Type"].startswith("text/html"))

    def test_permission_matrix_and_disabled_or_ambiguous_accounts(self):
        student_urls = ("student-applications", "student-reviews")
        curator_urls = ("curator-applications", "curator-reviews")
        for user, permitted, denied_code in (
            (None, (), "authentication_required"),
            (self.student, student_urls, "permission_denied"),
            (self.curator, curator_urls, "permission_denied"),
            (self.dual, (), "permission_denied"),
            (self.staff, (), "permission_denied"),
            (self.inactive, (), "authentication_required"),
        ):
            self.client.logout()
            if user:
                self.client.force_login(user)
            for name in (*student_urls, *curator_urls):
                with self.subTest(user=getattr(user, "username", None), endpoint=name):
                    response = self.client.get(reverse(name))
                    if name in permitted:
                        self.assertEqual(response.status_code, 200)
                        self.assertEqual(response.json(), [])
                    else:
                        self.assert_error(response, 403, denied_code, set())
            for name, args in (
                ("placement-list", []), ("placement-detail", [1]), ("placement-match", []),
                ("placement-reviews", [1]), ("organization-reviews", [1]),
                ("placement-stats", [1]), ("organization-stats", [1]),
            ):
                url = reverse(name, args=args) + ("?course=1" if name == "placement-match" else "")
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_workflow_conflicts_owner_privacy_and_positive_path(self):
        app_url = reverse("student-applications")
        self.client.force_login(self.student)
        created = self.post(app_url, {"placement": 1, "motivation": "Work"})
        self.assertEqual(created.status_code, 201)
        app = created.json()
        pk = app["id"]
        self.assertEqual(app["status"], "submitted")
        self.assert_error(self.post(app_url, {"placement": 1, "motivation": "Duplicate"}), 409, "conflict", set())
        self.assert_error(self.post(reverse("student-reviews"),
                                    {"application": pk, "rating": 5, "tasks": "Tasks"}),
                          409, "conflict", set())
        self.assertEqual(self.client.get(app_url).json(), [app])

        self.client.force_login(self.peer)
        self.assertEqual(self.client.get(app_url).json(), [])
        self.assert_error(self.post(reverse("application-resubmit", args=[pk]), {"motivation": "Other"}),
                          404, "not_found", set())
        self.assert_error(self.post(reverse("student-reviews"),
                                    {"application": pk, "rating": 5, "tasks": "Other"}),
                          404, "not_found", set())
        self.assert_error(self.post(reverse("application-approve", args=[pk]), {}),
                          403, "permission_denied", set())
        self.assertEqual(Application.objects.get(pk=pk).motivation, "Work")

        self.client.force_login(self.curator)
        returned = self.post(reverse("application-return", args=[pk]), {"reason": "Clarify"}).json()
        self.assertEqual((returned["status"], returned["return_reason"]), ("returned", "Clarify"))
        self.client.force_login(self.student)
        edited = self.post(reverse("application-resubmit", args=[pk]), {"motivation": "Edited"}).json()
        self.assertEqual((edited["id"], edited["status"]), (pk, "submitted"))
        self.client.force_login(self.curator)
        self.assertEqual(self.post(reverse("application-approve", args=[pk]), {}).json()["status"], "approved")
        self.assert_error(self.post(reverse("application-approve", args=[pk]), {}), 409, "conflict", set())
        self.assertEqual(self.post(reverse("application-complete", args=[pk]), {}).json()["status"], "completed")

        self.client.force_login(self.student)
        payload = {"application": pk, "rating": 5, "tasks": "Tasks", "actual_pay_rub": 0}
        review = self.post(reverse("student-reviews"), payload)
        self.assertEqual(review.status_code, 201)
        review_pk = review.json()["id"]
        self.assert_error(self.post(reverse("student-reviews"), payload), 409, "conflict", set())
        self.client.force_login(self.peer)
        self.assertEqual(self.client.get(reverse("student-reviews")).json(), [])
        self.assert_error(self.post(reverse("review-resubmit", args=[review_pk]), {"rating": 1, "tasks": "Other"}),
                          404, "not_found", set())
        self.assert_error(self.post(reverse("review-publish", args=[review_pk]), {}),
                          403, "permission_denied", set())
        self.assertEqual(Review.objects.get(pk=review_pk).rating, 5)
        self.client.force_login(self.curator)
        self.assertEqual(self.post(reverse("review-publish", args=[review_pk]), {}).json()["status"], "published")
        self.assert_error(self.post(reverse("review-publish", args=[review_pk]), {}), 409, "conflict", set())
        self.client.logout()
        self.assertEqual(self.client.get(reverse("placement-reviews", args=[1])).json(),
                         [{"rating": 5, "tasks": "Tasks"}])
        public = self.client.get(reverse("placement-stats", args=[1])).json()
        self.assertEqual((public["review_count"], public["average_pay_rub"]), (1, 0))

    def test_middleware_and_exception_headers(self):
        middleware = api_error_middleware(lambda request: HttpResponse("internal details", status=500))
        response = middleware(RequestFactory().get("/api/testing/"))
        data = json.loads(response.content)
        self.assertEqual((response.status_code, data["code"], data["errors"]), (500, "server_error", {}))
        self.assertNotIn("internal details", response.content.decode())
        self.assertIn("no-store", response.headers["Cache-Control"])
        throttled = unified_exception_handler(Throttled(wait=3), {})
        self.assertEqual(throttled.status_code, 429)
        self.assertEqual(throttled.data["code"], "throttled")
        self.assertEqual(throttled.headers["Retry-After"], "3")
