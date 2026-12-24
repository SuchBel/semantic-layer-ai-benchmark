"""Semantic layer tests. No LLM calls. Tests that run SQL need the built warehouse."""
import pytest
import yaml

from semantic_layer import DB_PATH, DBT_DIR, ROOT, SemanticError, SemanticLayer

built = pytest.mark.skipif(
    not (DB_PATH.exists() and (DBT_DIR / "target" / "semantic_manifest.json").exists()),
    reason="run the loader and dbt build first",
)


@pytest.fixture(scope="module")
def layer():
    return SemanticLayer()


def total(layer, metric, **kwargs):
    return layer.query_metric(metric, **kwargs)["rows"][0][metric]


def test_catalog_matches_the_dbt_metrics(layer):
    metrics = yaml.safe_load((DBT_DIR / "models" / "semantic" / "metrics.yml").read_text(encoding="utf-8"))
    assert {m["name"] for m in metrics["metrics"]} == set(layer.catalog["metrics"])
    for default in layer.catalog["certified_defaults"].values():
        assert default.get("metric", "revenue_net") in layer.catalog["metrics"]


def test_every_metric_version_has_history():
    catalog = yaml.safe_load((ROOT / "semantic" / "catalog.yml").read_text(encoding="utf-8"))
    history = yaml.safe_load((ROOT / "semantic" / "metric_versions.yml").read_text(encoding="utf-8"))["history"]
    for name, metric in catalog["metrics"].items():
        assert any(h["metric"] in (name, "all") and h["version"] == metric["version"] for h in history), name


@pytest.mark.parametrize("filters", [
    [{"dimension": "customer_state", "op": "=", "value": "SP' or '1'='1"}],
    [{"dimension": "customer_state", "op": "=", "value": "{{ var('x') }}"}],
    [{"dimension": "customer_state", "op": "; drop table", "value": "SP"}],
    [{"dimension": "month", "op": "=", "value": "2018-13"}],
    [{"dimension": "payment_type", "op": "=", "value": "boleto"}],
    [{"dimension": "customer_state", "op": "="}],
])
def test_bad_filters_are_rejected(layer, filters):
    with pytest.raises(SemanticError):
        layer.build_where("revenue_net", filters)


def test_month_filter_becomes_a_date_range(layer):
    where = layer.build_where("revenue_net", [{"dimension": "month", "op": "=", "value": "2017-12"}])
    assert where[0].endswith(">= '2017-12-01'") and where[1].endswith("< '2018-01-01'")


def test_unknown_metric_is_rejected(layer):
    with pytest.raises(SemanticError):
        layer.describe_metric("profit")


@built
@pytest.mark.parametrize("metric, expected", [
    ("revenue_net", 13591643.70),
    ("revenue_gross", 15843553.24),
    ("payment_value", 16008872.12),
    ("orders_all_statuses", 99441),
    ("order_count", 98207),
    ("unique_customers", 96096),
    ("avg_delivery_days", 12.5582),
    ("late_delivery_rate", 6.7731),
    ("avg_review_score", 4.0864),
])
def test_certified_totals(layer, metric, expected):
    assert total(layer, metric) == pytest.approx(expected, abs=0.001)


@built
@pytest.mark.parametrize("metric, dimension", [
    ("revenue_net", "category"),
    ("revenue_net", "customer_state"),
    ("revenue_net", "seller_state"),
    ("payment_value", "payment_type"),
    ("payment_value", "customer_state"),
    ("order_count", "month"),
])
def test_splits_add_up_to_the_total(layer, metric, dimension):
    """Catches join fan-out: a grouped result must sum to the ungrouped one."""
    rows = layer.query_metric(metric, dimensions=[dimension])["rows"]
    assert sum(r[metric] for r in rows) == pytest.approx(total(layer, metric), abs=0.05)


@built
def test_every_listed_dimension_compiles(layer):
    for name, metric in layer.catalog["metrics"].items():
        for dimension in metric["dimensions"]:
            layer.query_metric(name, dimensions=[dimension])


@built
def test_revenue_cannot_be_split_by_payment_type(layer):
    with pytest.raises(SemanticError):
        layer.query_metric("revenue_net", dimensions=["payment_type"])
