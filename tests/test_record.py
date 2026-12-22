from condorium.analytics import traces
from condorium.record import record_result


def test_record_creates_the_track_record_file(sandbox):
    eval_id = "record-test"
    traces.save_eval({"eval_id": eval_id, "idea": {"title": "Compost Courier"},
                      "synthesis": {"verdict": "GO"}})
    record_result(eval_id, "shipped")
    text = (sandbox / "track_record.md").read_text(encoding="utf-8")
    assert text.startswith("# Track record")
    assert f"| {eval_id} | Compost Courier | GO | shipped |" in text
