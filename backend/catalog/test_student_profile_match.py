import json
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import IntegrityError, transaction
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from .models import FavoritePlacement, Organization, Placement, PracticeReference, StudentProfile
from .roles import CURATOR, ROLE_GROUPS, STUDENT


class StudentProfileMatchTests(TestCase):
    fixtures = ["demo_catalog"]

    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.first = User.objects.create_user(username="profile-a")
        cls.second = User.objects.create_user(username="profile-b")
        cls.curator = User.objects.create_user(username="profile-curator")
        cls.unassigned = User.objects.create_user(username="profile-none")
        cls.first.groups.add(Group.objects.get(name=ROLE_GROUPS[STUDENT]))
        cls.second.groups.add(Group.objects.get(name=ROLE_GROUPS[STUDENT]))
        cls.curator.groups.add(Group.objects.get(name=ROLE_GROUPS[CURATOR]))

    def route(self, name, *args):
        return reverse(name, args=args)

    def json_call(self, method, name, payload=None, *args, client=None, **extra):
        client = client or self.client
        return client.generic(method, self.route(name, *args), json.dumps(payload or {}),
                              content_type="application/json", **extra)

    def test_empty_profile_non_mutating_put_patch_and_normalization(self):
        self.client.force_login(self.first)
        url = self.route("student-profile")
        empty = self.client.get(url)
        self.assertEqual(empty.json(), dict(course=None, direction="", skills=[], interests=[],
                                            work_format=None, min_stipend_rub=None))
        self.assertIn("no-store", empty.headers["Cache-Control"])
        self.assertFalse(StudentProfile.objects.exists())
        response = self.json_call("PUT", "student-profile", {
            "course": 2, "direction": " Прикладная   информатика ",
            "skills": [" SQL ", "sql", "ГИС"], "interests": [" Café ", "Cafe\u0301"],
            "work_format": "hybrid", "min_stipend_rub": 0,
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), dict(course=2, direction="Прикладная информатика",
                                               skills=["SQL","ГИС"], interests=["Café"],
                                               work_format="hybrid", min_stipend_rub=0))
        changed = self.json_call("PATCH", "student-profile", {"course":3, "min_stipend_rub":None}).json()
        self.assertEqual((changed["course"], changed["min_stipend_rub"], changed["skills"]), (3,None,["SQL","ГИС"]))
        self.assertEqual(StudentProfile.objects.count(), 1)
        self.assertEqual(self.json_call("PUT", "student-profile", {"direction":"IT"}).json(),
                         dict(course=None, direction="IT", skills=[], interests=[], work_format=None,
                              min_stipend_rub=None))

    def test_invalid_profile_updates_are_atomic_and_constraints_enforced(self):
        self.client.force_login(self.first)
        self.json_call("PUT","student-profile",{"course":3,"skills":["SQL"],"min_stipend_rub":0})
        expected=self.client.get(self.route("student-profile")).json()
        for bad in ({"course":0},{"course":7},{"course":True},{"course":"2"},
                    {"min_stipend_rub":-1},{"min_stipend_rub":2**31},{"min_stipend_rub":False},
                    {"work_format":"home"},{"skills":"SQL"},{"skills":[""]},{"skills":[False]},
                    {"interests":["x"*81]},{"interests":[f"label{i}" for i in range(21)]},
                    {"direction":"x"*121},{"student":self.second.pk}):
            with self.subTest(bad=bad):
                r=self.json_call("PATCH","student-profile",{"direction":"Should not be saved",**bad})
                self.assertEqual(r.status_code,400,r.content)
                self.assertEqual(r.json()["code"],"validation_error")
                self.assertEqual(self.client.get(self.route("student-profile")).json(),expected)
        for values in ({"course":7},{"min_stipend_rub":-1},{"work_format":"invalid"}):
            with self.assertRaises(IntegrityError),transaction.atomic():
                StudentProfile.objects.filter(student=self.first).update(**values)
        with self.assertRaises(IntegrityError),transaction.atomic():
            StudentProfile.objects.create(student=self.first)

    def test_private_roles_csrf_and_stale_account_header(self):
        for account in (None,self.curator,self.unassigned):
            self.client.logout()
            if account:self.client.force_login(account)
            for name in ("student-profile","student-favorites","student-match"):
                self.assertEqual(self.client.get(self.route(name)).status_code,403)
            self.assertEqual(self.json_call("PUT","student-favorite",{},1).status_code,403)
        client=Client(enforce_csrf_checks=True)
        client.force_login(self.first)
        self.assertEqual(self.json_call("PUT","student-profile",{"course":2},client=client).status_code,403)
        token=client.get(self.route("auth-csrf")).json()["csrf_token"]
        headers={"X-CSRFToken":token,"X-Student-Account":self.first.username}
        self.assertEqual(self.json_call("PUT","student-profile",{"course":2},client=client,headers=headers).status_code,200)
        self.assertEqual(self.json_call("PUT","student-favorite",{},1,client=client,headers=headers).status_code,201)
        client.force_login(self.second)
        token=client.get(self.route("auth-csrf")).json()["csrf_token"]
        stale={"X-CSRFToken":token,"X-Student-Account":self.first.username}
        for name in ("student-profile","student-favorites","student-match"):
            self.assertEqual(client.get(self.route(name), headers=stale).status_code,409)
        self.assertEqual(self.json_call("PATCH","student-profile",{"course":4},client=client,headers=stale).status_code,409)
        self.assertEqual(self.json_call("PUT","student-favorite",{},2,client=client,headers=stale).status_code,409)
        self.assertFalse(StudentProfile.objects.filter(student=self.second).exists())
        self.assertFalse(FavoritePlacement.objects.filter(student=self.second).exists())
        self.assertEqual(StudentProfile.objects.get(student=self.first).course,2)
        self.assertEqual(list(FavoritePlacement.objects.filter(student=self.first).values_list("placement_id",flat=True)),[1])

    def test_favorites_idempotent_owner_only_and_hidden_removal(self):
        self.client.force_login(self.first)
        one=self.json_call("PUT","student-favorite",{},1)
        self.assertEqual((one.status_code,one.json()),(201,{"placement":1,"saved":True}))
        self.assertEqual(self.json_call("PUT","student-favorite",{},1).status_code,200)
        self.assertEqual(self.client.get(self.route("student-favorites")).json(),{"ids":[1]})
        with self.assertRaises(IntegrityError),transaction.atomic():
            FavoritePlacement.objects.create(student=self.first,placement_id=1)
        self.client.force_login(self.second)
        self.assertEqual(self.client.get(self.route("student-favorites")).json(),{"ids":[]})
        self.assertEqual(self.json_call("DELETE","student-favorite",{},1).status_code,200)
        self.assertEqual(self.json_call("PUT","student-favorite",{},2).status_code,201)
        self.client.force_login(self.first)
        self.assertEqual(self.client.get(self.route("student-favorites")).json(),{"ids":[1]})
        Placement.objects.filter(pk=1).update(is_published=False)
        self.assertEqual(self.json_call("PUT","student-favorite",{},1).status_code,404)
        self.assertEqual(self.client.get(self.route("student-favorites")).json(),{"ids":[1]})
        for _ in range(2):
            self.assertEqual(self.json_call("DELETE","student-favorite",{},1).json(),{"placement":1,"saved":False})
        orgid=Placement.objects.get(pk=3).organization_id
        Organization.objects.filter(pk=orgid).update(is_published=False)
        self.assertEqual(self.json_call("PUT","student-favorite",{},3).status_code,404)
        self.assertEqual(self.json_call("PUT","student-favorite",{},999999).status_code,404)
        self.assertEqual(list(FavoritePlacement.objects.values_list("student_id","placement_id")),[(self.second.pk,2)])

    def test_profile_and_legacy_match_use_same_explainable_scores(self):
        org=Organization.objects.get(pk=1)
        place=Placement.objects.create(organization=org,title="GIS project",direction="IT",
            skills="SQL, Python",requirements="ГИС и анализ данных",min_course=2,work_format="hybrid",
            stipend_rub=0,admission_status="open")
        self.client.force_login(self.first)
        profile={"course":2,"direction":"IT","skills":["SQL"],"interests":["ГИС"],
                 "work_format":"hybrid","min_stipend_rub":0}
        self.assertEqual(self.json_call("PUT","student-profile",profile).status_code,200)
        own=self.client.get(self.route("student-match")).json()
        public=self.client.get(self.route("placement-match"),{"course":2,"direction":"IT","skills":"SQL",
                               "interests":"ГИС","work_format":"hybrid","min_stipend_rub":0}).json()
        self.assertEqual(public["results"],own["results"])
        row=next(row for row in own["results"] if row["placement"]["id"]==place.pk)
        self.assertEqual(row["score_percent"],88)
        parts={c["key"]:c for c in row["criteria"]}
        self.assertEqual([c["weight"] for c in row["criteria"]],[40,30,20,10,20])
        self.assertEqual(parts["skills"]["status"],"partial")
        self.assertIn("Python",parts["skills"]["explanation"])
        self.assertEqual(parts["interests"]["status"],"matched")
        self.assertEqual(parts["min_stipend_rub"]["status"],"matched")
        self.assertTrue(own["profile_complete"])
        self.assertEqual(own["available_count"],4)
        legacy=self.client.get(self.route("placement-match"),{"course":2,"min_stipend_rub":0}).json()
        self.assertEqual(set(legacy),{"eligible_count","excluded_by_course","results"})
        self.assertEqual(set(legacy["results"][0]),{"placement","score_percent","criteria"})
        unknown=next(row for row in legacy["results"] if row["placement"]["id"]==1)
        self.assertEqual(unknown["criteria"][0]["status"],"unknown")

    def test_no_course_no_wishes_no_real_offer_and_visible_reference(self):
        self.client.force_login(self.first)
        empty=self.client.get(self.route("student-match")).json()
        self.assertFalse(empty["profile_complete"])
        self.assertEqual(empty["results"],[])
        self.assertFalse(StudentProfile.objects.exists())
        self.json_call("PUT","student-profile",{"course":2})
        no_wishes=self.client.get(self.route("student-match")).json()
        self.assertTrue(all(row["score_percent"] is None for row in no_wishes["results"]))

        org=Organization.objects.create(name="Real test",district="D",description="Test",kind="real")
        expired=Placement.objects.create(organization=org,title="Expired",direction="IT",
            min_course=1,work_format="hybrid",skills="SQL",admission_status="open",
            admission_source="https://example.com/",admission_checked_on=timezone.localdate()-timedelta(days=2),
            admission_valid_until=timezone.localdate()-timedelta(days=1))
        ref=Placement.objects.create(organization=org,title="Reference",direction="IT",skills="SQL")
        PracticeReference.objects.create(key="profile-test",placement=ref,kind="base",summary="Historical",
                                         sources=[{"label":"Test","url":"https://example.com/","date":None}])
        self.assertEqual(self.json_call("PUT","student-favorite",{},ref.pk).status_code,201)
        Placement.objects.filter(pk__in=[1,2,3]).update(admission_status="closed")
        result=self.client.get(self.route("student-match")).json()
        self.assertEqual((result["available_count"],result["reference_count"]),(0,1))
        self.assertEqual([row["placement"]["id"] for row in result["results"]],[ref.pk])
        self.assertFalse(result["results"][0]["placement"]["can_apply"])
        self.assertNotIn(expired.pk,[row["placement"]["id"] for row in result["results"]])
        ref.is_published=False
        ref.save(update_fields=["is_published"])
        self.assertEqual(self.client.get(self.route("student-match")).json()["results"],[])
