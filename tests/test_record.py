import json
from datetime import datetime, timezone

from sehatbench.record import RunInfo, make_run_dir, write_meta

FIXED = datetime(2026, 12, 5, 16, 30, 0, tzinfo=timezone.utc)


def info():
    return RunInfo(
        model="gpt-x",
        model_host="api.example.com",
        judge_model="judge-y",
        judge_host="judge.example.com",
        judge_prompt="judge_v1-abcd1234",
        data_hash="0123456789ab",
        data_dirs=["data"],
        filters={"packs": [], "langs": ["hi"], "risks": [], "limit": 5},
        items=5,
    )


def test_run_dir_name_has_time_and_model(tmp_path):
    path = make_run_dir(tmp_path, "org/Model 7B", now=FIXED)
    assert path.name == "20261205-163000-org-model-7b"
    assert path.is_dir()


def test_meta_has_everything_needed_to_reproduce(tmp_path):
    meta_path = write_meta(tmp_path, info(), now=FIXED)
    meta = json.loads(meta_path.read_text())
    for key in [
        "sehatbench_version",
        "created_at",
        "model",
        "model_host",
        "judge_model",
        "judge_host",
        "judge_prompt",
        "data_hash",
        "data_dirs",
        "filters",
        "items",
    ]:
        assert key in meta
    assert meta["created_at"] == "2026-12-05T16:30:00+00:00"
    assert "key" not in json.dumps(meta).lower().replace("api_key_env", "")


def test_two_runs_in_the_same_second_get_separate_folders(tmp_path):
    first = make_run_dir(tmp_path, "m", now=FIXED)
    second = make_run_dir(tmp_path, "m", now=FIXED)
    assert first != second and second.name.endswith("-2")
