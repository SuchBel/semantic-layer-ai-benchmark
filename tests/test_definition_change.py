import pytest
import yaml

import definition_change
from semantic_layer import CATALOG_PATH, DB_PATH, DBT_DIR, SemanticLayer

pytestmark = pytest.mark.skipif(
    not (DB_PATH.exists() and (DBT_DIR / "target" / "semantic_manifest.json").exists()),
    reason="run the loader and dbt build first",
)


def test_change_moves_revenue_and_leaves_the_certified_files_alone(tmp_path):
    before = CATALOG_PATH.read_text(encoding="utf-8")
    changed = definition_change.build_changed_layer(tmp_path / "v2")
    new = changed.query_metric("revenue_net")
    assert new["version"] == 2
    assert new["rows"][0]["revenue_net"] == pytest.approx(13496408.43, abs=0.01)
    assert SemanticLayer().query_metric("revenue_net")["rows"][0]["revenue_net"] == pytest.approx(13591643.70, abs=0.01)
    assert sum(definition_change.yearly_revenue(changed).values()) == pytest.approx(13496408.43, abs=0.05)
    assert CATALOG_PATH.read_text(encoding="utf-8") == before
    history = yaml.safe_load((tmp_path / "v2" / "metric_versions.yml").read_text(encoding="utf-8"))["history"]
    assert history[-1]["version"] == 2
