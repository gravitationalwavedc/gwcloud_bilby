import uuid
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from adacs_sso_plugin.constants import AUTHENTICATION_METHODS
from django.test import override_settings
from django.urls import reverse

from bilbyui.models import GWFlowFile, GWFlowJob
from bilbyui.tests.testcases import BilbyTestCase


@override_settings(EMBARGO_START_TIME=100.0)
class GWFlowDownloadTestCase(BilbyTestCase):
    def setUp(self):
        super().setUp()
        self.user = self.create_user()
        self.temp_dir = TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)

    def test_file_download_gwflow_file_success(self):
        """Test downloading a fully mirrored GWFlowFile for an authorized user."""
        with override_settings(GWFLOW_FILE_UPLOAD_DIR=self.temp_dir.name):
            job = GWFlowJob.objects.create(
                sname="S230601ag_success",
                user=self.user,
            )
            gwflow_file = GWFlowFile.objects.create(
                job=job,
                analysis_uid="",
                path="outdir/data.h5",
                file_name="data.h5",
                uploaded=True,
            )

            # Create file on disk at GWFLOW_FILE_UPLOAD_DIR / job.id / file.id
            job_file_dir = Path(self.temp_dir.name) / str(job.id)
            job_file_dir.mkdir(parents=True, exist_ok=True)
            file_disk_path = job_file_dir / str(gwflow_file.id)
            file_disk_path.write_bytes(b"binary file content")

            # Request download using download_token
            response = self.client.get(f"/file_download/?fileId={gwflow_file.download_token}")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(b"".join(response.streaming_content), b"binary file content")
            self.assertIn('filename="data.h5"', response.headers.get("Content-Disposition", ""))

    def test_file_download_gwflow_file_pruned_job_returns_404(self):
        """Test a fully mirrored file for a pruned job returns 404."""
        with override_settings(GWFLOW_FILE_UPLOAD_DIR=self.temp_dir.name):
            job = GWFlowJob.objects.create(
                sname="S230601ag_pruned",
                user=self.user,
                is_pruned=True,
            )
            gwflow_file = GWFlowFile.objects.create(
                job=job,
                analysis_uid="",
                path="outdir/data.h5",
                file_name="data.h5",
                uploaded=True,
            )

            job_file_dir = Path(self.temp_dir.name) / str(job.id)
            job_file_dir.mkdir(parents=True, exist_ok=True)
            (job_file_dir / str(gwflow_file.id)).write_bytes(b"pruned data")

            response = self.client.get(f"/file_download/?fileId={gwflow_file.download_token}")
            self.assertEqual(response.status_code, 404)

    def test_named_gwflow_file_download_route(self):
        """Test the named gwflow_file_download route serves a fully mirrored file."""
        with override_settings(GWFLOW_FILE_UPLOAD_DIR=self.temp_dir.name):
            job = GWFlowJob.objects.create(
                sname="S230601ag_named",
                user=self.user,
            )
            gwflow_file = GWFlowFile.objects.create(
                job=job,
                analysis_uid="",
                path="outdir/data.h5",
                file_name="data.h5",
                uploaded=True,
            )
            job_file_dir = Path(self.temp_dir.name) / str(job.id)
            job_file_dir.mkdir(parents=True, exist_ok=True)
            (job_file_dir / str(gwflow_file.id)).write_bytes(b"named route data")

            url = reverse("bilbyui:gwflow_file_download", args=[gwflow_file.download_token])
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(b"".join(response.streaming_content), b"named route data")

    def test_named_gwflow_file_download_unuploaded_returns_404(self):
        """Test the named route returns 404 for an unmirrored file."""
        with override_settings(GWFLOW_FILE_UPLOAD_DIR=self.temp_dir.name):
            job = GWFlowJob.objects.create(
                sname="S230601ag_named_pending",
                user=self.user,
            )
            gwflow_file = GWFlowFile.objects.create(
                job=job,
                analysis_uid="",
                path="outdir/data.h5",
                file_name="data.h5",
                uploaded=False,
            )
            url = reverse("bilbyui:gwflow_file_download", args=[gwflow_file.download_token])
            response = self.client.get(url)
            self.assertEqual(response.status_code, 404)

    def test_file_download_gwflow_file_unuploaded_returns_404(self):
        """Test download fails with 404 when uploaded=False."""
        with override_settings(GWFLOW_FILE_UPLOAD_DIR=self.temp_dir.name):
            job = GWFlowJob.objects.create(
                sname="S230601ag_unuploaded",
                user=self.user,
            )
            gwflow_file = GWFlowFile.objects.create(
                job=job,
                analysis_uid="",
                path="outdir/data.h5",
                file_name="data.h5",
                uploaded=False,
            )

            job_file_dir = Path(self.temp_dir.name) / str(job.id)
            job_file_dir.mkdir(parents=True, exist_ok=True)
            file_disk_path = job_file_dir / str(gwflow_file.id)
            file_disk_path.write_bytes(b"some content")

            response = self.client.get(f"/file_download/?fileId={gwflow_file.download_token}")
            self.assertEqual(response.status_code, 404)

    def test_file_download_gwflow_file_missing_disk_file_returns_404(self):
        """Test download fails with 404 when uploaded=True but file is missing on disk."""
        with override_settings(GWFLOW_FILE_UPLOAD_DIR=self.temp_dir.name):
            job = GWFlowJob.objects.create(
                sname="S230601ag_missing_disk",
                user=self.user,
            )
            gwflow_file = GWFlowFile.objects.create(
                job=job,
                analysis_uid="",
                path="outdir/data.h5",
                file_name="data.h5",
                uploaded=True,
            )

            response = self.client.get(f"/file_download/?fileId={gwflow_file.download_token}")
            self.assertEqual(response.status_code, 404)

    def test_file_download_gwflow_file_directory_on_disk_returns_404(self):
        """Test download fails with 404 when the disk path resolves to a directory."""
        with override_settings(GWFLOW_FILE_UPLOAD_DIR=self.temp_dir.name):
            job = GWFlowJob.objects.create(
                sname="S230601ag_directory",
                user=self.user,
            )
            gwflow_file = GWFlowFile.objects.create(
                job=job,
                analysis_uid="",
                path="outdir/data.h5",
                file_name="data.h5",
                uploaded=True,
            )

            job_file_dir = Path(self.temp_dir.name) / str(job.id)
            job_file_dir.mkdir(parents=True, exist_ok=True)
            (job_file_dir / str(gwflow_file.id)).mkdir()

            response = self.client.get(f"/file_download/?fileId={gwflow_file.download_token}")
            self.assertEqual(response.status_code, 404)

    def test_file_download_gwflow_file_visibility_matrix(self):
        """Test trigger-time visibility across authentication states."""
        with override_settings(GWFLOW_FILE_UPLOAD_DIR=self.temp_dir.name):
            job_ligo = GWFlowJob.objects.create(
                sname="S230601ag_ligo",
                user=self.user,
                trigger_time=100.0,
            )
            file_ligo = GWFlowFile.objects.create(
                job=job_ligo,
                analysis_uid="",
                path="outdir/ligo.h5",
                file_name="ligo.h5",
                uploaded=True,
            )
            ligo_dir = Path(self.temp_dir.name) / str(job_ligo.id)
            ligo_dir.mkdir(parents=True, exist_ok=True)
            (ligo_dir / str(file_ligo.id)).write_bytes(b"ligo data")

            job_public = GWFlowJob.objects.create(
                sname="S230601ag_public",
                user=self.user,
                trigger_time=99.0,
            )
            file_public = GWFlowFile.objects.create(
                job=job_public,
                analysis_uid="",
                path="outdir/public.h5",
                file_name="public.h5",
                uploaded=True,
            )
            public_dir = Path(self.temp_dir.name) / str(job_public.id)
            public_dir.mkdir(parents=True, exist_ok=True)
            (public_dir / str(file_public.id)).write_bytes(b"public data")

            # 1. Non-LIGO user (e.g. password auth default in create_user)
            non_ligo_user = self.create_user(id=10, authentication_method=AUTHENTICATION_METHODS["PASSWORD"])
            self.authenticate(user=non_ligo_user)

            # Non-LIGO user downloading embargoed file -> 404
            resp_ligo = self.client.get(f"/file_download/?fileId={file_ligo.download_token}")
            self.assertEqual(resp_ligo.status_code, 404)

            # Non-LIGO user downloading public -> 200
            resp_pub = self.client.get(f"/file_download/?fileId={file_public.download_token}")
            self.assertEqual(resp_pub.status_code, 200)

            # 2. LIGO authenticated user
            ligo_user = self.create_user(id=11, authentication_method=AUTHENTICATION_METHODS["LIGO_SHIBBOLETH"])
            self.authenticate(user=ligo_user)

            # LIGO user downloading embargoed file -> 200
            resp_ligo_ok = self.client.get(f"/file_download/?fileId={file_ligo.download_token}")
            self.assertEqual(resp_ligo_ok.status_code, 200)
            self.assertEqual(b"".join(resp_ligo_ok.streaming_content), b"ligo data")

            # LIGO user downloading public -> 200
            resp_pub_ok = self.client.get(f"/file_download/?fileId={file_public.download_token}")
            self.assertEqual(resp_pub_ok.status_code, 200)

            # 3. Anonymous unauthenticated user
            self.client.logout()
            resp_anon_ligo = self.client.get(f"/file_download/?fileId={file_ligo.download_token}")
            self.assertEqual(resp_anon_ligo.status_code, 404)

            resp_anon_pub = self.client.get(f"/file_download/?fileId={file_public.download_token}")
            self.assertEqual(resp_anon_pub.status_code, 200)

    def test_file_download_invalid_token_returns_404(self):
        """Test non-existent or invalid UUID token returns 404 fallthrough."""
        random_token = uuid.uuid4()
        response = self.client.get(f"/file_download/?fileId={random_token}")
        self.assertEqual(response.status_code, 404)

        invalid_token = "invalid-uuid-string"
        response = self.client.get(f"/file_download/?fileId={invalid_token}")
        self.assertEqual(response.status_code, 404)

    def test_named_gwflow_file_download_embargoed_returns_404(self):
        """The named route denies a currently embargoed GWFlow owner."""
        with override_settings(GWFLOW_FILE_UPLOAD_DIR=self.temp_dir.name):
            job = GWFlowJob.objects.create(
                sname="S230601ag_embargoed",
                user=self.user,
                trigger_time=100.0,
            )
            gwflow_file = GWFlowFile.objects.create(
                job=job,
                analysis_uid="",
                path="outdir/data.h5",
                file_name="data.h5",
                uploaded=True,
            )
            job_file_dir = Path(self.temp_dir.name) / str(job.id)
            job_file_dir.mkdir(parents=True, exist_ok=True)
            (job_file_dir / str(gwflow_file.id)).write_bytes(b"ligo data")

            non_ligo_user = self.create_user(id=12, authentication_method=AUTHENTICATION_METHODS["GOOGLE"])
            self.authenticate(user=non_ligo_user)

            url = reverse("bilbyui:gwflow_file_download", args=[gwflow_file.download_token])
            response = self.client.get(url)
            self.assertEqual(response.status_code, 404)

    @staticmethod
    def response_triple(response):
        return response.status_code, response.content, sorted(response.headers.items())

    def test_stale_gwflow_token_reauthorizes_before_file_work(self):
        with override_settings(GWFLOW_FILE_UPLOAD_DIR=self.temp_dir.name):
            job = GWFlowJob.objects.create(
                sname="S230601ag_stale",
                user=self.user,
                trigger_time=99.0,
            )
            gwflow_file = GWFlowFile.objects.create(
                job=job,
                analysis_uid="",
                path="outdir/known-gwflow.h5",
                file_name="known-gwflow.h5",
                uploaded=True,
            )

            GWFlowJob.objects.filter(pk=job.pk).update(trigger_time=100.0)

            with (
                patch("bilbyui.views.Path") as path_probe,
                patch("bilbyui.views._file_response") as file_response,
            ):
                denied = self.client.get(f"/file_download/?fileId={gwflow_file.download_token}")

            missing = self.client.get(f"/file_download/?fileId={uuid.uuid4()}")
            self.assertEqual(
                self.response_triple(denied),
                self.response_triple(missing),
            )
            self.assertNotIn("Content-Disposition", denied.headers)
            self.assertNotIn(b"known-gwflow.h5", denied.content)
            path_probe.assert_not_called()
            file_response.assert_not_called()

    def test_named_stale_gwflow_token_denial_matches_missing(self):
        job = GWFlowJob.objects.create(
            sname="S230601ag_named_stale",
            user=self.user,
            trigger_time=99.0,
        )
        gwflow_file = GWFlowFile.objects.create(
            job=job,
            analysis_uid="",
            path="outdir/named-secret.h5",
            file_name="named-secret.h5",
            uploaded=True,
        )
        GWFlowJob.objects.filter(pk=job.pk).update(trigger_time=100.0)

        with (
            patch("bilbyui.views.Path") as path_probe,
            patch("bilbyui.views._file_response") as file_response,
        ):
            denied = self.client.get(
                reverse(
                    "bilbyui:gwflow_file_download",
                    args=[gwflow_file.download_token],
                )
            )
            missing = self.client.get(reverse("bilbyui:gwflow_file_download", args=[uuid.uuid4()]))

        self.assertEqual(self.response_triple(denied), self.response_triple(missing))
        self.assertNotIn("Content-Disposition", denied.headers)
        path_probe.assert_not_called()
        file_response.assert_not_called()
