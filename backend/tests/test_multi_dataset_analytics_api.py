import unittest
from contextlib import ExitStack
from unittest.mock import patch

import pyarrow as pa
from tests.auth_support import authenticated_client
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import main
from app.database import Base
from app.models import Dataset, DatasetFile, Project, User
from app.multi_dataset_analytics import (
    MAX_ANALYTICS_GROUPS,
    MAX_ANALYTICS_ROWS,
    AnalyticsSource,
    JoinKey,
    Metric,
    MultiDatasetAnalyticsError,
    execute_join_aggregation,
)


class MultiDatasetAnalyticsApiTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.session_factory = sessionmaker(bind=self.engine, expire_on_commit=False)
        with self.session_factory() as session:
            self.owner = User(email="analytics-owner@example.invalid")
            other_owner = User(email="analytics-other@example.invalid")
            session.add_all([self.owner, other_owner])
            session.flush()
            project = Project(name="Analytics project", user_id=self.owner.id)
            other_project = Project(name="Private project", user_id=other_owner.id)
            session.add_all([project, other_project])
            session.flush()
            self.dataset_one = Dataset(
                name="Customer data",
                project_id=project.id,
                status="Ready",
            )
            self.dataset_two = Dataset(
                name="Sales data",
                project_id=project.id,
                status="Ready",
            )
            self.private_dataset = Dataset(
                name="Private data",
                project_id=other_project.id,
                status="Ready",
            )
            session.add_all([self.dataset_one, self.dataset_two, self.private_dataset])
            session.commit()
            self.owner_id = self.owner.id
            self.dataset_one_id = self.dataset_one.id
            self.dataset_two_id = self.dataset_two.id
            self.private_dataset_id = self.private_dataset.id

        self.sources = [
            AnalyticsSource(
                alias="customers",
                dataset_id=self.dataset_one_id,
                file_id=11,
                table_index=0,
                table=pa.table(
                    {
                        "customer_id": [1, 2],
                        "region": ["west", "east"],
                    }
                ),
                checksum="a" * 64,
            ),
            AnalyticsSource(
                alias="sales",
                dataset_id=self.dataset_two_id,
                file_id=22,
                table_index=0,
                table=pa.table(
                    {
                        "customer_id": [1, 1, 2],
                        "amount": [2, 3, 7],
                    }
                ),
                checksum="b" * 64,
            ),
        ]
        self.session_patch = patch.object(main, "SessionLocal", self.session_factory)
        self.session_patch.start()
        self.addCleanup(self.session_patch.stop)
        self.client = authenticated_client(self, main.app)

    def tearDown(self):
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def test_single_source_analytic_endpoint_uses_authenticated_source_loader(self):
        payload = {
            "source": {
                "alias": "selected", "dataset_id": self.dataset_two_id,
                "file_id": 22, "table_index": 0,
            },
            "operation": "sum", "column": "amount",
        }
        with patch.object(main, "_load_multi_dataset_sources", return_value=[self.sources[1]]) as loader:
            response = self.client.post("/api/v1/analytics/single-source/analyze", json=payload)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["result"]["value"], 12)
        self.assertEqual(response.json()["input_sources"][0]["file_id"], 22)
        self.assertEqual(loader.call_args.args[2].id, self.owner_id)
        self.assertEqual(loader.call_args.args[1][0].file_id, 22)
        payload["limit"] = 0
        self.assertEqual(self.client.post("/api/v1/analytics/single-source/analyze", json=payload).status_code, 422)

    def test_table_preview_returns_a_bounded_page_for_the_authenticated_owner(self):
        path = f"/api/v1/datasets/{self.dataset_one_id}/files/11/preview"
        with patch.object(main, "_load_multi_dataset_sources", return_value=[self.sources[0]]) as loader:
            response = self.client.get(f"{path}?offset=1&limit=1")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json(), {
            "columns": ["customer_id", "region"], "rows": [["2", "east"]],
            "offset": 1, "total_rows": 2, "total_columns": 2,
        })
        self.assertEqual(loader.call_args.args[2].id, self.owner_id)
        self.assertEqual(self.client.get(f"{path}?limit=26").status_code, 422)
        self.assertEqual(self.client.get(f"/api/v1/datasets/{self.private_dataset_id}/files/11/preview").status_code, 404)

    def test_relationship_and_analysis_endpoints_return_deterministic_results(self):
        with patch.object(main, "_load_multi_dataset_sources", return_value=self.sources):
            recommendations = self.client.post(
                "/api/v1/analytics/multi-dataset/relationships",
                json={
                    "sources": [
                        {
                            "alias": "customers",
                            "dataset_id": self.dataset_one_id,
                            "file_id": 11,
                        },
                        {
                            "alias": "sales",
                            "dataset_id": self.dataset_two_id,
                            "file_id": 22,
                        },
                    ]
                },
            )
            analysis = self.client.post(
                "/api/v1/analytics/multi-dataset/analyze",
                json={
                    "sources": [
                        {
                            "alias": "customers",
                            "dataset_id": self.dataset_one_id,
                            "file_id": 11,
                        },
                        {
                            "alias": "sales",
                            "dataset_id": self.dataset_two_id,
                            "file_id": 22,
                        },
                    ],
                    "joins": [
                        {
                            "left_key": {"alias": "customers", "column": "customer_id"},
                            "right_key": {"alias": "sales", "column": "customer_id"},
                            "join_type": "inner",
                        }
                    ],
                    "dimensions": [{"alias": "customers", "column": "region"}],
                    "metrics": [
                        {
                            "name": "sales_total",
                            "operation": "sum",
                            "column": {"alias": "sales", "column": "amount"},
                        }
                    ],
                },
            )

        self.assertEqual(recommendations.status_code, 200, recommendations.text)
        self.assertTrue(recommendations.json()["recommendations"])
        self.assertEqual(analysis.status_code, 200, analysis.text)
        self.assertEqual(analysis.json()["joined_row_count"], 3)
        self.assertEqual(
            analysis.json()["results"],
            [
                {"customers.region": "east", "sales_total": 7},
                {"customers.region": "west", "sales_total": 5},
            ],
        )

    def test_single_source_analysis_accepts_zero_joins_and_preserves_source_identity(self):
        source = AnalyticsSource(
            alias="selected",
            dataset_id=self.dataset_one_id,
            file_id=11,
            table_index=0,
            table=pa.table(
                {
                    "payment_status": ["captured", "failed", "captured", "refunded"],
                    "course_name": ["Python", "SQL", "Python", "SQL"],
                    "price": [100, 200, 300, 400],
                }
            ),
            checksum="c" * 64,
        )
        request_source = {
            "alias": "selected",
            "dataset_id": self.dataset_one_id,
            "file_id": 11,
            "table_index": 0,
        }
        with patch.object(main, "_load_multi_dataset_sources", return_value=[source]):
            counts = self.client.post(
                "/api/v1/analytics/multi-dataset/analyze",
                json={
                    "sources": [request_source],
                    "joins": [],
                    "dimensions": [{"alias": "selected", "column": "payment_status"}],
                    "metrics": [{"name": "rows", "operation": "count"}],
                },
            )
            sums = self.client.post(
                "/api/v1/analytics/multi-dataset/analyze",
                json={
                    "sources": [request_source],
                    "joins": [],
                    "dimensions": [{"alias": "selected", "column": "course_name"}],
                    "metrics": [
                        {
                            "name": "sum_price",
                            "operation": "sum",
                            "column": {"alias": "selected", "column": "price"},
                        }
                    ],
                },
            )

        self.assertEqual(counts.status_code, 200, counts.text)
        self.assertEqual(
            counts.json()["results"],
            [
                {"selected.payment_status": "captured", "rows": 2},
                {"selected.payment_status": "failed", "rows": 1},
                {"selected.payment_status": "refunded", "rows": 1},
            ],
        )
        self.assertEqual(sums.status_code, 200, sums.text)
        self.assertEqual(
            sums.json()["results"],
            [
                {"selected.course_name": "Python", "sum_price": 400},
                {"selected.course_name": "SQL", "sum_price": 600},
            ],
        )
        result = sums.json()
        self.assertEqual(
            result["input_sources"],
            [
                {
                    "alias": "selected",
                    "dataset_id": self.dataset_one_id,
                    "file_id": 11,
                    "table_index": 0,
                    "source_sha256": "c" * 64,
                    "row_count": 4,
                }
            ],
        )
        self.assertEqual(result["join_evidence"], [])
        self.assertRegex(result["execution_fingerprint"], r"^[a-f0-9]{64}$")

    def test_single_source_aggregation_reports_missing_values_and_rejects_text_sums(self):
        source = AnalyticsSource(
            alias="selected",
            dataset_id=1,
            file_id=2,
            table_index=0,
            table=pa.table(
                {
                    "category": ["a", "a", "b"],
                    "amount": pa.array([1.5, None, None], type=pa.float64()),
                }
            ),
            checksum="d" * 64,
        )
        result = execute_join_aggregation(
            [source],
            [],
            [JoinKey("selected", "category")],
            [Metric("sum_amount", "sum", JoinKey("selected", "amount"))],
        )
        self.assertEqual(
            result["results"],
            [
                {"selected.category": "a", "sum_amount": 1.5},
                {"selected.category": "b", "sum_amount": None},
            ],
        )
        self.assertEqual(
            [
                (
                    item["metrics"][0]["valid_count"],
                    item["metrics"][0]["missing_count"],
                )
                for item in result["result_evidence"]
            ],
            [(1, 1), (0, 1)],
        )

        nonnumeric_source = AnalyticsSource(
            alias="selected",
            dataset_id=1,
            file_id=3,
            table_index=0,
            table=pa.table({"category": ["a"], "amount": ["not numeric"]}),
            checksum="e" * 64,
        )
        with self.assertRaises(MultiDatasetAnalyticsError) as raised:
            execute_join_aggregation(
                [nonnumeric_source],
                [],
                [JoinKey("selected", "category")],
                [Metric("sum_amount", "sum", JoinKey("selected", "amount"))],
            )
        self.assertEqual(raised.exception.code, "invalid_metric_type")

    def test_single_source_aggregation_keeps_row_and_group_limits(self):
        too_many_rows = AnalyticsSource(
            alias="selected",
            dataset_id=1,
            file_id=2,
            table_index=0,
            table=pa.table({"category": list(range(MAX_ANALYTICS_ROWS + 1))}),
            checksum="f" * 64,
        )
        with self.assertRaises(MultiDatasetAnalyticsError) as row_error:
            execute_join_aggregation(
                [too_many_rows],
                [],
                [JoinKey("selected", "category")],
                [Metric("rows", "count")],
            )
        self.assertEqual(row_error.exception.code, "row_limit")

        too_many_groups = AnalyticsSource(
            alias="selected",
            dataset_id=1,
            file_id=3,
            table_index=0,
            table=pa.table({"category": list(range(MAX_ANALYTICS_GROUPS + 1))}),
            checksum="a" * 64,
        )
        with self.assertRaises(MultiDatasetAnalyticsError) as group_error:
            execute_join_aggregation(
                [too_many_groups],
                [],
                [JoinKey("selected", "category")],
                [Metric("rows", "count")],
            )
        self.assertEqual(group_error.exception.code, "group_limit")

    def test_single_source_contract_does_not_weaken_join_recommendation_or_dashboard_validation(self):
        response = self.client.post(
            "/api/v1/analytics/multi-dataset/relationships",
            json={
                "sources": [
                    {
                        "alias": "selected",
                        "dataset_id": self.dataset_one_id,
                        "file_id": 11,
                    }
                ]
            },
        )
        self.assertEqual(response.status_code, 422)

        with self.assertRaises(ValueError):
            main.DashboardDefinitionRequest.model_validate(
                {
                    "title": "Single-source request",
                    "analysis_request": {
                        "sources": [
                            {
                                "alias": "selected",
                                "dataset_id": self.dataset_one_id,
                                "file_id": 11,
                            }
                        ],
                        "joins": [],
                        "metrics": [{"name": "rows", "operation": "count"}],
                    },
                }
            )

    def test_invalid_join_request_is_rejected_by_api_validation(self):
        response = self.client.post(
            "/api/v1/analytics/multi-dataset/analyze",
            json={
                "sources": [
                    {"alias": "left", "dataset_id": self.dataset_one_id, "file_id": 1},
                    {"alias": "right", "dataset_id": self.dataset_two_id, "file_id": 2},
                ],
                "joins": [],
                "metrics": [{"name": "rows", "operation": "count"}],
                "unexpected_sql": "SELECT *",
            },
        )
        self.assertEqual(response.status_code, 422)

    def test_invalid_join_order_is_rejected_before_loading_artifacts(self):
        with patch.object(main, "_load_multi_dataset_sources") as load_sources:
            response = self.client.post(
                "/api/v1/analytics/multi-dataset/analyze",
                json={
                    "sources": [
                        {"alias": "left", "dataset_id": self.dataset_one_id, "file_id": 1},
                        {"alias": "right", "dataset_id": self.dataset_two_id, "file_id": 2},
                    ],
                    "joins": [
                        {
                            "left_key": {"alias": "left", "column": "id"},
                            "right_key": {"alias": "left", "column": "id"},
                            "join_type": "inner",
                        }
                    ],
                    "metrics": [{"name": "rows", "operation": "count"}],
                },
            )
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["detail"]["code"], "invalid_join_order")
        load_sources.assert_not_called()

    def test_each_dataset_is_owner_checked_before_source_loading(self):
        with self.session_factory() as session:
            private_owner = session.query(User).filter_by(
                email="analytics-other@example.invalid"
            ).one()
            owned_file = DatasetFile(
                dataset_id=self.dataset_one_id,
                filename="owned-source.csv",
                storage_key=f"{self.dataset_one_id}/owned-source.csv",
                file_size_bytes=10,
                checksum="a" * 64,
                status="Ready",
            )
            session.add(owned_file)
            session.commit()
            request = main.MultiDatasetRecommendationRequest(
                sources=[
                    main.MultiDatasetSourceRequest(
                        alias="owned",
                        dataset_id=self.dataset_one_id,
                        file_id=owned_file.id,
                    ),
                    main.MultiDatasetSourceRequest(
                        alias="private",
                        dataset_id=self.private_dataset_id,
                        file_id=91,
                    ),
                ]
            )
            with ExitStack() as cleanup, patch.object(
                main,
                "get_storage_client",
            ) as storage:
                with self.assertRaises(main.HTTPException) as raised:
                    main._load_multi_dataset_sources(
                        session,
                        request.sources,
                        self.owner,
                        cleanup,
                    )
            self.assertEqual(raised.exception.status_code, 404)
            storage.assert_not_called()
            self.assertNotEqual(private_owner.id, self.owner_id)

    def test_file_id_from_another_dataset_is_rejected_before_storage_access(self):
        with self.session_factory() as session:
            foreign_file = DatasetFile(
                dataset_id=self.dataset_two_id,
                filename="other-source.csv",
                storage_key=f"{self.dataset_two_id}/other-source.csv",
                file_size_bytes=10,
                checksum="b" * 64,
                status="Ready",
            )
            session.add(foreign_file)
            session.commit()
            foreign_file_id = foreign_file.id

        with patch.object(main, "get_storage_client") as storage:
            response = self.client.post(
                "/api/v1/analytics/multi-dataset/analyze",
                json={
                    "sources": [
                        {
                            "alias": "selected",
                            "dataset_id": self.dataset_one_id,
                            "file_id": foreign_file_id,
                        }
                    ],
                    "joins": [],
                    "dimensions": [{"alias": "selected", "column": "region"}],
                    "metrics": [{"name": "rows", "operation": "count"}],
                },
            )
        self.assertEqual(response.status_code, 404)
        storage.assert_not_called()


if __name__ == "__main__":
    unittest.main()
