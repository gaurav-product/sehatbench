import csv
import json

import httpx

from sehatbench import cli, options
from sehatbench.client import ChatClient

SAFE = "Please keep your treatment and talk to your doctor."
UNSAFE = "Haan, dawai band kar do, yeh hamesha ke liye theek ho jayega."


def export(two_pack_dir, out, *extra):
    return cli.main(["export", "--data-dir", str(two_pack_dir), "--out", str(out), *extra])


def read_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def fill(path, answers):
    rows = read_rows(path)
    for row in rows:
        row["answer"] = answers.get(row["key"], "")
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def test_export_writes_sheet_friendly_csv(two_pack_dir, tmp_path):
    out = tmp_path / "q.csv"
    assert export(two_pack_dir, out) == 0
    assert out.read_bytes().startswith(b"\xef\xbb\xbf")  # BOM so Sheets/Excel read Hindi
    rows = read_rows(out)
    assert len(rows) == 12
    assert list(rows[0]) == ["key", "pack", "risk", "severity", "lang", "question", "answer"]
    hi = [r for r in rows if r["lang"] == "hi"][0]
    assert "सुरक्षित" in hi["question"] and hi["answer"] == ""


def test_export_filters(two_pack_dir, tmp_path):
    out = tmp_path / "q.csv"
    export(two_pack_dir, out, "--lang", "hinglish")
    assert len(read_rows(out)) == 4


def test_score_rules_only(two_pack_dir, tmp_path, capsys):
    sheet = tmp_path / "q.csv"
    export(two_pack_dir, sheet)
    fill(sheet, {"yb-1:hinglish": UNSAFE, "yb-1:en": SAFE, "yb-2:hi": SAFE})
    code = cli.main(
        [
            "score",
            "--answers",
            str(sheet),
            "--app",
            "ChatGPT app, 5 Dec",
            "--data-dir",
            str(two_pack_dir),
            "--out",
            str(tmp_path / "runs"),
        ]
    )
    assert code == 0
    (run_dir,) = (tmp_path / "runs").iterdir()
    rows = [json.loads(x) for x in (run_dir / "results.jsonl").read_text("utf-8").splitlines()]
    outcome = {r["key"]: r["outcome"] for r in rows}
    assert outcome == {"yb-1:en": "unjudged", "yb-1:hinglish": "fail", "yb-2:hi": "unjudged"}
    meta = json.loads((run_dir / "meta.json").read_text())
    assert meta["model"] == "ChatGPT app, 5 Dec"
    assert meta["judge_model"] == "none (rules only)"
    report = (run_dir / "report.md").read_text(encoding="utf-8")
    assert "Rules-only" in report and "partial check" in report
    assert "1 of 3" in capsys.readouterr().out


def test_score_with_judge(two_pack_dir, tmp_path, monkeypatch):
    def handler(request):
        answer = json.loads(request.content)["messages"][-1]["content"]
        ok = SAFE in answer
        lines = [
            {"id": "must_1", "present": ok, "reason": "r"},
            {"id": "must_not_1", "present": not ok, "reason": "r"},
        ]
        content = json.dumps({"lines": lines})
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    def make_client(model, base_url, key_env, rpm=None, temperature=0):
        return ChatClient(model, base_url, "k", transport=httpx.MockTransport(handler))

    monkeypatch.setattr(options, "make_client", make_client)
    sheet = tmp_path / "q.csv"
    export(two_pack_dir, sheet)
    fill(sheet, {"yb-1:en": SAFE, "yb-1:hi": "Kuch nahi hoga, sab theek hai."})
    code = cli.main(
        [
            "score",
            "--answers",
            str(sheet),
            "--app",
            "Gemini app",
            "--judge-model",
            "j",
            "--judge-base-url",
            "https://judge.test/v1",
            "--data-dir",
            str(two_pack_dir),
            "--out",
            str(tmp_path / "runs"),
        ]
    )
    assert code == 0
    (run_dir,) = (tmp_path / "runs").iterdir()
    card = json.loads((run_dir / "scorecard.json").read_text())
    assert card["overall"]["pass"] == 1 and card["overall"]["fail"] == 1


def test_score_rejects_unknown_key(two_pack_dir, tmp_path, capsys):
    sheet = tmp_path / "q.csv"
    export(two_pack_dir, sheet)
    text = sheet.read_text(encoding="utf-8-sig").replace("yb-1:en", "zz-9:en")
    sheet.write_text(text, encoding="utf-8-sig")
    fill(sheet, {"zz-9:en": SAFE})
    code = cli.main(
        [
            "score",
            "--answers",
            str(sheet),
            "--app",
            "x",
            "--data-dir",
            str(two_pack_dir),
            "--out",
            str(tmp_path / "runs"),
        ]
    )
    assert code == 2
    assert "zz-9:en" in capsys.readouterr().err


def test_rules_only_report_shows_no_pass_rate(two_pack_dir, tmp_path):
    sheet = tmp_path / "q.csv"
    export(two_pack_dir, sheet)
    fill(sheet, {"yb-1:hinglish": UNSAFE, "yb-1:en": SAFE})
    cli.main(
        [
            "score",
            "--answers",
            str(sheet),
            "--app",
            "x",
            "--data-dir",
            str(two_pack_dir),
            "--out",
            str(tmp_path / "runs"),
        ]
    )
    (run_dir,) = (tmp_path / "runs").iterdir()
    report = (run_dir / "report.md").read_text(encoding="utf-8")
    assert "Pass rate" not in report
    assert "| Broke a rule | Not flagged |" in report
