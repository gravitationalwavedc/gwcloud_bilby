import re
from html.parser import HTMLParser
from unittest import mock

import elasticsearch
from django.template.loader import get_template
from django.test import RequestFactory
from django.urls import reverse

from bilbyui.models import EventID, GWFlowFile, GWFlowJob
from bilbyui.tests.testcases import BilbyTestCase
from bilbyui.utils.gwflow_es import parse_analyses
from bilbyui.views import _build_gwflow_job_rows, _files_text, _render_job_list


def _build_gwflow_result(jobs, metadata=None, has_next=False, page=1, page_size=20, total=0):
    metadata = metadata or {}
    records = [{"_id": str(job.id), "_source": {"metadata": metadata.get(job.id, {})}} for job in jobs]
    return {
        "jobs": {job.id: job for job in jobs},
        "records": records,
        "has_next": has_next,
        "page": page,
        "page_size": page_size,
        "total": total,
    }


def _gwflow_jobs_side_effect(metadata=None, has_next=False, total=0):
    def _side_effect(user, *, search="", time_range="all", page=1, page_size=20, **kwargs):
        jobs = list(GWFlowJob.objects.order_by("id"))
        return _build_gwflow_result(
            jobs, metadata=metadata, has_next=has_next, page=page, page_size=page_size, total=total
        )

    return _side_effect


class TestGWFlowJobsListView(BilbyTestCase):
    url = "/gwflow/"

    def setUp(self):
        self.authenticate()

    def test_full_page_renders_job(self):
        event_id = EventID.objects.create(
            event_id="GW123456_123456",
            trigger_id="S123456a",
            nickname="GW123456",
            gps_time=12345678.1234,
        )
        job = GWFlowJob.objects.create(
            sname="S230601ag",
            user=self.user,
            schema_version="v3",
            libraries=["cbc-workflow-o4a", "other-lib"],
            event_id=event_id,
        )
        GWFlowFile.objects.create(job=job, analysis_uid="", path="data/a.txt", file_name="a.txt", uploaded=True)
        GWFlowFile.objects.create(job=job, analysis_uid="", path="data/b.txt", file_name="b.txt", uploaded=False)

        with mock.patch(
            "bilbyui.views.list_gwflow_jobs",
            side_effect=_gwflow_jobs_side_effect(
                {
                    job.id: {
                        "analyses": [
                            {
                                "uid": "a1",
                                "type": "pe",
                                "revision": "1",
                                "name": "Analysis a1",
                                "description": "",
                                "status": "complete",
                                "deprecated": False,
                                "software": {"name": "bilby", "version": "1.2.3"},
                                "analysts": [],
                                "reviews": [],
                                "input_files": [],
                                "output_files": [],
                                "configurations": [],
                                "in_catalog": True,
                            },
                            {
                                "uid": "a2",
                                "type": "pe",
                                "revision": "1",
                                "name": "Analysis a2",
                                "description": "",
                                "status": "complete",
                                "deprecated": False,
                                "software": {"name": "bilby", "version": "1.2.3"},
                                "analysts": [],
                                "reviews": [],
                                "input_files": [],
                                "output_files": [],
                                "configurations": [],
                                "in_catalog": True,
                            },
                            {
                                "uid": "a3",
                                "type": "pe",
                                "revision": "1",
                                "name": "Analysis a3",
                                "description": "",
                                "status": "complete",
                                "deprecated": False,
                                "software": {"name": "bilby", "version": "1.2.3"},
                                "analysts": [],
                                "reviews": [],
                                "input_files": [],
                                "output_files": [],
                                "configurations": [],
                                "in_catalog": True,
                            },
                        ]
                    }
                }
            ),
        ):
            response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "S230601ag")
        self.assertContains(response, "cbc-workflow-o4a")
        self.assertContains(response, "v3")
        self.assertNotContains(response, "vv3")
        self.assertContains(response, "<span>3</span>")
        self.assertContains(response, "Analyses")
        self.assertContains(response, "1 of 2 files uploaded, 1 pending")
        self.assertContains(response, f'href="{reverse("bilbyui:gwflow_jobs")}"')

    def test_search_form_hx_target_matches_job_list_container(self):
        with mock.patch("bilbyui.views.list_gwflow_jobs", side_effect=_gwflow_jobs_side_effect()):
            response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="gwflow-job-list"')
        self.assertContains(response, 'hx-target="#gwflow-job-list"')

    def test_htmx_request_returns_fragment(self):
        GWFlowJob.objects.create(sname="S230601ag", user=self.user)

        with mock.patch("bilbyui.views.list_gwflow_jobs", side_effect=_gwflow_jobs_side_effect()):
            response = self.client.get(self.url, HTTP_HX_REQUEST="true")

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "<!doctype html>")
        self.assertContains(response, "S230601ag")
        self.assertContains(response, 'data-document-title="GWFlow — GWCloud"')
        self.assertNotContains(response, "<h1")

    def test_search_help_renders(self):
        with mock.patch("bilbyui.views.list_gwflow_jobs", side_effect=_gwflow_jobs_side_effect()):
            response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Search help")
        self.assertContains(response, 'placeholder="Try sname:S2306*"')
        self.assertContains(response, "<strong>Common fields</strong>")
        self.assertContains(response, "<code>sname</code>")
        self.assertContains(response, "sname:S2306*")
        self.assertContains(response, "Full supported field reference")
        self.assertContains(response, 'data-toggle="collapse"')
        self.assertContains(response, 'data-target="#search-help-full"')
        self.assertContains(response, 'aria-expanded="false"')
        self.assertContains(response, 'aria-controls="search-help-full"')
        self.assertContains(response, 'id="search-help-full"')
        self.assertNotContains(response, "metadata.ParameterEstimation")
        self.assertNotContains(response, "metadata.GraceDB")

    def test_pagination_renders_when_has_next(self):
        GWFlowJob.objects.create(sname="S230601ag", user=self.user)

        with mock.patch(
            "bilbyui.views.list_gwflow_jobs", side_effect=_gwflow_jobs_side_effect(has_next=True, total=40)
        ):
            response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'aria-label="GWFlow jobs pagination"')
        self.assertContains(response, 'rel="next"')
        self.assertContains(response, f'href="{reverse("bilbyui:gwflow_jobs")}?page=2')

    def test_pagination_urlencodes_search(self):
        GWFlowJob.objects.create(sname="S230601ag", user=self.user)

        with mock.patch(
            "bilbyui.views.list_gwflow_jobs", side_effect=_gwflow_jobs_side_effect(has_next=True, total=40)
        ):
            response = self.client.get(self.url, {"search": "S2306* & co"})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'aria-label="GWFlow jobs pagination"')
        self.assertContains(response, "search=S2306%2A%20%26%20co")
        self.assertNotContains(response, "search=S2306* & co")

    def test_mirror_progress_zero_files_shows_pending(self):
        GWFlowJob.objects.create(sname="S230601ag", user=self.user)

        with mock.patch("bilbyui.views.list_gwflow_jobs", side_effect=_gwflow_jobs_side_effect()):
            response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No files")
        self.assertNotContains(response, "badge-warning")

    def test_search_time_range_page_passed_through(self):
        with mock.patch(
            "bilbyui.views.list_gwflow_jobs",
            side_effect=_gwflow_jobs_side_effect(total=40),
        ) as mock_list:
            response = self.client.get(self.url, {"search": "foo", "time_range": "1d", "page": 2})

        self.assertEqual(response.status_code, 200)
        mock_list.assert_called_once_with(
            self.user,
            search="foo",
            library="",
            review_status="",
            time_range="1d",
            page=2,
        )

    def test_review_url_param_maps_to_service_review_status(self):
        """The public URL key is `review` (Issue #51); it maps to the service
        `review_status` keyword and survives generated state links."""
        with mock.patch(
            "bilbyui.views.list_gwflow_jobs",
            side_effect=_gwflow_jobs_side_effect(total=40),
        ) as mock_list:
            response = self.client.get(self.url, {"review": "approved", "page": 1})

        self.assertEqual(response.status_code, 200)
        mock_list.assert_called_once_with(
            self.user,
            search="",
            library="",
            review_status="approved",
            time_range="all",
            page=1,
        )

    def test_out_of_range_page_refetches_last_valid_page(self):
        calls = []

        def side_effect(user, *, search="", time_range="all", page=1, page_size=20, **kwargs):
            calls.append(page)
            return _build_gwflow_result(
                list(GWFlowJob.objects.order_by("id")),
                has_next=False,
                page=page,
                page_size=page_size,
                total=40,
            )

        with mock.patch("bilbyui.views.list_gwflow_jobs", side_effect=side_effect):
            response = self.client.get(self.url, {"page": 99})

        self.assertEqual(response.status_code, 200)
        # The view re-fetches the last valid page so the rendered rows match the
        # page label (never relabel rows fetched from another offset).
        self.assertEqual(calls, [99, 2])
        self.assertEqual(response.context["page"], 2)

    def test_row_building_counts_from_db(self):
        job1 = GWFlowJob.objects.create(sname="S230601ag", user=self.user)
        job2 = GWFlowJob.objects.create(sname="S230602ag", user=self.user)

        for job, uploaded in {job1: 2, job2: 1}.items():
            for i in range(3):
                GWFlowFile.objects.create(
                    job=job,
                    analysis_uid=f"analysis_{i}",
                    path=f"data/file_{i}.txt",
                    file_name=f"file_{i}.txt",
                    uploaded=(i < uploaded),
                )

        jobs = list(GWFlowJob.objects.select_related("event_id").order_by("id"))
        result = _build_gwflow_result(jobs)

        with self.assertNumQueries(1):
            rows = _build_gwflow_job_rows(result)

        rows_by_sname = {row["sname"]: row for row in rows}
        self.assertEqual(rows_by_sname["S230601ag"]["files_total"], 3)
        self.assertEqual(rows_by_sname["S230601ag"]["files_uploaded"], 2)
        self.assertEqual(rows_by_sname["S230602ag"]["files_total"], 3)
        self.assertEqual(rows_by_sname["S230602ag"]["files_uploaded"], 1)

        row = rows_by_sname["S230601ag"]
        self.assertEqual(row["id"], job1.id)
        self.assertRegex(row["last_updated"], r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} UTC$")

    def test_row_building_none_last_updated_does_not_crash(self):
        job = GWFlowJob.objects.create(sname="S230601ag", user=self.user)
        job.last_updated = None
        result = _build_gwflow_result([job])

        rows = _build_gwflow_job_rows(result)

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["last_updated"], "")

    def test_row_building_malformed_metadata_counts_as_zero(self):
        job = GWFlowJob.objects.create(sname="S230601ag", user=self.user)

        for malformed in ({"pe": ["a"]}, "not-a-list", 42, None):
            result = _build_gwflow_result([job], metadata={job.id: malformed})
            rows = _build_gwflow_job_rows(result)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["analysis_count"], 0)

    def test_row_building_skips_records_without_matching_job(self):
        job = GWFlowJob.objects.create(sname="S230601ag", user=self.user)
        result = _build_gwflow_result([job])
        result["records"].append({"_id": "999999", "_source": {"analyses": []}})

        rows = _build_gwflow_job_rows(result)

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["sname"], "S230601ag")

    def test_row_building_file_counts_only_query_authorised_jobs(self):
        job = GWFlowJob.objects.create(sname="S230601ag", user=self.user)
        result = _build_gwflow_result([job])
        result["records"].append({"_id": "999999", "_source": {"analyses": []}})

        with mock.patch(
            "bilbyui.views.GWFlowFile.objects.filter",
            wraps=GWFlowFile.objects.filter,
        ) as filter_mock:
            _build_gwflow_job_rows(result)

        filter_mock.assert_called_once_with(job_id__in=[job.id])

    def test_row_building_skips_missing_or_non_dict_source(self):
        job = GWFlowJob.objects.create(sname="S230601ag", user=self.user)

        metadata = {"pe": {"results": [{"uid": "a1"}]}}
        records = [
            {"_id": str(job.id)},
            {"_id": str(job.id), "_source": "not-a-dict"},
            {"_id": str(job.id), "_source": {"metadata": metadata}},
        ]
        result = {
            "jobs": {job.id: job},
            "records": records,
            "has_next": False,
            "page": 1,
            "page_size": 20,
        }

        rows = _build_gwflow_job_rows(result)

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["sname"], "S230601ag")
        self.assertEqual(rows[0]["analysis_count"], len(parse_analyses(metadata)))

    def test_non_list_metadata_does_not_crash(self):
        job = GWFlowJob.objects.create(sname="S230601ag", user=self.user)

        with mock.patch(
            "bilbyui.views.list_gwflow_jobs",
            side_effect=_gwflow_jobs_side_effect({job.id: "not-a-list"}),
        ):
            response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "S230601ag")

    def test_row_building_new_style_metadata_pe_results_count(self):
        job = GWFlowJob.objects.create(sname="S230601ag", user=self.user)

        metadata = {
            "pe": {
                "results": [
                    {"uid": "a1", "analysts": [{"name": "Alice"}]},
                    {"uid": "a2", "analysts": [{"name": "Bob"}]},
                    {"uid": "a3"},
                ]
            }
        }
        result = _build_gwflow_result([job], metadata={job.id: metadata})

        rows = _build_gwflow_job_rows(result)

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["analysis_count"], len(parse_analyses(metadata)))

    def test_row_building_gwcloud_metadata_without_top_level_analyses(self):
        job = GWFlowJob.objects.create(sname="S230601ag", user=self.user)

        metadata = {"tgr": {"results": [{"uid": "t1"}]}}
        records = [
            {
                "_id": str(job.id),
                "_source": {"_gwcloud": {"job": {"name": "S230601ag"}}, "metadata": metadata},
            }
        ]
        result = {
            "jobs": {job.id: job},
            "records": records,
            "has_next": False,
            "page": 1,
            "page_size": 20,
        }

        rows = _build_gwflow_job_rows(result)

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["analysis_count"], len(parse_analyses(metadata)))

    def test_row_building_malformed_metadata_variants_count_as_zero(self):
        job = GWFlowJob.objects.create(sname="S230601ag", user=self.user)

        malformed_metadata = [
            {"pe": ["not-a-dict"]},
            "not-a-dict",
            42,
            None,
            {},
        ]
        for metadata in malformed_metadata:
            result = _build_gwflow_result([job], metadata={job.id: metadata})
            rows = _build_gwflow_job_rows(result)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["analysis_count"], 0)

    def test_row_building_non_list_results_does_not_crash(self):
        job = GWFlowJob.objects.create(sname="S230601ag", user=self.user)

        metadata = {"pe": {"results": "not-a-list"}}
        result = _build_gwflow_result([job], metadata={job.id: metadata})

        rows = _build_gwflow_job_rows(result)

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["analysis_count"], len(parse_analyses(metadata)))

    def test_empty_state(self):
        with mock.patch("bilbyui.views.list_gwflow_jobs", side_effect=_gwflow_jobs_side_effect()):
            response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No superevents yet.")

    def test_renders_event_id_values(self):
        event_id = EventID.objects.create(
            event_id="GW123456_123456",
            trigger_id="S123456a",
            nickname="GW123456",
            gps_time=12345678.1234,
        )
        GWFlowJob.objects.create(sname="S230601ag", user=self.user, event_id=event_id)
        GWFlowJob.objects.create(sname="S230602ag", user=self.user)

        with mock.patch("bilbyui.views.list_gwflow_jobs", side_effect=_gwflow_jobs_side_effect()):
            response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "GW123456_123456")
        self.assertContains(response, "S123456a")
        self.assertContains(response, "GW123456")
        self.assertContains(response, "No event IDs")

    def test_pruned_badge(self):
        GWFlowJob.objects.create(sname="S230601ag", user=self.user, is_pruned=True)

        with mock.patch("bilbyui.views.list_gwflow_jobs", side_effect=_gwflow_jobs_side_effect()):
            response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "badge-dark")
        self.assertContains(response, "pruned")

    def test_mirror_progress_badges(self):
        complete = GWFlowJob.objects.create(sname="S230601ag", user=self.user)
        pending = GWFlowJob.objects.create(sname="S230602ag", user=self.user)

        for i in range(2):
            GWFlowFile.objects.create(
                job=complete,
                analysis_uid=f"a{i}",
                path=f"p{i}",
                file_name=f"f{i}",
                uploaded=True,
            )
        GWFlowFile.objects.create(job=pending, analysis_uid="a0", path="p0", file_name="f0", uploaded=True)
        GWFlowFile.objects.create(job=pending, analysis_uid="a1", path="p1", file_name="f1", uploaded=False)

        with mock.patch("bilbyui.views.list_gwflow_jobs", side_effect=_gwflow_jobs_side_effect()):
            response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "badge-success")
        self.assertContains(response, "badge-warning")
        self.assertContains(response, "2 of 2 files uploaded")
        self.assertContains(response, "1 of 2 files uploaded, 1 pending")

    def test_invalid_page_and_time_range_default(self):
        with mock.patch("bilbyui.views.list_gwflow_jobs", side_effect=_gwflow_jobs_side_effect()) as mock_list:
            response = self.client.get(self.url, {"page": "abc", "time_range": "invalid"})

        self.assertEqual(response.status_code, 200)
        mock_list.assert_called_once_with(self.user, search="", library="", review_status="", time_range="all", page=1)

    def test_navbar_active_link(self):
        with mock.patch("bilbyui.views.list_gwflow_jobs", side_effect=_gwflow_jobs_side_effect()):
            response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'href="{reverse("bilbyui:gwflow_jobs")}"')
        self.assertContains(response, 'class="nav-link active"')

    def test_detail_missing_job_404(self):
        response = self.client.get(reverse("bilbyui:gwflow_job_detail", args=["S230601ag"]))

        self.assertEqual(response.status_code, 404)


class TestGWFlowJobsListFiltersAndPagination(BilbyTestCase):
    """View contract for the UX-4 search/filtering/pagination feature: the list
    context carries total, pagination window, active-filter chips, filter
    options and a retry URL that preserves every active param."""

    url = "/gwflow/"

    def setUp(self):
        self.authenticate()

    def _get(self, params=None, total=0, has_next=False):
        with (
            mock.patch(
                "bilbyui.views.list_gwflow_jobs",
                side_effect=_gwflow_jobs_side_effect(total=total, has_next=has_next),
            ) as mock_list,
            mock.patch(
                "bilbyui.views.list_gwflow_filter_options",
                return_value={
                    "libraries": {"values": ["lib-a", "lib-b"], "state": "ok"},
                    "review_statuses": {"values": ["reviewed", "pending"], "state": "ok"},
                },
            ) as mock_options,
        ):
            response = self.client.get(self.url, params or {})
        return response, mock_list, mock_options

    def _render_context(self, params=None, total=0, page_size=20, **kwargs):
        request = RequestFactory().get(self.url, params or {})
        request.user = self.user
        return _render_job_list(
            request,
            rows=[],
            has_next=False,
            total=total,
            page_size=page_size,
            jobs_list_url_name="bilbyui:gwflow_jobs",
            template_name="bilbyui/gwflow_jobs.html",
            fragment_template_name="bilbyui/_gwflow_job_list_fragment.html",
            list_target_id="gwflow-job-list",
            **kwargs,
        ).context_data

    def test_url_state_round_trip_all_params(self):
        GWFlowJob.objects.create(sname="S230601ag", user=self.user)
        response, mock_list, mock_options = self._get(
            {
                "search": "S2306* & co",
                "library": "cbc-workflow-o4a",
                "review": "reviewed",
                "time_range": "1d",
                "page": 3,
            },
            total=57,
        )

        self.assertEqual(response.status_code, 200)
        context = response.context
        self.assertEqual(context["search"], "S2306* & co")
        self.assertEqual(context["library"], "cbc-workflow-o4a")
        self.assertEqual(context["review"], "reviewed")
        self.assertEqual(context["time_range"], "1d")
        self.assertEqual(context["page"], 3)
        self.assertEqual(context["total"], 57)
        self.assertEqual(
            context["filter_options"],
            {
                "libraries": {"values": ["lib-a", "lib-b"], "state": "ok"},
                "review_statuses": {"values": ["reviewed", "pending"], "state": "ok"},
            },
        )
        mock_list.assert_called_once_with(
            self.user,
            search="S2306* & co",
            library="cbc-workflow-o4a",
            review_status="reviewed",
            time_range="1d",
            page=3,
        )
        mock_options.assert_called_once_with()

    def test_url_state_parameter_combination_matrix(self):
        GWFlowJob.objects.create(sname="S230601ag", user=self.user)
        combos = [
            {},
            {"search": "foo"},
            {"search": "foo", "library": "lib-a"},
            {"search": "foo", "library": "lib-a", "review": "reviewed"},
            {"search": "foo", "library": "lib-a", "review": "reviewed", "time_range": "1d"},
            {"search": "foo", "library": "lib-a", "review": "reviewed", "time_range": "1d", "page": 2},
            {"library": "lib-a", "review": "reviewed", "time_range": "1w", "page": 3},
        ]
        for params in combos:
            with self.subTest(params=params):
                with mock.patch("bilbyui.views.list_gwflow_jobs", side_effect=_gwflow_jobs_side_effect(total=60)):
                    response = self.client.get(self.url, params)
                self.assertEqual(response.status_code, 200)
                ctx = response.context
                self.assertEqual(ctx["search"], params.get("search", ""))
                self.assertEqual(ctx["library"], params.get("library", ""))
                self.assertEqual(ctx["review"], params.get("review", ""))
                self.assertEqual(ctx["time_range"], params.get("time_range", "all"))

    def test_url_state_round_trip_fragment(self):
        GWFlowJob.objects.create(sname="S230601ag", user=self.user)
        with (
            mock.patch(
                "bilbyui.views.list_gwflow_jobs",
                side_effect=_gwflow_jobs_side_effect(total=40),
            ) as mock_list,
            mock.patch(
                "bilbyui.views.list_gwflow_filter_options",
                return_value={
                    "libraries": {"values": ["lib-a"], "state": "ok"},
                    "review_statuses": {"values": ["reviewed"], "state": "ok"},
                },
            ),
        ):
            response = self.client.get(
                self.url,
                {"search": "foo", "library": "lib-a", "review": "reviewed", "time_range": "1w", "page": 2},
                HTTP_HX_REQUEST="true",
            )

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "<!doctype html>")
        context = response.context
        self.assertEqual(context["search"], "foo")
        self.assertEqual(context["library"], "lib-a")
        self.assertEqual(context["review"], "reviewed")
        self.assertEqual(context["time_range"], "1w")
        self.assertEqual(context["page"], 2)
        self.assertEqual(context["total"], 40)
        mock_list.assert_called_once_with(
            self.user,
            search="foo",
            library="lib-a",
            review_status="reviewed",
            time_range="1w",
            page=2,
        )

    def test_missing_page_resets_to_one(self):
        with mock.patch("bilbyui.views.list_gwflow_jobs", side_effect=_gwflow_jobs_side_effect()) as mock_list:
            response = self.client.get(self.url, {"search": "foo", "library": "lib-a"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["page"], 1)
        mock_list.assert_called_once_with(
            self.user, search="foo", library="lib-a", review_status="", time_range="all", page=1
        )

    def test_total_pages_and_page_range_windowed(self):
        context = self._render_context({"page": 5}, total=400, page_size=20)

        self.assertEqual(context["total_pages"], 20)
        self.assertEqual(context["page_range"], [3, 4, 5, 6, 7])

    def test_page_range_clamped_at_start(self):
        context = self._render_context({"page": 1}, total=400, page_size=20)

        self.assertEqual(context["total_pages"], 20)
        self.assertEqual(context["page_range"], [1, 2, 3])

    def test_page_range_clamped_at_end(self):
        context = self._render_context({"page": 20}, total=400, page_size=20)

        self.assertEqual(context["total_pages"], 20)
        self.assertEqual(context["page_range"], [18, 19, 20])

    def test_total_pages_at_least_one_when_no_results(self):
        context = self._render_context({}, total=0, page_size=20)

        self.assertEqual(context["total_pages"], 1)
        self.assertEqual(context["page_range"], [1])

    def test_total_pages_guards_zero_page_size(self):
        context = self._render_context({"page": 1}, total=100, page_size=0)

        self.assertEqual(context["total_pages"], 1)
        self.assertEqual(context["page_range"], [1])

    def test_active_filters_chips_and_reset(self):
        context = self._render_context(
            {"search": "foo", "library": "lib-a", "review": "reviewed", "time_range": "1d"},
            total=10,
        )

        active_filters = context["active_filters"]
        self.assertEqual(
            [f["label"] for f in active_filters],
            ["Search: foo", "Library: lib-a", "Review status: reviewed", "Updated: Past 24 hours"],
        )
        self.assertEqual(
            [f["param_name"] for f in active_filters],
            ["search", "library", "review", "time_range"],
        )
        self.assertEqual(
            [f["remove_label"] for f in active_filters],
            [
                "Remove search filter",
                "Remove library filter",
                "Remove review status filter",
                "Remove time filter",
            ],
        )

        search_chip = active_filters[0]
        self.assertEqual(
            search_chip["remove_url"],
            f"{reverse('bilbyui:gwflow_jobs')}?library=lib-a&review=reviewed&time_range=1d&page=1",
        )
        library_chip = active_filters[1]
        self.assertEqual(
            library_chip["remove_url"],
            f"{reverse('bilbyui:gwflow_jobs')}?search=foo&review=reviewed&time_range=1d&page=1",
        )
        time_chip = active_filters[3]
        self.assertEqual(
            time_chip["remove_url"],
            f"{reverse('bilbyui:gwflow_jobs')}?search=foo&library=lib-a&review=reviewed&page=1",
        )

        self.assertEqual(context["reset_url"], reverse("bilbyui:gwflow_jobs"))

    def test_active_filters_no_chips_when_no_filters(self):
        context = self._render_context({}, total=10)

        self.assertEqual(context["active_filters"], [])
        self.assertEqual(context["reset_url"], reverse("bilbyui:gwflow_jobs"))

    def test_time_range_all_produces_no_time_chip(self):
        context = self._render_context({"search": "foo", "time_range": "all"}, total=10)

        labels = [f["label"] for f in context["active_filters"]]
        self.assertEqual(labels, ["Search: foo"])
        self.assertNotIn("Updated", labels)

    def test_active_filters_quote_remove_url_values(self):
        context = self._render_context({"search": "S2306* & co", "time_range": "1d"}, total=10)

        search_chip = context["active_filters"][0]
        self.assertEqual(search_chip["remove_url"], f"{reverse('bilbyui:gwflow_jobs')}?time_range=1d&page=1")
        self.assertEqual(context["search"], "S2306* & co")

    def test_active_filters_remove_url_encodes_kept_values(self):
        context = self._render_context({"search": "S2306* & co", "library": "lib-a"}, total=10)

        library_chip = context["active_filters"][1]
        self.assertEqual(
            library_chip["remove_url"],
            f"{reverse('bilbyui:gwflow_jobs')}?search=S2306%2A%20%26%20co&page=1",
        )

    def test_retry_url_carries_all_params(self):
        context = self._render_context(
            {"search": "foo", "library": "lib-a", "review": "reviewed", "time_range": "1d", "page": 2},
            total=40,
        )

        self.assertEqual(
            context["retry_url"],
            f"{reverse('bilbyui:gwflow_jobs')}?page=2&search=foo&time_range=1d&library=lib-a&review=reviewed",
        )

    def test_retry_url_quotes_values(self):
        context = self._render_context({"search": "S2306* & co", "library": "a b", "page": 2}, total=40)

        self.assertEqual(
            context["retry_url"],
            f"{reverse('bilbyui:gwflow_jobs')}?page=2&search=S2306%2A%20%26%20co&time_range=all&library=a%20b",
        )

    def test_retry_url_omits_empty_library_and_review_status(self):
        context = self._render_context({"search": "foo", "page": 2}, total=40)

        self.assertEqual(
            context["retry_url"],
            f"{reverse('bilbyui:gwflow_jobs')}?page=2&search=foo&time_range=all",
        )

    def test_filter_options_passes_per_facet_values_and_states(self):
        """The per-facet {values, state} structure from the service is passed
        through to the template context unchanged, including independent
        ok/stale/unavailable states per facet."""
        per_facet = {
            "libraries": {"values": ["lib-a", "lib-b"], "state": "ok"},
            "review_statuses": {"values": ["reviewed"], "state": "stale"},
        }
        with (
            mock.patch("bilbyui.views.list_gwflow_jobs", side_effect=_gwflow_jobs_side_effect(total=5)),
            mock.patch("bilbyui.views.list_gwflow_filter_options", return_value=per_facet),
        ):
            response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["filter_options"], per_facet)

    def test_filter_options_default_when_none(self):
        context = self._render_context({}, total=10, filter_options=None)

        self.assertEqual(
            context["filter_options"],
            {
                "libraries": {"values": [], "state": "unavailable"},
                "review_statuses": {"values": [], "state": "unavailable"},
            },
        )

    def test_filter_options_fallback_when_service_raises(self):
        with (
            mock.patch(
                "bilbyui.views.list_gwflow_jobs",
                side_effect=_gwflow_jobs_side_effect(total=5),
            ),
            mock.patch(
                "bilbyui.views.list_gwflow_filter_options",
                side_effect=elasticsearch.exceptions.ConnectionError("es down"),
            ),
        ):
            response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.context["filter_options"],
            {
                "libraries": {"values": [], "state": "unavailable"},
                "review_statuses": {"values": [], "state": "unavailable"},
            },
        )

    def test_gwflow_jobs_view_passes_library_and_review_status(self):
        with (
            mock.patch(
                "bilbyui.views.list_gwflow_jobs",
                side_effect=_gwflow_jobs_side_effect(total=5),
            ) as mock_list,
            mock.patch(
                "bilbyui.views.list_gwflow_filter_options",
                return_value={
                    "libraries": {"values": [], "state": "ok"},
                    "review_statuses": {"values": [], "state": "ok"},
                },
            ),
        ):
            response = self.client.get(self.url, {"library": "cbc-workflow-o4a", "review": "reviewed"})

        self.assertEqual(response.status_code, 200)
        mock_list.assert_called_once_with(
            self.user,
            search="",
            library="cbc-workflow-o4a",
            review_status="reviewed",
            time_range="all",
            page=1,
        )
        self.assertEqual(response.context["library"], "cbc-workflow-o4a")
        self.assertEqual(response.context["review"], "reviewed")

    def test_fragment_title_renders_page_number_and_prefix(self):
        GWFlowJob.objects.create(sname="S230601ag", user=self.user)
        with mock.patch("bilbyui.views.list_gwflow_jobs", side_effect=_gwflow_jobs_side_effect(total=40)):
            response = self.client.get(self.url, {"page": 2}, HTTP_HX_REQUEST="true")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'data-document-title="GWFlow — page 2 — GWCloud"')

    def test_fragment_title_omits_page_number_on_first_page(self):
        GWFlowJob.objects.create(sname="S230601ag", user=self.user)
        with mock.patch("bilbyui.views.list_gwflow_jobs", side_effect=_gwflow_jobs_side_effect()):
            response = self.client.get(self.url, HTTP_HX_REQUEST="true")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'data-document-title="GWFlow — GWCloud"')
        self.assertNotContains(response, "<title>GWFlow — page 1 — GWCloud</title>")

    def test_full_page_title_includes_page_number_when_greater_than_one(self):
        GWFlowJob.objects.create(sname="S230601ag", user=self.user)
        with mock.patch("bilbyui.views.list_gwflow_jobs", side_effect=_gwflow_jobs_side_effect(total=40)):
            response = self.client.get(self.url, {"page": 2})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "<title>GWFlow — page 2 — GWCloud</title>")

    def test_full_page_title_omits_page_number_on_first_page(self):
        GWFlowJob.objects.create(sname="S230601ag", user=self.user)
        with mock.patch("bilbyui.views.list_gwflow_jobs", side_effect=_gwflow_jobs_side_effect()):
            response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "<title>GWFlow — GWCloud</title>")
        self.assertNotContains(response, "<title>GWFlow — page 1 — GWCloud</title>")


class TestGWFlowPresentationFields(BilbyTestCase):
    """UX-5 presentation fields on _build_gwflow_job_rows rows."""

    def setUp(self):
        self.authenticate()

    def test_files_text_states(self):
        self.assertEqual(_files_text(0, 0, 0), "No files")
        self.assertEqual(_files_text(0, 6, 6), "0 of 6 files uploaded, 6 pending")
        self.assertEqual(_files_text(4, 6, 2), "4 of 6 files uploaded, 2 pending")
        self.assertEqual(_files_text(6, 6, 0), "6 of 6 files uploaded")

    def test_row_contains_presentation_fields(self):
        event_id = EventID.objects.create(
            event_id="GW123456_123456",
            trigger_id="S123456a",
            nickname="GW123456",
            gps_time=12345678.1234,
        )
        job = GWFlowJob.objects.create(sname="S230601ag", user=self.user, event_id=event_id)
        for i in range(3):
            GWFlowFile.objects.create(job=job, analysis_uid=f"a{i}", path=f"p{i}", file_name=f"f{i}", uploaded=(i < 2))

        jobs = list(GWFlowJob.objects.select_related("event_id").order_by("id"))
        rows = _build_gwflow_job_rows(_build_gwflow_result(jobs))

        self.assertEqual(len(rows), 1)
        row = rows[0]
        for field in ("event_id_all", "event_id_display", "event_id_extra", "files_text"):
            self.assertIn(field, row)

        event_ids = ["GW123456_123456", "S123456a", "GW123456"]
        self.assertEqual(row["event_id_all"], event_ids)
        self.assertEqual(row["event_id_display"], event_ids[:2])
        self.assertEqual(row["event_id_extra"], event_ids[2:])
        self.assertEqual(row["files_text"], "2 of 3 files uploaded, 1 pending")

    def test_event_id_extra_no_overlap_with_display(self):
        event_id = EventID.objects.create(
            event_id="GW1",
            trigger_id="S2",
            nickname="N3",
            gps_time=12345678.1234,
        )
        GWFlowJob.objects.create(sname="S230601ag", user=self.user, event_id=event_id)

        jobs = list(GWFlowJob.objects.select_related("event_id").order_by("id"))
        rows = _build_gwflow_job_rows(_build_gwflow_result(jobs))

        row = rows[0]
        self.assertEqual(row["event_id_extra"], ["N3"])
        self.assertNotIn("N3", row["event_id_display"])
        self.assertEqual(set(row["event_id_display"]) & set(row["event_id_extra"]), set())

    def test_query_count_constant_across_row_counts(self):
        for count in (1, 20, 100):
            GWFlowJob.objects.all().delete()
            for i in range(count):
                job = GWFlowJob.objects.create(sname=f"S{i:08d}", user=self.user)
                GWFlowFile.objects.create(job=job, analysis_uid="a", path="p", file_name="f", uploaded=True)

            jobs = list(GWFlowJob.objects.order_by("id"))
            result = _build_gwflow_result(jobs, page_size=count)

            with self.assertNumQueries(1):
                rows = _build_gwflow_job_rows(result)

            self.assertEqual(len(rows), count)


class _VisibleLiveRegionCounter(HTMLParser):
    """Count visible live regions (role=status + role=alert) in rendered HTML.

    The GWFlow list page carries a persistent loading-indicator sibling that is
    ``hidden`` unless a request is in flight; a hidden live region is not an
    active announcement, so it must not count towards the one-per-branch
    budget.
    """

    def __init__(self):
        super().__init__()
        self._stack = []
        self.count = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self._stack.append("hidden" in attrs)
        if not any(self._stack) and attrs.get("role") in ("status", "alert"):
            self.count += 1

    def handle_endtag(self, tag):
        if self._stack:
            self._stack.pop()


def _visible_live_region_count(html):
    parser = _VisibleLiveRegionCounter()
    parser.feed(html)
    return parser.count


class TestGWFlowResultsSemantics(BilbyTestCase):
    """UX-5 semantic table + event-id disclosure render contract (issue #52).

    Renders the list page (services mocked as in TestGWFlowJobsListView) and
    the data-agnostic _event_id_disclosure.html partial directly so the
    100-event criterion can be exercised at the component level.
    """

    url = "/gwflow/"

    def setUp(self):
        self.authenticate()
        # Deterministic filter options: in a no-Elasticsearch test env the real
        # service reports degraded (unavailable) facets, which renders the
        # degraded-facet role=alert as a second visible live region and makes
        # the one-per-branch budget environment/order-dependent. Mock healthy
        # options so the live-region assertions are stable (FRONTEND-BIBLE §5).
        filter_options_patcher = mock.patch(
            "bilbyui.views.list_gwflow_filter_options",
            return_value={
                "libraries": {"values": ["lib1", "lib2"], "state": "ok"},
                "review_statuses": {"values": ["approved", "reviewed"], "state": "ok"},
            },
        )
        self.addCleanup(filter_options_patcher.stop)
        filter_options_patcher.start()

    def _render_disclosure(self, node):
        return get_template("bilbyui/_event_id_disclosure.html").render({"node": node})

    def _render_fragment(self, service_state="ok", rows=None, total=0, **kwargs):
        request = RequestFactory().get(self.url, HTTP_HX_REQUEST="true")
        request.user = self.user
        return (
            _render_job_list(
                request,
                rows=rows or [],
                has_next=False,
                total=total,
                page_size=20,
                jobs_list_url_name="bilbyui:gwflow_jobs",
                template_name="bilbyui/gwflow_jobs.html",
                fragment_template_name="bilbyui/_gwflow_job_list_fragment.html",
                list_target_id="gwflow-job-list",
                service_state=service_state,
                **kwargs,
            )
            .render()
            .content.decode()
        )

    def _state_result(self, state, total=0):
        return {
            "jobs": {},
            "records": [],
            "has_next": False,
            "page": 1,
            "page_size": 20,
            "total": total,
            "state": state,
        }

    def test_semantic_table_structure(self):
        GWFlowJob.objects.create(sname="S230601ag", user=self.user)
        with mock.patch("bilbyui.views.list_gwflow_jobs", side_effect=_gwflow_jobs_side_effect()):
            response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "<table")
        self.assertContains(response, "<thead")
        self.assertContains(response, 'scope="col"')
        self.assertContains(response, "<tbody")
        self.assertContains(response, '<tr class="result-row">')
        self.assertContains(response, '<th scope="col">Event IDs</th>')
        self.assertContains(response, '<th scope="col" class="col-action">Action</th>')

    def test_event_ids_zero(self):
        html = self._render_disclosure({"id": 1, "event_id_all": [], "event_id_display": [], "event_id_extra": []})
        self.assertIn("No event IDs", html)
        self.assertNotIn("event-id-toggle", html)

    def test_event_ids_one(self):
        html = self._render_disclosure(
            {"id": 1, "event_id_all": ["A"], "event_id_display": ["A"], "event_id_extra": []}
        )
        self.assertIn("A", html)
        self.assertNotIn("event-id-toggle", html)

    def test_event_ids_two(self):
        html = self._render_disclosure(
            {"id": 1, "event_id_all": ["A", "B"], "event_id_display": ["A", "B"], "event_id_extra": []}
        )
        self.assertIn("A", html)
        self.assertIn("B", html)
        self.assertNotIn("event-id-toggle", html)

    def test_event_ids_three_collapsed_shows_first_two(self):
        html = self._render_disclosure(
            {"id": 1, "event_id_all": ["A", "B", "C"], "event_id_display": ["A", "B"], "event_id_extra": ["C"]}
        )
        self.assertIn("A", html)
        self.assertIn("B", html)
        self.assertIn("+1 more", html)
        self.assertIn('aria-controls="event-ids-1"', html)
        self.assertIn('id="event-ids-1"', html)
        self.assertIn('<span id="event-ids-1" class="event-id-extra" hidden>', html)

    def test_event_ids_100_collapsed_expanded_no_duplicates(self):
        ids = [f"ID{i}" for i in range(100)]
        node = {"id": 7, "event_id_all": ids, "event_id_display": ids[:2], "event_id_extra": ids[2:]}
        html = self._render_disclosure(node)

        self.assertIn("ID0", html)
        self.assertIn("ID1", html)
        self.assertIn("+98 more", html)
        self.assertIn('aria-controls="event-ids-7"', html)

        start = html.index('id="event-ids-7"')
        extra_region = html[start:]
        hidden_ids = re.findall(r'<span class="event-id">(ID\d+)</span>', extra_region)
        self.assertEqual(len(hidden_ids), 98, "expanded block must hold exactly IDs 3..N")
        self.assertEqual(len(set(hidden_ids)), 98, "expanded block must not duplicate IDs")
        self.assertEqual(set(hidden_ids), {f"ID{i}" for i in range(2, 100)})
        self.assertNotIn("ID0", hidden_ids)
        self.assertNotIn("ID1", hidden_ids)

    def test_disclosure_aria_controls_unique_and_resolve(self):
        for i in range(3):
            event_id = EventID.objects.create(
                event_id=f"GW{i}_a",
                trigger_id=f"S{i}b",
                nickname=f"N{i}c",
                gps_time=12345678.1234,
            )
            GWFlowJob.objects.create(sname=f"S2306{i:02d}ag", user=self.user, event_id=event_id)

        with mock.patch("bilbyui.views.list_gwflow_jobs", side_effect=_gwflow_jobs_side_effect()):
            response = self.client.get(self.url)

        html = response.content.decode()
        controls = re.findall(r'aria-controls="(event-ids-\d+)"', html)
        self.assertEqual(len(controls), 3, "one disclosure per row")
        self.assertEqual(len(set(controls)), 3, "aria-controls must be unique across rows")
        for control in controls:
            self.assertEqual(
                len(re.findall(rf'id="{re.escape(control)}"', html)),
                1,
                f"{control} must resolve to exactly one element",
            )

    def test_renders_file_state_texts(self):
        GWFlowJob.objects.create(sname="S000000ag", user=self.user)
        job06 = GWFlowJob.objects.create(sname="S000001ag", user=self.user)
        for i in range(6):
            GWFlowFile.objects.create(job=job06, analysis_uid=f"a{i}", path=f"p{i}", file_name=f"f{i}", uploaded=False)
        job46 = GWFlowJob.objects.create(sname="S000002ag", user=self.user)
        for i in range(6):
            GWFlowFile.objects.create(
                job=job46, analysis_uid=f"a{i}", path=f"p{i}", file_name=f"f{i}", uploaded=(i < 4)
            )
        job66 = GWFlowJob.objects.create(sname="S000003ag", user=self.user)
        for i in range(6):
            GWFlowFile.objects.create(job=job66, analysis_uid=f"a{i}", path=f"p{i}", file_name=f"f{i}", uploaded=True)

        with mock.patch("bilbyui.views.list_gwflow_jobs", side_effect=_gwflow_jobs_side_effect()):
            response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No files")
        self.assertContains(response, "0 of 6 files uploaded, 6 pending")
        self.assertContains(response, "4 of 6 files uploaded, 2 pending")
        self.assertContains(response, "6 of 6 files uploaded")

    def test_content_branch_single_live_region(self):
        GWFlowJob.objects.create(sname="S230601ag", user=self.user)
        with mock.patch("bilbyui.views.list_gwflow_jobs", side_effect=_gwflow_jobs_side_effect()):
            response = self.client.get(self.url)
        self.assertEqual(_visible_live_region_count(response.content.decode()), 1)

    def test_empty_branch_single_live_region(self):
        with mock.patch("bilbyui.views.list_gwflow_jobs", side_effect=_gwflow_jobs_side_effect()):
            response = self.client.get(self.url)
        self.assertEqual(_visible_live_region_count(response.content.decode()), 1)

    def _assert_failure_live_regions(self, response):
        html = response.content.decode()
        self.assertEqual(html.count('role="status"'), 1)
        self.assertEqual(html.count('role="alert"'), 1)
        status = re.search(
            r'<p[^>]*id="gwflow-results-status"[^>]*>(.*?)</p>',
            html,
            re.S,
        )
        self.assertIsNotNone(status)
        self.assertEqual(status.group(1).strip(), "")

    def test_error_branch_single_live_region(self):
        with mock.patch("bilbyui.views.list_gwflow_jobs", side_effect=lambda user, **kw: self._state_result("down")):
            response = self.client.get(self.url)
        self._assert_failure_live_regions(response)

    def test_invalid_branch_single_live_region(self):
        with mock.patch("bilbyui.views.list_gwflow_jobs", side_effect=lambda user, **kw: self._state_result("invalid")):
            response = self.client.get(self.url)
        self._assert_failure_live_regions(response)

    def test_loading_branch_single_live_region(self):
        with mock.patch("bilbyui.views.list_gwflow_jobs", side_effect=_gwflow_jobs_side_effect()):
            response = self.client.get(self.url)
        html = response.content.decode()
        region_position = html.index('id="gwflow-results-region"')
        indicator_position = html.index('id="gwflow-loading-indicator"')
        inner_position = html.index('id="gwflow-job-list"')
        self.assertLess(region_position, indicator_position)
        self.assertLess(indicator_position, inner_position)
        indicator = re.search(
            r'<span[^>]*id="gwflow-loading-indicator"[^>]*>(.*?)</span>\s*</span>',
            html,
            re.S,
        )
        self.assertIsNotNone(indicator)
        self.assertNotIn('role="status"', indicator.group(0))
        self.assertNotIn('role="alert"', indicator.group(0))
        self.assertNotIn("aria-live", indicator.group(0))
        self.assertIn('id="gwflow-results-status"', html)
        self.assertNotIn('id="gwflow-job-list-loading"', html)
