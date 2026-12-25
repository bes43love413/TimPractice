from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Application, Placement, Review


class MatchingTests(TestCase):
    fixtures = ['demo_catalog']

    def setUp(self):
        self.path = reverse('placement-match')

    def matches(self, **params):
        response = self.client.get(self.path, {'course': 2, **params})
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def test_income_format_direction_and_partial_skills_combine(self):
        out = self.matches(direction='ПРИКЛАДНАЯ   информатика', skills='SQL, таблицы,sql',
                           work_format='hybrid', min_stipend_rub='25000')
        results = out['results']
        self.assertEqual((out['eligible_count'], out['excluded_by_course']), (3, 0))
        self.assertEqual([r['placement']['id'] for r in results], [2, 1, 3])
        self.assertEqual([r['score_percent'] for r in results], [90, 0, 0])
        fields = {c['key']: c for c in results[0]['criteria']}
        self.assertEqual(fields['skills']['status'], 'partial')
        self.assertIn('2 из 3', fields['skills']['explanation'])
        self.assertEqual([c['weight'] for c in results[0]['criteria']], [40, 30, 20, 10])
        self.assertTrue(all(c['status'] == 'matched' for k, c in fields.items() if k != 'skills'))

    def test_course_is_a_gate_and_not_score(self):
        result = self.matches(course=1, direction='Прикладная информатика', work_format='hybrid')
        self.assertEqual(result['excluded_by_course'], 2)
        self.assertEqual([(r['placement']['id'], r['score_percent']) for r in result['results']], [(3, 0)])
        Placement.objects.filter(pk=3).update(min_course=6)
        self.assertEqual(self.matches(course=1), {'eligible_count': 0, 'excluded_by_course': 3, 'results': []})

    def test_no_preferences_no_fabricated_percent(self):
        out = self.matches(course=6)
        self.assertEqual([r['placement']['id'] for r in out['results']], [1, 2, 3])
        self.assertTrue(all(r['score_percent'] is None and r['criteria'] == [] for r in out['results']))

    def test_known_zero_and_unknown_pay_differ(self):
        def pay_results(minimum):
            return {r['placement']['id']: (r['criteria'][0]['status'], r['score_percent'])
                    for r in self.matches(min_stipend_rub=minimum)['results']}
        self.assertEqual(pay_results(0), {1: ('unknown', 0), 2: ('matched', 100), 3: ('matched', 100)})
        amounts = pay_results(1)
        self.assertEqual((amounts[1], amounts[3]), (('unknown', 0), ('unmatched', 0)))
        self.assertEqual(pay_results(2147483647)[2], ('unmatched', 0))

    def test_only_selected_weights_and_unknown_placement_facts(self):
        # У второго места 3 требуемых навыка; указан один, а не все выбранные критерии.
        first = self.matches(skills='SQL')['results'][0]
        self.assertEqual((first['placement']['id'], first['score_percent']), (2, 33))
        Placement.objects.filter(pk=2).update(skills='', direction='')
        second = next(r for r in self.matches(skills='SQL', direction='Агрономия')['results'] if r['placement']['id'] == 2)
        self.assertEqual(second['score_percent'], 0)
        self.assertTrue(all(c['status'] == 'unknown' for c in second['criteria']))

    def test_unrecognized_direction_skills_no_substring_or_bonus(self):
        out = self.matches(direction='Агрон', skills='SQLAlchemy,несуществующий навык')
        self.assertEqual([r['score_percent'] for r in out['results']], [0, 0, 0])
        self.assertEqual([r['placement']['id'] for r in out['results']], [1, 2, 3])
        self.assertTrue(all(c['status'] == 'unmatched' for r in out['results'] for c in r['criteria']))
        self.assertEqual(out, self.matches(direction='Агрон', skills='SQLAlchemy,несуществующий навык'))

    def test_official_direction_matches_only_verified_narrow_topics(self):
        for topic, programme in (
            ("Защита растений", "Агрономия"),
            ("Селекция и семеноводство", "Агрономия"),
            ("Овощеводство", "Садоводство"),
        ):
            with self.subTest(topic=topic):
                Placement.objects.filter(pk=1).update(direction=topic)
                row = next(r for r in self.matches(direction=programme)["results"] if r["placement"]["id"] == 1)
                self.assertEqual(row["score_percent"], 100)
                self.assertEqual(row["criteria"][0]["status"], "matched")
                self.assertIn("не подтверждение открытого приёма", row["criteria"][0]["explanation"])
                self.assertEqual(row["placement"]["direction"], topic)
                legacy = next(r for r in self.matches(direction=topic)["results"] if r["placement"]["id"] == 1)
                self.assertEqual(legacy["score_percent"], 100)
        for ambiguous in ("Цифровые технологии в АПК", "Управление качеством", "Защита растений и животных"):
            Placement.objects.filter(pk=1).update(direction=ambiguous)
            for programme in ("Прикладная информатика", "Агрономия", "Садоводство"):
                row = next(r for r in self.matches(direction=programme)["results"] if r["placement"]["id"] == 1)
                self.assertEqual(row["criteria"][0]["status"], "unmatched")
                self.assertEqual(row["score_percent"], 0)

    def test_rejects_malformed_input_and_duplicate_values(self):
        for query, field in [('', 'course'), ('course=0', 'course'), ('course=7', 'course'),
                ('course=2.0', 'course'), ('course=2&course=2', 'course'), ('course=2&direction=', 'direction'),
                ('course=2&min_stipend_rub=', 'min_stipend_rub'), ('course=2&min_stipend_rub=-1', 'min_stipend_rub'),
                ('course=2&min_stipend_rub=2147483648', 'min_stipend_rub'), ('course=2&min_stipend_rub=5.0', 'min_stipend_rub'),
                ('course=2&work_format=home', 'work_format'), ('course=2&skills=x,,y', 'skills'),
                ('course=2&skills=' + ','.join(['x'] * 21), 'skills'), ('course=2&skills=' + 'x'*81, 'skills'),
                ('course=2&skills=' + 'x'*501, 'skills'), ('course=2&direction='+'a'*121, 'direction'),
                ('course=2&unexpected=x', 'unexpected')]:
            with self.subTest(field=field, query=query[:80]):
                resp = self.client.get(self.path + '?' + query)
                self.assertEqual(resp.status_code, 400)
                self.assertIn(field, resp.json())

    def test_public_read_only_no_private_rows(self):
        student = get_user_model().objects.create_user(username='private-matching-account')
        app = Application.objects.create(placement_id=1, student=student, motivation='private-matching-note')
        Review.objects.create(application=app, rating=5, tasks='private-matching-review')
        with self.assertNumQueries(2):
            response = self.client.get(self.path, {'course': 2})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Cache-Control'], 'no-store')
        self.assertNotContains(response, 'private-matching')
        for r in response.json()['results']:
            self.assertEqual(set(r), {'placement', 'score_percent', 'criteria'})
            self.assertEqual(set(r['placement']), {'id','organization','title','direction','min_course','work_format','format_label','skills','stipend_rub',
                'requirements','pay_status','card_type','can_apply','admission_status','admission_label',
                'admission_source','admission_checked_on','admission_valid_until'})
            self.assertEqual(set(r['placement']['organization']), {'id','name','district','description','kind','city','website','info_source','info_checked_on'})
        self.assertEqual(self.client.post(self.path, {'course': 2}).status_code, 405)
        self.assertEqual((Application.objects.count(), Review.objects.count()), (1, 1))
