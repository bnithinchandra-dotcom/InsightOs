import copy
import hashlib
import json
import os
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from tests.auth_support import authenticate_as, authenticated_client
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
import pyarrow as pa
import pyarrow.parquet as pq

from app.database import Base
from app.models import (
    Conversation,
    Dataset,
    DatasetFile,
    EDAAnalysis,
    PreprocessingExecution,
    Project,
    User,
)
from app import main, normalization, eda, preprocessing
from app.agent.data_cleaning import discover_cleaned_file_id


class MissingObject(Exception):
    def __init__(self, code: str):
        self.code = code


class FakeStorage:
    def __init__(self):
        self.objects = {}

    def bucket_exists(self, _bucket):
        return any(bucket == _bucket for bucket, _key in self.objects)

    def make_bucket(self, _bucket):
        return None

    def stat_object(self, bucket, key):
        try:
            stored = self.objects[(bucket, key)]
        except KeyError:
            raise MissingObject("NoSuchKey") from None
        return SimpleNamespace(
            size=len(stored["content"]),
            metadata=(
                {"x-amz-meta-sha256": stored["metadata"]["sha256"]}
                if "sha256" in stored["metadata"]
                else {}
            ),
        )

    def get_object(self, bucket, key):
        try:
            return BytesIO(self.objects[(bucket, key)]["content"])
        except KeyError:
            raise MissingObject("NoSuchKey") from None

    def put_object(
        self,
        bucket,
        key,
        stream,
        _size,
        content_type=None,
        metadata=None,
    ):
        self.objects[(bucket, key)] = {
            "content": stream.read(),
            "content_type": content_type,
            "metadata": metadata or {},
        }

    def remove_object(self, bucket, key):
        self.objects.pop((bucket, key), None)

    def list_objects(self, bucket, prefix, recursive):
        del recursive
        return [
            SimpleNamespace(object_name=key)
            for object_bucket, key in self.objects
            if object_bucket == bucket and key.startswith(prefix)
        ]

    def remove_objects(self, bucket, objects):
        for obj in objects:
            self.remove_object(bucket, obj.name)
        return []


class PreprocessingApiTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )

        def enable_foreign_keys(connection, _record):
            cursor = connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        event.listen(self.engine, "connect", enable_foreign_keys)
        Base.metadata.create_all(self.engine)
        self.session_factory = sessionmaker(bind=self.engine, expire_on_commit=False)
        session = self.session_factory()
        user = User(email="prep-test@example.invalid")
        session.add(user)
        session.flush()
        project = Project(name="Prep Test Project", user_id=user.id)
        session.add(project)
        session.flush()
        dataset = Dataset(
            name="Prep Test Dataset",
            project_id=project.id,
            status="Created",
        )
        session.add(dataset)
        session.commit()
        self.project_id = project.id
        self.dataset_id = dataset.id
        self.user_id = user.id
        session.close()

        self.storage = FakeStorage()
        self.storage.make_bucket("insightos-raw")
        self.storage.make_bucket("insightos-processed")

        self.held_locks = set()

        def acquire_upload_lock(session, connection, dataset_id, key):
            self.assertIs(session.get_bind(), connection)
            lock_name = f"{dataset_id}:{key}"
            if lock_name in self.held_locks:
                return None
            self.held_locks.add(lock_name)
            return lock_name

        def release_upload_lock(session, connection, lock_id):
            self.assertIs(session.get_bind(), connection)
            self.held_locks.discard(lock_id)

        self.client_patches = [
            patch.object(main, "SessionLocal", self.session_factory),
            patch.object(
                main,
                "_try_acquire_upload_lock",
                side_effect=acquire_upload_lock,
            ),
            patch.object(
                main,
                "_release_upload_lock",
                side_effect=release_upload_lock,
            ),
            patch.object(main, "get_storage_client", return_value=self.storage),
            patch.object(main, "S3Error", MissingObject),
            patch.object(normalization, "S3Error", MissingObject),
            patch.object(eda, "S3Error", MissingObject),
            patch.dict(
                "os.environ",
                {
                    "MINIO_RAW_BUCKET": "insightos-raw",
                    "MINIO_PROCESSED_BUCKET": "insightos-processed",
                },
            ),
        ]
        for item in self.client_patches:
            item.start()
        self.client = authenticated_client(self, main.app)

    def tearDown(self):
        for item in reversed(self.client_patches):
            item.stop()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def _setup_normalized_file(self, table=None):
        if table is None:
            table = pa.table(
                {
                    "a": pa.array([1, 2, 3, 4], type=pa.int64()),
                    "b": pa.array([10.0, 20.0, 30.0, 40.0], type=pa.float64()),
                    "c": pa.array(["  alpha ", "beta  ", "  gamma  ", "delta"], type=pa.string()),
                }
            )
        buf = BytesIO()
        pq.write_table(table, buf)
        parquet_bytes = buf.getvalue()

        upload = self.client.post(
            f"/api/v1/datasets/{self.dataset_id}/files",
            files={"file": ("test.parquet", parquet_bytes, "application/vnd.apache.parquet")},
        )
        self.assertEqual(upload.status_code, 201, upload.text)
        file_id = upload.json()["file"]["id"]
        normalized = self.client.post(
            f"/api/v1/datasets/{self.dataset_id}/files/{file_id}/normalize"
        )
        self.assertEqual(normalized.status_code, 200, normalized.text)
        return file_id

    def test_list_preprocessing_operations_endpoint(self):
        response = self.client.get("/api/v1/preprocessing/operations")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("operations", data)
        self.assertGreaterEqual(data["total"], 8)
        op_ids = [op["operation_id"] for op in data["operations"]]
        self.assertIn("da.string_normalization", op_ids)
        self.assertIn("da.missing_value_handling", op_ids)
        self.assertIn("da.numeric_outlier_handling", op_ids)
        self.assertIn("da.numeric_scaling", op_ids)
        self.assertIn("ba.business_rule_filter", op_ids)
        self.assertIn("ba.category_mapping", op_ids)
        self.assertIn("ba.derived_business_metric", op_ids)
        self.assertIn("ba.business_rule_validation", op_ids)

    def test_rejects_oversized_parquet_before_decoding_and_records_failure(self):
        file_id = self._setup_normalized_file()
        with patch.object(preprocessing, "_MAX_TRANSFORMATION_INPUT_BYTES", 1), patch.object(
            pq.ParquetFile, "iter_batches", side_effect=AssertionError("Oversized artifact was decoded")
        ):
            response = self.client.post(
                f"/api/v1/datasets/{self.dataset_id}/files/{file_id}/preprocess",
                json={"table_index": 0, "steps": [], "approvals": []},
            )
        self.assertEqual(response.status_code, 413, response.text)
        self.assertEqual(response.json()["detail"]["code"], "preprocessing_input_limit")
        with self.session_factory() as session:
            execution = session.query(PreprocessingExecution).one()
            self.assertEqual(execution.status, "Failed")
            self.assertIsNone(execution.artifact_storage_key)

    def test_da_preprocessing_execution_persistence_and_artifact(self):
        file_id = self._setup_normalized_file()

        plan = {
            "table_index": 0,
            "steps": [
                {
                    "step_id": "step-trim",
                    "operation_id": "da.string_normalization",
                    "configuration": {"columns": ["c"], "trim": True, "case": "upper"},
                }
            ],
            "approvals": [
                {
                    "step_id": "step-trim",
                    "operation_id": "da.string_normalization",
                    "configuration": {"columns": ["c"], "trim": True, "case": "upper"},
                    "approved_approvals": ["approved_normalization_policy"],
                }
            ],
        }

        response = self.client.post(
            f"/api/v1/datasets/{self.dataset_id}/files/{file_id}/preprocess",
            json=plan,
        )
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertEqual(data["dataset_id"], self.dataset_id)
        self.assertEqual(data["file_id"], file_id)
        self.assertEqual(data["status"], "Completed")
        self.assertIn("id", data)
        exec_id = data["id"]
        self.assertIsNotNone(data["artifact"])
        artifact = data["artifact"]
        self.assertIn("storage_key", artifact)
        self.assertIn("sha256", artifact)
        self.assertEqual(artifact["rows"], 4)
        self.assertEqual(artifact["columns"], 3)

        # Verify summary
        summary = data["result_summary"]
        self.assertEqual(summary["status"], "completed")
        self.assertEqual(summary["completed_steps"], ["step-trim"])
        self.assertEqual(len(summary["steps"]), 1)
        step_res = summary["steps"][0]
        self.assertEqual(step_res["step_id"], "step-trim")
        self.assertEqual(step_res["rows_after"], 4)

        # Verify provenance
        provenance = data["provenance"]
        self.assertEqual(provenance["verification_status"], "verified")
        self.assertGreaterEqual(len(provenance["inputs"]), 2)
        self.assertGreaterEqual(len(provenance["outputs"]), 1)

        # Verify stored Parquet artifact download
        dl_resp = self.client.get(
            f"/api/v1/datasets/{self.dataset_id}/files/{file_id}/preprocess/{exec_id}/artifact"
        )
        self.assertEqual(dl_resp.status_code, 200)
        derived_table = pq.read_table(BytesIO(dl_resp.content))
        self.assertEqual(derived_table.num_rows, 4)
        self.assertEqual(
            derived_table.column("c").to_pylist(),
            ["ALPHA", "BETA", "GAMMA", "DELTA"],
        )

    def test_scoped_cleaning_preview_has_fresh_identity_and_preserves_duplicate_removal_lineage(self):
        from app.auth import Principal
        from app.agent.data_cleaning import clean_chat_dataset

        csv = b"id,category,value\n1,A,10\n2,B,20\n2,B,20\n3,C,30\n"
        files_url = f"/api/v1/datasets/{self.dataset_id}/files"
        upload = self.client.post(files_url, files={"file": ("duplicates.csv", csv, "text/csv")})
        self.assertEqual(upload.status_code, 201, upload.text)
        file_id = upload.json()["file"]["id"]
        normalized = self.client.post(f"{files_url}/{file_id}/normalize")
        self.assertEqual(normalized.status_code, 200, normalized.text)
        with self.session_factory.begin() as session:
            conversation = Conversation(title="Duplicate fixture", owner_user_id=self.user_id,
                                        project_id=self.project_id, dataset_id=self.dataset_id)
            session.add(conversation)
            session.flush()
            conversation_id = conversation.id
            checksum = session.get(DatasetFile, file_id).checksum

        def preview(workflow_id):
            with patch("app.agent.data_cleaning.SessionLocal", self.session_factory):
                outcome = clean_chat_dataset(
                    "Preview cleaning to remove exact duplicate rows.", self.dataset_id, file_id,
                    owner=Principal(self.user_id), conversation_id=conversation_id,
                    preview_workflow_id=workflow_id,
                )
            self.assertEqual(outcome.status, "completed", outcome.assistant_text)
            return outcome.structured_results[0]["data"]

        first = preview("a" * 32)
        self.assertEqual(preview("a" * 32)["id"], first["id"])
        fresh = preview("b" * 32)
        self.assertNotEqual(fresh["id"], first["id"])
        self.assertEqual((fresh["preview"]["rows_before"], fresh["preview"]["rows_after"]), (4, 3))
        self.assertEqual(fresh["preview"]["columns_after"], 3)
        confirm_url = f"/api/v1/datasets/{self.dataset_id}/files/{file_id}/cleaning-plans/{fresh['id']}/confirm"
        confirmation = {"conversation_id": conversation_id, "plan_fingerprint": fresh["plan_fingerprint"]}
        response = self.client.post(confirm_url, json=confirmation)
        self.assertEqual(response.status_code, 200, response.text)
        cleaned_id = response.json()["cleaned_file_id"]
        self.assertEqual(self.client.post(confirm_url, json=confirmation).json()["cleaned_file_id"], cleaned_id)
        with self.session_factory() as session:
            source = session.get(DatasetFile, file_id)
            execution = session.get(PreprocessingExecution, fresh["id"])
            self.assertEqual(source.checksum, checksum)
            self.assertEqual(self.storage.objects[("insightos-raw", source.storage_key)]["content"], csv)
            self.assertEqual(execution.plan["preview_workflow_id"], "b" * 32)
            self.assertEqual(execution.artifact_rows, 3)
            self.assertEqual(execution.result_summary["cleaning_provenance"]["source_file_id"], file_id)
            self.assertEqual(execution.result_summary["cleaning_provenance"]["cleaned_file_id"], cleaned_id)

    def test_cleaning_confirmation_registers_idempotent_artifact(self):
        file_id = self._setup_normalized_file()
        with self.session_factory() as session:
            conversation = Conversation(
                title="Cleaning test",
                owner_user_id=self.user_id,
                project_id=self.project_id,
                dataset_id=self.dataset_id,
            )
            session.add(conversation)
            session.commit()
            conversation_id = conversation.id
            source = session.get(DatasetFile, file_id)
            source_checksum = source.checksum
            source_object = self.storage.objects[
                ("insightos-raw", source.storage_key)
            ]["content"]

        base_path = (
            f"/api/v1/datasets/{self.dataset_id}/files/{file_id}/cleaning-plans"
        )
        plan_response = self.client.post(
            base_path,
            json={
                "conversation_id": conversation_id,
                "table_index": 0,
                "steps": [
                    {
                        "step_id": "trim-text",
                        "operation_id": "da.string_normalization",
                        "configuration": {"columns": ["c"], "trim": True},
                    }
                ],
            },
        )
        self.assertEqual(plan_response.status_code, 200, plan_response.text)
        plan = plan_response.json()
        self.assertEqual(plan["status"], "Requested")
        self.assertEqual(plan["source_sha256"], source_checksum)
        self.assertTrue(plan["preview"]["source_unchanged"])
        self.assertEqual(
            self.storage.objects[("insightos-raw", source.storage_key)]["content"],
            source_object,
        )

        confirm_path = f"{base_path}/{plan['id']}/confirm"
        confirmation = {
            "conversation_id": conversation_id,
            "plan_fingerprint": plan["plan_fingerprint"],
        }
        first = self.client.post(confirm_path, json=confirmation)
        self.assertEqual(first.status_code, 200, first.text)
        result = first.json()
        cleaned_file_id = result["cleaned_file_id"]
        self.assertNotEqual(cleaned_file_id, file_id)
        self.assertEqual(result["status"], "Completed")

        repeated = self.client.post(confirm_path, json=confirmation)
        self.assertEqual(repeated.status_code, 200, repeated.text)
        self.assertEqual(repeated.json()["cleaned_file_id"], cleaned_file_id)
        with self.session_factory() as session:
            files = session.query(DatasetFile).filter(
                DatasetFile.dataset_id == self.dataset_id
            ).all()
            self.assertEqual(len(files), 2)
            source = session.get(DatasetFile, file_id)
            cleaned = session.get(DatasetFile, cleaned_file_id)
            execution = session.get(PreprocessingExecution, plan["id"])
            self.assertEqual(source.checksum, source_checksum)
            self.assertEqual(cleaned.status, "Ready")
            provenance = execution.result_summary["cleaning_provenance"]
            self.assertEqual(provenance["source_file_id"], file_id)
            self.assertEqual(provenance["cleaned_file_id"], cleaned_file_id)
            self.assertEqual(provenance["source_sha256"], source_checksum)
            self.assertEqual(provenance["output_sha256"], cleaned.checksum)
            self.assertEqual(provenance["plan_fingerprint"], plan["plan_fingerprint"])

    def test_confirmed_type_conversion_is_available_as_a_cleaned_dataset(self):
        file_id = self._setup_normalized_file()
        with self.session_factory() as session:
            conversation = Conversation(
                title="Type conversion test",
                owner_user_id=self.user_id,
                project_id=self.project_id,
                dataset_id=self.dataset_id,
            )
            session.add(conversation)
            session.commit()
            conversation_id = conversation.id

        base_path = (
            f"/api/v1/datasets/{self.dataset_id}/files/{file_id}/cleaning-plans"
        )
        plan = self.client.post(
            base_path,
            json={
                "conversation_id": conversation_id,
                "table_index": 0,
                "steps": [
                    {
                        "step_id": "convert-integer-to-string",
                        "operation_id": "da.type_conversion",
                        "configuration": {
                            "columns": ["a"],
                            "target_type": "string",
                        },
                    }
                ],
            },
        )
        self.assertEqual(plan.status_code, 200, plan.text)
        planned = plan.json()
        confirmed = self.client.post(
            f"{base_path}/{planned['id']}/confirm",
            json={
                "conversation_id": conversation_id,
                "plan_fingerprint": planned["plan_fingerprint"],
            },
        )
        self.assertEqual(confirmed.status_code, 200, confirmed.text)
        self.assertNotEqual(confirmed.json()["cleaned_file_id"], file_id)
        download = self.client.get(
            f"/api/v1/datasets/{self.dataset_id}/files/{file_id}/preprocess/"
            f"{planned['id']}/artifact"
        )
        self.assertEqual(download.status_code, 200, download.text)
        table = pq.read_table(BytesIO(download.content))
        self.assertEqual(table.schema.field("a").type, pa.string())
        self.assertEqual(table.column("a").to_pylist(), ["1", "2", "3", "4"])

    def test_median_plan_preview_binds_source_fitted_values_and_executes(self):
        file_id = self._setup_normalized_file(
            pa.table(
                {"amount": pa.array([1.0, None, 9.0], type=pa.float64())}
            )
        )
        with self.session_factory() as session:
            conversation = Conversation(
                title="Median cleaning test",
                owner_user_id=self.user_id,
                project_id=self.project_id,
                dataset_id=self.dataset_id,
            )
            session.add(conversation)
            session.commit()
            conversation_id = conversation.id

        base_path = (
            f"/api/v1/datasets/{self.dataset_id}/files/{file_id}/cleaning-plans"
        )
        plan = self.client.post(
            base_path,
            json={
                "conversation_id": conversation_id,
                "table_index": 0,
                "steps": [
                    {
                        "step_id": "fill-median",
                        "operation_id": "da.missing_value_handling",
                        "configuration": {
                            "columns": ["amount"],
                            "strategy": "median",
                        },
                    }
                ],
            },
        )
        self.assertEqual(plan.status_code, 200, plan.text)
        planned = plan.json()
        self.assertEqual(planned["preview"]["rows_after"], 3)
        self.assertNotIn("fit_context", planned["steps"][0])

        confirmed = self.client.post(
            f"{base_path}/{planned['id']}/confirm",
            json={
                "conversation_id": conversation_id,
                "plan_fingerprint": planned["plan_fingerprint"],
            },
        )
        self.assertEqual(confirmed.status_code, 200, confirmed.text)
        download = self.client.get(
            f"/api/v1/datasets/{self.dataset_id}/files/{file_id}/preprocess/"
            f"{planned['id']}/artifact"
        )
        self.assertEqual(download.status_code, 200, download.text)
        cleaned_table = pq.read_table(BytesIO(download.content))
        self.assertEqual(
            cleaned_table.column("amount").to_pylist(),
            [1.0, 5.0, 9.0],
        )

    def test_outlier_detection_preview_reports_counts_without_modifying_values(self):
        file_id = self._setup_normalized_file(
            pa.table(
                {
                    "amount": pa.array(
                        [1.0, 1.0, 1.0, 1.0, 100.0, None],
                        type=pa.float64(),
                    )
                }
            )
        )
        with self.session_factory() as session:
            conversation = Conversation(
                title="Outlier detection test",
                owner_user_id=self.user_id,
                project_id=self.project_id,
                dataset_id=self.dataset_id,
            )
            session.add(conversation)
            session.commit()
            conversation_id = conversation.id

        base_path = (
            f"/api/v1/datasets/{self.dataset_id}/files/{file_id}/cleaning-plans"
        )
        plan = self.client.post(
            base_path,
            json={
                "conversation_id": conversation_id,
                "table_index": 0,
                "steps": [
                    {
                        "step_id": "detect-outliers",
                        "operation_id": "da.numeric_outlier_detection",
                        "configuration": {
                            "columns": ["amount"],
                            "method": "iqr",
                        },
                    }
                ],
            },
        )
        self.assertEqual(plan.status_code, 200, plan.text)
        planned = plan.json()
        self.assertTrue(planned["preview"]["source_unchanged"])
        self.assertIsInstance(
            planned["preview"]["expected_behavior"][0]["summary"],
            dict,
            planned,
        )
        self.assertEqual(
            planned["preview"]["expected_behavior"][0]["summary"]["outliers_detected"],
            1,
        )
        self.assertEqual(planned["preview"]["rows_after"], 6)

        confirmed = self.client.post(
            f"{base_path}/{planned['id']}/confirm",
            json={
                "conversation_id": conversation_id,
                "plan_fingerprint": planned["plan_fingerprint"],
            },
        )
        self.assertEqual(confirmed.status_code, 200, confirmed.text)
        download = self.client.get(
            f"/api/v1/datasets/{self.dataset_id}/files/{file_id}/preprocess/"
            f"{planned['id']}/artifact"
        )
        self.assertEqual(download.status_code, 200, download.text)
        cleaned_table = pq.read_table(BytesIO(download.content))
        self.assertEqual(
            cleaned_table.column("amount").to_pylist(),
            [1.0, 1.0, 1.0, 1.0, 100.0, None],
        )

    def test_mean_plan_preview_confirmation_and_artifact_persistence(self):
        file_id = self._setup_normalized_file(
            pa.table({"amount": pa.array([1.0, None, 9.0], type=pa.float64())})
        )
        with self.session_factory() as session:
            conversation = Conversation(
                title="Mean cleaning test",
                owner_user_id=self.user_id,
                project_id=self.project_id,
                dataset_id=self.dataset_id,
            )
            session.add(conversation)
            session.commit()
            conversation_id = conversation.id

        base_path = f"/api/v1/datasets/{self.dataset_id}/files/{file_id}/cleaning-plans"
        plan = self.client.post(base_path, json={
            "conversation_id": conversation_id,
            "table_index": 0,
            "steps": [{
                "step_id": "fill-mean",
                "operation_id": "da.missing_value_handling",
                "configuration": {"columns": ["amount"], "strategy": "mean"},
            }],
        })
        self.assertEqual(plan.status_code, 200, plan.text)
        planned = plan.json()
        confirmed = self.client.post(
            f"{base_path}/{planned['id']}/confirm",
            json={"conversation_id": conversation_id, "plan_fingerprint": planned["plan_fingerprint"]},
        )
        self.assertEqual(confirmed.status_code, 200, confirmed.text)
        cleaned_file_id = confirmed.json()["cleaned_file_id"]
        self.assertNotEqual(cleaned_file_id, file_id)
        download = self.client.get(
            f"/api/v1/datasets/{self.dataset_id}/files/{file_id}/preprocess/"
            f"{planned['id']}/artifact"
        )
        cleaned_table = pq.read_table(BytesIO(download.content))
        self.assertEqual(cleaned_table.column("amount").to_pylist(), [1.0, 5.0, 9.0])

    def test_mode_plan_preview_confirmation_and_artifact_persistence(self):
        file_id = self._setup_normalized_file(
            pa.table({
                "category": pa.array(["z", None, "z", "a"], type=pa.string()),
                "active": pa.array([True, None, True, False], type=pa.bool_()),
            })
        )
        with self.session_factory() as session:
            conversation = Conversation(
                title="Mode cleaning test",
                owner_user_id=self.user_id,
                project_id=self.project_id,
                dataset_id=self.dataset_id,
            )
            session.add(conversation)
            session.commit()
            conversation_id = conversation.id

        base_path = f"/api/v1/datasets/{self.dataset_id}/files/{file_id}/cleaning-plans"
        plan = self.client.post(base_path, json={
            "conversation_id": conversation_id,
            "table_index": 0,
            "steps": [{
                "step_id": "fill-mode",
                "operation_id": "da.missing_value_handling",
                "configuration": {
                    "columns": ["category"],
                    "strategy": "most_frequent",
                    "empty_strings_as_missing": False,
                },
            }],
        })
        self.assertEqual(plan.status_code, 200, plan.text)
        planned = plan.json()
        confirmed = self.client.post(
            f"{base_path}/{planned['id']}/confirm",
            json={"conversation_id": conversation_id, "plan_fingerprint": planned["plan_fingerprint"]},
        )
        self.assertEqual(confirmed.status_code, 200, confirmed.text)
        cleaned_file_id = confirmed.json()["cleaned_file_id"]
        self.assertNotEqual(cleaned_file_id, file_id)
        download = self.client.get(
            f"/api/v1/datasets/{self.dataset_id}/files/{file_id}/preprocess/"
            f"{planned['id']}/artifact"
        )
        cleaned_table = pq.read_table(BytesIO(download.content))
        self.assertEqual(cleaned_table.column("category").to_pylist(), ["z", "z", "z", "a"])

    def test_cleaned_artifact_discovery_in_new_conversation_and_cross_account_denial(self):
        file_id = self._setup_normalized_file(
            pa.table({
                "amount": pa.array([1.0, 3.0], type=pa.float64()),
                "category": pa.array(["  z ", "a"], type=pa.string()),
            })
        )
        with self.session_factory() as session:
            first = Conversation(
                title="Original cleaning conversation",
                owner_user_id=self.user_id,
                project_id=self.project_id,
                dataset_id=self.dataset_id,
            )
            session.add(first)
            session.commit()
            first_id = first.id

        base_path = f"/api/v1/datasets/{self.dataset_id}/files/{file_id}/cleaning-plans"
        plan = self.client.post(base_path, json={
            "conversation_id": first_id,
            "table_index": 0,
            "steps": [{
                "step_id": "normalize",
                "operation_id": "da.string_normalization",
                "configuration": {"columns": ["category"], "trim": True},
            }],
        })
        self.assertEqual(plan.status_code, 200, plan.text)
        planned = plan.json()
        confirmed = self.client.post(
            f"{base_path}/{planned['id']}/confirm",
            json={"conversation_id": first_id, "plan_fingerprint": planned["plan_fingerprint"]},
        )
        self.assertEqual(confirmed.status_code, 200, confirmed.text)
        cleaned_file_id = confirmed.json()["cleaned_file_id"]
        self.assertNotEqual(cleaned_file_id, file_id)

        with self.session_factory() as session:
            new_conversation = Conversation(
                title="New cleaned-artifact conversation",
                owner_user_id=self.user_id,
                project_id=self.project_id,
                dataset_id=self.dataset_id,
            )
            session.add(new_conversation)
            session.commit()
            new_conversation_id = new_conversation.id
            discovered = discover_cleaned_file_id(
                session,
                dataset_id=self.dataset_id,
                owner=SimpleNamespace(id=self.user_id),
            )
        self.assertEqual(discovered, cleaned_file_id)
        self.assertNotEqual(new_conversation_id, first_id)

        analysis = self.client.post("/api/v1/analytics/single-source/analyze", json={
            "source": {
                "alias": "cleaned",
                "dataset_id": self.dataset_id,
                "file_id": cleaned_file_id,
                "table_index": 0,
            },
            "operation": "sum",
            "column": "amount",
            "limit": None,
        })
        self.assertIn(analysis.status_code, {200, 422})

        foreign = User(email="foreign-continuity-test@example.invalid")
        with self.session_factory() as session:
            session.add(foreign)
            session.commit()
            foreign_id = foreign.id
        with authenticate_as(main.app, foreign):
            with self.session_factory() as session:
                denied = discover_cleaned_file_id(
                    session,
                    dataset_id=self.dataset_id,
                    owner=foreign,
                )
        self.assertIsNone(denied)

    def test_comparison_reports_removed_and_added_columns(self):
        source_file = self._setup_normalized_file(
            pa.table({
                "remove_me": pa.array([1.0, 2.0], type=pa.float64()),
                "keep_me": pa.array([3.0, 4.0], type=pa.float64()),
            })
        )
        cleaned_file = self._setup_normalized_file(
            pa.table({
                "keep_me": pa.array([3.0, 4.0], type=pa.float64()),
                "add_me": pa.array([5.0, 6.0], type=pa.float64()),
            })
        )
        with self.session_factory() as session:
            source = session.get(DatasetFile, source_file)
            cleaned = session.get(DatasetFile, cleaned_file)
            source_table = source.normalization_result["tables"][0]
            raw_steps = []
            approvals = []
            plan_sha = main._preprocessing_plan_sha256(raw_steps, approvals)
            execution_key = main._preprocessing_execution_key(
                source.checksum,
                0,
                source_table["sha256"],
                plan_sha,
            )
            record = PreprocessingExecution(
                dataset_id=self.dataset_id,
                file_id=source_file,
                table_index=0,
                execution_key=execution_key,
                status="Completed",
                plan={
                    "table_index": 0,
                    "steps": raw_steps,
                    "approvals": approvals,
                    "normalized_table_sha256": source_table["sha256"],
                    "source_sha256": source.checksum,
                },
                plan_sha256=plan_sha,
                result_summary={
                    "cleaned_file_id": cleaned_file,
                    "cleaning_provenance": {
                        "owner_user_id": self.user_id,
                        "source_dataset_id": self.dataset_id,
                        "source_file_id": source_file,
                        "cleaned_file_id": cleaned_file,
                        "source_sha256": source.checksum,
                        "output_sha256": cleaned.checksum,
                        "plan_fingerprint": execution_key,
                    },
                },
            )
            session.add(record)
            session.commit()
            execution_id = record.id

        response = self.client.get(
            f"/api/v1/datasets/{self.dataset_id}/files/{source_file}/"
            f"cleaning-executions/{execution_id}/comparison"
        )
        self.assertEqual(response.status_code, 200, response.text)
        payload = response.json()
        self.assertEqual(payload["differences"]["columns_removed"], ["remove_me"])
        self.assertEqual(payload["differences"]["columns_added"], ["add_me"])

    def test_original_vs_cleaned_comparison_reports_verified_artifact_metrics(self):
        file_id = self._setup_normalized_file(
            pa.table({
                "category": pa.array(["A", "A", "B"], type=pa.string()),
                "amount": pa.array([1.0, 1.0, None], type=pa.float64()),
            })
        )
        with self.session_factory() as session:
            conversation = Conversation(
                title="Comparison test",
                owner_user_id=self.user_id,
                project_id=self.project_id,
                dataset_id=self.dataset_id,
            )
            session.add(conversation)
            session.commit()
            conversation_id = conversation.id

        base_path = f"/api/v1/datasets/{self.dataset_id}/files/{file_id}/cleaning-plans"
        plan = self.client.post(base_path, json={
            "conversation_id": conversation_id,
            "table_index": 0,
            "steps": [{
                "step_id": "drop-missing",
                "operation_id": "da.missing_value_handling",
                "configuration": {
                    "columns": ["amount"],
                    "strategy": "drop_rows",
                    "empty_strings_as_missing": False,
                },
            }],
        })
        self.assertEqual(plan.status_code, 200, plan.text)
        planned = plan.json()
        confirmed = self.client.post(
            f"{base_path}/{planned['id']}/confirm",
            json={
                "conversation_id": conversation_id,
                "plan_fingerprint": planned["plan_fingerprint"],
            },
        )
        self.assertEqual(confirmed.status_code, 200, confirmed.text)
        confirmed_payload = confirmed.json()
        cleaned_file_id = confirmed_payload["cleaned_file_id"]

        comparison = self.client.get(
            f"/api/v1/datasets/{self.dataset_id}/files/{file_id}/"
            f"cleaning-executions/{planned['id']}/comparison"
        )
        self.assertEqual(comparison.status_code, 200, comparison.text)
        payload = comparison.json()
        self.assertEqual(payload["source_file_id"], file_id)
        self.assertEqual(payload["cleaned_file_id"], cleaned_file_id)
        self.assertEqual(payload["original"]["row_count"], 3)
        self.assertEqual(payload["cleaned"]["row_count"], 2)
        self.assertEqual(payload["differences"]["rows_removed"], 1)
        self.assertEqual(payload["original"]["missing_by_column"]["amount"], 1)
        self.assertEqual(payload["cleaned"]["missing_by_column"]["amount"], 0)
        self.assertTrue(payload["source_fingerprint"])
        self.assertTrue(payload["cleaned_fingerprint"])

    def test_category_mapping_plan_preview_confirmation_and_source_preservation(self):
        file_id = self._setup_normalized_file(
            pa.table({
                "status": pa.array(["captured", "failed", "captured"], type=pa.string()),
                "amount": pa.array([1.0, 2.0, 3.0], type=pa.float64()),
            })
        )
        with self.session_factory() as session:
            source = session.get(DatasetFile, file_id)
            source_checksum = source.checksum
            conversation = Conversation(
                title="Category mapping test",
                owner_user_id=self.user_id,
                project_id=self.project_id,
                dataset_id=self.dataset_id,
            )
            session.add(conversation)
            session.commit()
            conversation_id = conversation.id

        base_path = f"/api/v1/datasets/{self.dataset_id}/files/{file_id}/cleaning-plans"
        plan = self.client.post(base_path, json={
            "conversation_id": conversation_id,
            "table_index": 0,
            "steps": [{
                "step_id": "map-status",
                "operation_id": "ba.category_mapping",
                "configuration": {
                    "column": "status",
                    "mappings": [
                        {"from": "captured", "to": "paid"},
                        {"from": "failed", "to": "rejected"},
                    ],
                    "unmapped_policy": "preserve",
                    "null_policy": "preserve",
                },
            }],
        })
        self.assertEqual(plan.status_code, 200, plan.text)
        planned = plan.json()
        confirmed = self.client.post(
            f"{base_path}/{planned['id']}/confirm",
            json={
                "conversation_id": conversation_id,
                "plan_fingerprint": planned["plan_fingerprint"],
            },
        )
        self.assertEqual(confirmed.status_code, 200, confirmed.text)
        cleaned_file_id = confirmed.json()["cleaned_file_id"]
        with self.session_factory() as session:
            source = session.get(DatasetFile, file_id)
            cleaned = session.get(DatasetFile, cleaned_file_id)
            self.assertEqual(source.checksum, source_checksum)
            self.assertNotEqual(source.id, cleaned.id)
        download = self.client.get(
            f"/api/v1/datasets/{self.dataset_id}/files/{file_id}/preprocess/"
            f"{planned['id']}/artifact"
        )
        self.assertEqual(download.status_code, 200, download.text)
        cleaned_table = pq.read_table(BytesIO(download.content))
        self.assertEqual(
            cleaned_table.column("status").to_pylist(),
            ["paid", "rejected", "paid"],
        )

    def test_cleaning_plan_rejects_invalid_table_and_changed_normalized_table(self):
        file_id = self._setup_normalized_file()
        with self.session_factory() as session:
            conversation = Conversation(
                title="Table selection test",
                owner_user_id=self.user_id,
                project_id=self.project_id,
                dataset_id=self.dataset_id,
            )
            session.add(conversation)
            session.commit()
            conversation_id = conversation.id

        base_path = f"/api/v1/datasets/{self.dataset_id}/files/{file_id}/cleaning-plans"
        invalid = self.client.post(base_path, json={
            "conversation_id": conversation_id,
            "table_index": 999,
            "steps": [{
                "step_id": "trim",
                "operation_id": "da.string_normalization",
                "configuration": {"columns": ["c"], "trim": True},
            }],
        })
        self.assertEqual(invalid.status_code, 422)

        valid = self.client.post(base_path, json={
            "conversation_id": conversation_id,
            "table_index": 0,
            "steps": [{
                "step_id": "trim",
                "operation_id": "da.string_normalization",
                "configuration": {"columns": ["c"], "trim": True},
            }],
        })
        self.assertEqual(valid.status_code, 200, valid.text)
        planned = valid.json()
        with self.session_factory() as session:
            source = session.get(DatasetFile, file_id)
            changed = dict(source.normalization_result)
            changed["tables"] = [dict(table) for table in changed["tables"]]
            changed["tables"][0]["sha256"] = "f" * 64
            source.normalization_result = changed
            session.commit()
        stale = self.client.post(
            f"{base_path}/{planned['id']}/confirm",
            json={
                "conversation_id": conversation_id,
                "plan_fingerprint": planned["plan_fingerprint"],
            },
        )
        self.assertEqual(stale.status_code, 409)

        other_file = self._setup_normalized_file(
            pa.table({"different_table": pa.array([10.0, 20.0], type=pa.float64())})
        )
        cross_table = self.client.post(
            f"/api/v1/datasets/{self.dataset_id}/files/{other_file}/cleaning-plans/{planned['id']}/confirm",
            json={
                "conversation_id": conversation_id,
                "plan_fingerprint": planned["plan_fingerprint"],
            },
        )
        self.assertEqual(cross_table.status_code, 404)

    def test_category_mapping_rejects_missing_target_or_invalid_mapping(self):
        file_id = self._setup_normalized_file(
            pa.table({"status": pa.array(["A", "B"], type=pa.string())})
        )
        with self.session_factory() as session:
            conversation = Conversation(
                title="Invalid category mapping test",
                owner_user_id=self.user_id,
                project_id=self.project_id,
                dataset_id=self.dataset_id,
            )
            session.add(conversation)
            session.commit()
            conversation_id = conversation.id

        base_path = f"/api/v1/datasets/{self.dataset_id}/files/{file_id}/cleaning-plans"
        missing_target = self.client.post(base_path, json={
            "conversation_id": conversation_id,
            "table_index": 0,
            "steps": [{
                "step_id": "map-status",
                "operation_id": "ba.category_mapping",
                "configuration": {
                    "mappings": [{"from": "A", "to": "B"}],
                },
            }],
        })
        self.assertEqual(missing_target.status_code, 422)

        invalid_mapping = self.client.post(base_path, json={
            "conversation_id": conversation_id,
            "table_index": 0,
            "steps": [{
                "step_id": "map-status",
                "operation_id": "ba.category_mapping",
                "configuration": {
                    "column": "status",
                    "mappings": [{"from": "A"}],
                },
            }],
        })
        self.assertEqual(invalid_mapping.status_code, 422)

    def test_comparison_rejects_identical_ids_and_mismatched_provenance(self):
        file_id = self._setup_normalized_file(
            pa.table({"amount": pa.array([1.0, None], type=pa.float64())})
        )
        with self.session_factory() as session:
            conversation = Conversation(
                title="Comparison relationship test",
                owner_user_id=self.user_id,
                project_id=self.project_id,
                dataset_id=self.dataset_id,
            )
            session.add(conversation)
            session.commit()
            conversation_id = conversation.id

        base_path = f"/api/v1/datasets/{self.dataset_id}/files/{file_id}/cleaning-plans"
        plan = self.client.post(base_path, json={
            "conversation_id": conversation_id,
            "table_index": 0,
            "steps": [{
                "step_id": "fill-median",
                "operation_id": "da.missing_value_handling",
                "configuration": {
                    "columns": ["amount"],
                    "strategy": "median",
                    "empty_strings_as_missing": False,
                },
            }],
        })
        self.assertEqual(plan.status_code, 200, plan.text)
        planned = plan.json()
        confirmed = self.client.post(
            f"{base_path}/{planned['id']}/confirm",
            json={
                "conversation_id": conversation_id,
                "plan_fingerprint": planned["plan_fingerprint"],
            },
        )
        self.assertEqual(confirmed.status_code, 200, confirmed.text)

        comparison_path = (
            f"/api/v1/datasets/{self.dataset_id}/files/{file_id}/"
            f"cleaning-executions/{planned['id']}/comparison"
        )
        valid = self.client.get(comparison_path)
        self.assertEqual(valid.status_code, 200, valid.text)
        cleaned_file_id = valid.json()["cleaned_file_id"]

        with self.session_factory() as session:
            record = session.get(PreprocessingExecution, planned["id"])
            summary = dict(record.result_summary or {})
            summary["cleaned_file_id"] = file_id
            record.result_summary = summary
            session.commit()
        identical = self.client.get(comparison_path)
        self.assertEqual(identical.status_code, 409)

        with self.session_factory() as session:
            record = session.get(PreprocessingExecution, planned["id"])
            summary = dict(record.result_summary or {})
            summary["cleaned_file_id"] = cleaned_file_id
            provenance = dict(summary["cleaning_provenance"])
            provenance["source_sha256"] = "f" * 64
            summary["cleaning_provenance"] = provenance
            record.result_summary = summary
            session.commit()
        mismatch = self.client.get(comparison_path)
        self.assertEqual(mismatch.status_code, 409)

        with self.session_factory() as session:
            record = session.get(PreprocessingExecution, planned["id"])
            summary = dict(record.result_summary or {})
            summary["cleaned_file_id"] = cleaned_file_id
            provenance = dict(summary["cleaning_provenance"])
            provenance["source_sha256"] = valid.json()["source_fingerprint"]
            provenance["output_sha256"] = "e" * 64
            summary["cleaning_provenance"] = provenance
            record.result_summary = summary
            session.commit()
        cleaned_mismatch = self.client.get(comparison_path)
        self.assertEqual(cleaned_mismatch.status_code, 409)

        with self.session_factory() as session:
            record = session.get(PreprocessingExecution, planned["id"])
            summary = dict(record.result_summary or {})
            summary["cleaned_file_id"] = cleaned_file_id
            provenance = dict(summary["cleaning_provenance"])
            provenance["output_sha256"] = valid.json()["cleaned_fingerprint"]
            provenance["plan_fingerprint"] = "0" * 64
            summary["cleaning_provenance"] = provenance
            record.result_summary = summary
            session.commit()
        execution_mismatch = self.client.get(comparison_path)
        self.assertEqual(execution_mismatch.status_code, 409)

        with self.session_factory() as session:
            record = session.get(PreprocessingExecution, planned["id"])
            summary = dict(record.result_summary or {})
            summary["cleaned_file_id"] = cleaned_file_id
            provenance = dict(summary["cleaning_provenance"])
            provenance["source_file_id"] = file_id + 1000
            provenance["plan_fingerprint"] = record.execution_key
            provenance["output_sha256"] = valid.json()["cleaned_fingerprint"]
            provenance["source_sha256"] = valid.json()["source_fingerprint"]
            summary["cleaning_provenance"] = provenance
            record.result_summary = summary
            session.commit()
        wrong_relationship = self.client.get(comparison_path)
        self.assertEqual(wrong_relationship.status_code, 409)

        with self.session_factory() as session:
            foreign_user = User(email="foreign-comparison-test@example.invalid")
            session.add(foreign_user)
            session.commit()
            foreign_user_ref = foreign_user
        with authenticate_as(main.app, foreign_user_ref):
            foreign = self.client.get(comparison_path)
        self.assertEqual(foreign.status_code, 404)

    def test_cleaning_confirmation_rejects_expired_or_changed_source(self):
        file_id = self._setup_normalized_file()
        with self.session_factory() as session:
            conversation = Conversation(
                title="Cleaning safety test",
                owner_user_id=self.user_id,
                project_id=self.project_id,
                dataset_id=self.dataset_id,
            )
            session.add(conversation)
            session.commit()
            conversation_id = conversation.id

        base_path = (
            f"/api/v1/datasets/{self.dataset_id}/files/{file_id}/cleaning-plans"
        )
        request = {
            "conversation_id": conversation_id,
            "table_index": 0,
            "steps": [
                {
                    "step_id": "trim-text",
                    "operation_id": "da.string_normalization",
                    "configuration": {"columns": ["c"], "trim": True},
                }
            ],
        }
        expired_plan = self.client.post(base_path, json=request)
        self.assertEqual(expired_plan.status_code, 200, expired_plan.text)
        expired = expired_plan.json()
        with self.session_factory() as session:
            record = session.get(PreprocessingExecution, expired["id"])
            record.plan = {
                **record.plan,
                "expires_at": "2000-01-01T00:00:00+00:00",
            }
            session.commit()
        expired_result = self.client.post(
            f"{base_path}/{expired['id']}/confirm",
            json={
                "conversation_id": conversation_id,
                "plan_fingerprint": expired["plan_fingerprint"],
            },
        )
        self.assertEqual(expired_result.status_code, 409)

        request["steps"][0]["configuration"]["case"] = "upper"
        changed_plan = self.client.post(base_path, json=request)
        self.assertEqual(changed_plan.status_code, 200, changed_plan.text)
        changed = changed_plan.json()
        with self.session_factory() as session:
            foreign_user = User(email="foreign-cleaning-test@example.invalid")
            session.add(foreign_user)
            session.commit()
        with authenticate_as(main.app, foreign_user):
            foreign_result = self.client.post(
                f"{base_path}/{changed['id']}/confirm",
                json={
                    "conversation_id": conversation_id,
                    "plan_fingerprint": changed["plan_fingerprint"],
                },
            )
        self.assertEqual(foreign_result.status_code, 404)

        with self.session_factory() as session:
            record = session.get(PreprocessingExecution, changed["id"])
            record.plan = {
                **record.plan,
                "steps": [
                    {
                        **record.plan["steps"][0],
                        "configuration": {
                            **record.plan["steps"][0]["configuration"],
                            "case": "lower",
                        },
                    }
                ],
            }
            session.commit()
        changed_plan_result = self.client.post(
            f"{base_path}/{changed['id']}/confirm",
            json={
                "conversation_id": conversation_id,
                "plan_fingerprint": changed["plan_fingerprint"],
            },
        )
        self.assertEqual(changed_plan_result.status_code, 409)

        request["steps"][0]["configuration"]["case"] = "lower"
        source_plan = self.client.post(base_path, json=request)
        self.assertEqual(source_plan.status_code, 200, source_plan.text)
        source_changed = source_plan.json()
        with self.session_factory() as session:
            source = session.get(DatasetFile, file_id)
            source.checksum = hashlib.sha256(b"changed source").hexdigest()
            session.commit()
        changed_result = self.client.post(
            f"{base_path}/{source_changed['id']}/confirm",
            json={
                "conversation_id": conversation_id,
                "plan_fingerprint": source_changed["plan_fingerprint"],
            },
        )
        self.assertEqual(changed_result.status_code, 409)
        with self.session_factory() as session:
            self.assertEqual(
                session.query(DatasetFile)
                .filter(DatasetFile.dataset_id == self.dataset_id)
                .count(),
                1,
            )

    def test_ba_derived_metric_with_approval_execution(self):
        file_id = self._setup_normalized_file()

        plan = {
            "steps": [
                {
                    "step_id": "derive-metric",
                    "operation_id": "ba.derived_business_metric",
                    "configuration": {
                        "left_column": "b",
                        "operator": "multiply",
                        "right_column": "a",
                        "output_column": "metric_ab",
                    },
                }
            ],
            "approvals": [
                {
                    "step_id": "derive-metric",
                    "operation_id": "ba.derived_business_metric",
                    "configuration": {
                        "left_column": "b",
                        "operator": "multiply",
                        "right_column": "a",
                        "output_column": "metric_ab",
                    },
                    "approved_approvals": ["approved_business_metric_definition"],
                }
            ],
        }

        response = self.client.post(
            f"/api/v1/datasets/{self.dataset_id}/files/{file_id}/preprocess",
            json=plan,
        )
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertEqual(data["status"], "Completed")
        self.assertEqual(data["artifact"]["columns"], 4)
        exec_id = data["id"]

        dl_resp = self.client.get(
            f"/api/v1/datasets/{self.dataset_id}/files/{file_id}/preprocess/{exec_id}/artifact"
        )
        self.assertEqual(dl_resp.status_code, 200)
        table = pq.read_table(BytesIO(dl_resp.content))
        self.assertIn("metric_ab", table.column_names)
        # a=[1, 2, 3, 4], b=[10.0, 20.0, 30.0, 40.0] -> a*b = [10.0, 40.0, 90.0, 160.0]
        self.assertEqual(table.column("metric_ab").to_pylist(), [10.0, 40.0, 90.0, 160.0])

    def test_missing_approval_fails_with_invalid_plan(self):
        file_id = self._setup_normalized_file()

        plan_no_approval = {
            "steps": [
                {
                    "step_id": "derive-metric",
                    "operation_id": "ba.derived_business_metric",
                    "configuration": {
                        "left_column": "b",
                        "operator": "multiply",
                        "right_column": "a",
                        "output_column": "metric_ab",
                    },
                }
            ],
            "approvals": [],
        }

        response = self.client.post(
            f"/api/v1/datasets/{self.dataset_id}/files/{file_id}/preprocess",
            json=plan_no_approval,
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["detail"]["code"], "invalid_plan")

    def test_unsupported_request_fields_rejected(self):
        file_id = self._setup_normalized_file()

        response = self.client.post(
            f"/api/v1/datasets/{self.dataset_id}/files/{file_id}/preprocess",
            json={
                "steps": [],
                "unsupported_key": 123,
            },
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["detail"]["code"], "invalid_configuration")

    def test_step_unsupported_fields_rejected(self):
        file_id = self._setup_normalized_file()

        response = self.client.post(
            f"/api/v1/datasets/{self.dataset_id}/files/{file_id}/preprocess",
            json={
                "steps": [
                    {
                        "step_id": "s1",
                        "operation_id": "da.string_normalization",
                        "extra_key": True,
                    }
                ],
            },
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["detail"]["code"], "invalid_configuration")

    def test_invalid_table_index_rejected(self):
        file_id = self._setup_normalized_file()

        response = self.client.post(
            f"/api/v1/datasets/{self.dataset_id}/files/{file_id}/preprocess",
            json={"table_index": 999, "steps": []},
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["detail"]["code"], "unknown_table")

    def test_idempotency_and_cached_replay(self):
        file_id = self._setup_normalized_file()

        plan = {
            "steps": [
                {
                    "step_id": "step-trim",
                    "operation_id": "da.string_normalization",
                    "configuration": {"columns": ["c"], "trim": True},
                }
            ],
            "approvals": [
                {
                    "step_id": "step-trim",
                    "operation_id": "da.string_normalization",
                    "configuration": {"columns": ["c"], "trim": True},
                    "approved_approvals": ["approved_normalization_policy"],
                }
            ],
        }

        resp1 = self.client.post(
            f"/api/v1/datasets/{self.dataset_id}/files/{file_id}/preprocess",
            json=plan,
        )
        self.assertEqual(resp1.status_code, 200)
        id1 = resp1.json()["id"]

        # Second call without recompute returns the cached execution
        resp2 = self.client.post(
            f"/api/v1/datasets/{self.dataset_id}/files/{file_id}/preprocess",
            json=plan,
        )
        self.assertEqual(resp2.status_code, 200)
        self.assertEqual(resp2.json()["id"], id1)

        # Call with recompute=True recomputes
        resp3 = self.client.post(
            f"/api/v1/datasets/{self.dataset_id}/files/{file_id}/preprocess",
            json={**plan, "recompute": True},
        )
        self.assertEqual(resp3.status_code, 200)
        self.assertEqual(resp3.json()["id"], id1)
        self.assertEqual(resp3.json()["status"], "Completed")

    def test_step_runtime_failure_records_failed_execution(self):
        file_id = self._setup_normalized_file()

        # Divide by zero with error policy
        plan_failing = {
            "steps": [
                {
                    "step_id": "divide-step",
                    "operation_id": "ba.derived_business_metric",
                    "configuration": {
                        "left_column": "a",
                        "operator": "divide",
                        "right_column": "b",
                        "output_column": "div_ab",
                        "divide_by_zero": "error",
                    },
                }
            ],
            "approvals": [
                {
                    "step_id": "divide-step",
                    "operation_id": "ba.derived_business_metric",
                    "configuration": {
                        "left_column": "a",
                        "operator": "divide",
                        "right_column": "b",
                        "output_column": "div_ab",
                        "divide_by_zero": "error",
                    },
                    "approved_approvals": ["approved_business_metric_definition"],
                }
            ],
        }

        # Modify column b to contain a 0.0 to trigger divide-by-zero
        table_with_zero = pa.table(
            {
                "a": pa.array([1, 2], type=pa.int64()),
                "b": pa.array([10.0, 0.0], type=pa.float64()),
                "c": pa.array(["x", "y"], type=pa.string()),
            }
        )
        buf = BytesIO()
        pq.write_table(table_with_zero, buf)
        up = self.client.post(
            f"/api/v1/datasets/{self.dataset_id}/files",
            files={"file": ("zero.parquet", buf.getvalue(), "application/vnd.apache.parquet")},
        )
        f_zero_id = up.json()["file"]["id"]
        self.client.post(f"/api/v1/datasets/{self.dataset_id}/files/{f_zero_id}/normalize")

        response = self.client.post(
            f"/api/v1/datasets/{self.dataset_id}/files/{f_zero_id}/preprocess",
            json=plan_failing,
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["status"], "Failed")
        self.assertIsNotNone(data["error"])
        self.assertEqual(data["error"]["code"], "step_execution_failed")
        self.assertIsNone(data["artifact"])

    def test_list_and_get_preprocessing_executions(self):
        file_id = self._setup_normalized_file()

        plan = {
            "steps": [
                {
                    "step_id": "step-trim",
                    "operation_id": "da.string_normalization",
                    "configuration": {"columns": ["c"], "trim": True},
                }
            ],
            "approvals": [
                {
                    "step_id": "step-trim",
                    "operation_id": "da.string_normalization",
                    "configuration": {"columns": ["c"], "trim": True},
                    "approved_approvals": ["approved_normalization_policy"],
                }
            ],
        }

        post_resp = self.client.post(
            f"/api/v1/datasets/{self.dataset_id}/files/{file_id}/preprocess",
            json=plan,
        )
        self.assertEqual(post_resp.status_code, 200)
        exec_id = post_resp.json()["id"]

        # List
        list_resp = self.client.get(
            f"/api/v1/datasets/{self.dataset_id}/files/{file_id}/preprocess"
        )
        self.assertEqual(list_resp.status_code, 200)
        data = list_resp.json()
        self.assertEqual(data["total"], 1)
        self.assertEqual(len(data["items"]), 1)
        self.assertEqual(data["items"][0]["id"], exec_id)

        # Get
        get_resp = self.client.get(
            f"/api/v1/datasets/{self.dataset_id}/files/{file_id}/preprocess/{exec_id}"
        )
        self.assertEqual(get_resp.status_code, 200)
        self.assertEqual(get_resp.json()["id"], exec_id)
        self.assertEqual(get_resp.json()["status"], "Completed")

        # 404 for nonexistent
        not_found = self.client.get(
            f"/api/v1/datasets/{self.dataset_id}/files/{file_id}/preprocess/99999"
        )
        self.assertEqual(not_found.status_code, 404)

    def test_concurrency_conflicts_with_active_locks(self):
        file_id = self._setup_normalized_file()

        # 1. Active preprocessing lock conflicts with concurrent preprocessing
        self.held_locks.add(f"{self.dataset_id}:preprocessing:{file_id}")
        conflict_resp = self.client.post(
            f"/api/v1/datasets/{self.dataset_id}/files/{file_id}/preprocess",
            json={"steps": []},
        )
        self.assertEqual(conflict_resp.status_code, 409)
        self.assertEqual(conflict_resp.json()["detail"]["code"], "preprocessing_in_progress")
        self.held_locks.remove(f"{self.dataset_id}:preprocessing:{file_id}")

        # 2. Active normalization lock conflicts with preprocessing
        self.held_locks.add(f"{self.dataset_id}:normalization:{file_id}")
        conflict_norm = self.client.post(
            f"/api/v1/datasets/{self.dataset_id}/files/{file_id}/preprocess",
            json={"steps": []},
        )
        self.assertEqual(conflict_norm.status_code, 409)
        self.assertEqual(conflict_norm.json()["detail"]["code"], "normalization_in_progress")
        self.held_locks.remove(f"{self.dataset_id}:normalization:{file_id}")

        # 3. Active preprocessing lock conflicts with normalization
        self.held_locks.add(f"{self.dataset_id}:preprocessing:{file_id}")
        conflict_norm_run = self.client.post(
            f"/api/v1/datasets/{self.dataset_id}/files/{file_id}/normalize"
        )
        self.assertEqual(conflict_norm_run.status_code, 409)
        self.assertEqual(conflict_norm_run.json()["detail"]["code"], "preprocessing_in_progress")
        self.held_locks.remove(f"{self.dataset_id}:preprocessing:{file_id}")

        # 4. Active preprocessing lock conflicts with dataset deletion
        self.held_locks.add(f"{self.dataset_id}:preprocessing:{file_id}")
        del_conflict = self.client.delete(f"/api/v1/datasets/{self.dataset_id}")
        self.assertEqual(del_conflict.status_code, 409)
        self.assertEqual(del_conflict.json()["detail"]["code"], "preprocessing_in_progress")
        self.held_locks.remove(f"{self.dataset_id}:preprocessing:{file_id}")

    def test_dataset_deletion_removes_preprocessing_artifacts_and_records(self):
        file_id = self._setup_normalized_file()

        plan = {
            "steps": [
                {
                    "step_id": "step-trim",
                    "operation_id": "da.string_normalization",
                    "configuration": {"columns": ["c"], "trim": True},
                }
            ],
            "approvals": [
                {
                    "step_id": "step-trim",
                    "operation_id": "da.string_normalization",
                    "configuration": {"columns": ["c"], "trim": True},
                    "approved_approvals": ["approved_normalization_policy"],
                }
            ],
        }

        resp = self.client.post(
            f"/api/v1/datasets/{self.dataset_id}/files/{file_id}/preprocess",
            json=plan,
        )
        self.assertEqual(resp.status_code, 200)
        exec_id = resp.json()["id"]
        artifact_key = resp.json()["artifact"]["storage_key"]
        self.assertIn(("insightos-processed", artifact_key), self.storage.objects)

        # Delete dataset
        del_resp = self.client.delete(f"/api/v1/datasets/{self.dataset_id}")
        self.assertEqual(del_resp.status_code, 200)

        # Verify storage artifact is deleted
        self.assertNotIn(("insightos-processed", artifact_key), self.storage.objects)

        # Verify DB record is cascaded
        session = self.session_factory()
        record = session.get(PreprocessingExecution, exec_id)
        self.assertIsNone(record)
        session.close()


if __name__ == "__main__":
    unittest.main()
