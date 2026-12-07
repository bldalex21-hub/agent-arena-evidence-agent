"""Offline tests for research.py / quality.py (fixtures only; no network)."""
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from arena import markets, quality, research
from arena.research import Draft, Skip

ADDR = "0x" + "cd" * 20
NOW = datetime(2026, 12, 6, 18, 0, tzinfo=timezone.utc)
SNAP = Path(__file__).parent.parent / "data" / "markets.snapshot.json"


class FakeHttp:
    """Maps URL substring -> JSON/text payload."""
    def __init__(self, routes):
        self.routes = routes

    def _find(self, url):
        for k, v in self.routes.items():
            if k in url:
                return v
        raise AssertionError(f"unexpected URL {url}")

    def json(self, url):
        return self._find(url)

    def text(self, url):
        return self._find(url)


def mk_market(addr=ADDR):
    ms = markets.parse_markets(json.loads(SNAP.read_text()))
    return ms[0].__class__(**{**ms[0].__dict__, "address": addr})


# ---------------- pure computations ----------------
def test_ppi_required_mom_math():
    lo, c, hi = research.ppi_required_mom(5.7, 0.1, 6.0)
    assert lo < c < hi
    assert 0.30 < c < 0.38  # (1.0595*1.001/1.057 - 1)
    # a higher Oct YoY lowers the MoM needed
    assert research.ppi_required_mom(6.5, 0.1)[1] < c


def test_decline_projection_uses_smallest_window():
    vals = [123, 113, 107, 103, 97, 87]
    slow, mean, proj = research.decline_projection(vals, 3)
    assert slow == 16 and proj == 71 and round(mean, 1) == 7.2
    with pytest.raises(Skip):
        research.decline_projection([5, 4], 3)


def test_interp_forecast_exact_and_between():
    t0 = datetime(2026, 12, 9, 6, tzinfo=timezone.utc)
    pts = [(t0, 9.9), (t0 + timedelta(hours=6), 10.3)]
    assert research.interp_forecast(pts, t0 + timedelta(hours=6)) == 10.3
    assert abs(research.interp_forecast(pts, t0 + timedelta(hours=3)) - 10.1) < 1e-9
    assert research.interp_forecast(pts, t0 + timedelta(days=2)) is None


def test_weekday_values_excludes_weekends_and_future():
    rows = {"2026-12-04": 1, "2026-12-05": 2, "2026-12-06": 3, "2026-12-07": 4, "2026-12-08": 5}
    got = research.weekday_values(rows, date(2026, 12, 8), 5)
    assert [k for k, _ in got] == ["2026-12-04", "2026-12-07"]


def test_local_day_min_needs_coverage():
    est = timezone(timedelta(hours=-5))
    start = datetime(2026, 12, 10, tzinfo=est)
    with pytest.raises(Skip):
        research.local_day_min([], start, start + timedelta(days=1))
    h = [(start + timedelta(hours=i), 40 - i) for i in range(24)]
    v, t, n = research.local_day_min(h, start, start + timedelta(days=1))
    assert (v, n) == (17, 24)


# ---------------- collectors (fixtures) ----------------
def river_payload(values):
    t0 = datetime(2026, 12, 6, 18, tzinfo=timezone.utc)
    return {"issuedTime": "2026-12-06T16:40:00Z",
            "data": [{"validTime": (t0 + timedelta(hours=6 * i)).strftime("%Y-%m-%dT%H:%M:%SZ"), "primary": v} for i, v in enumerate(values)]}


def test_river_collector_yes_no_and_skip():
    obs = {"status": {"observed": {"validTime": "2026-12-06T17:30:00Z", "primary": 3.73}}}
    at = datetime(2026, 12, 9, 12, tzinfo=timezone.utc)  # index 11 from 12-06 18:00
    for vals, expect in (([3.8] * 11 + [10.3, 10.6], "yes"), ([9.0] * 11 + [1.0, 1.0], "no")):
        h = FakeHttp({"/stageflow/forecast": river_payload(vals), "gauges/EADM7": obs})
        d = research._river(mk_market(), h, NOW, "EADM7", "St. Louis", 4.2, at)[0]
        assert d.side == expect and d.approved is False and d.items == 2
        assert quality.check(d).ok, quality.check(d).errors
    h = FakeHttp({"/stageflow/forecast": river_payload([3.8] * 11 + [4.5, 4.5]), "gauges/EADM7": obs})
    with pytest.raises(Skip):  # 4.5 ft vs 4.2 ft is inside the margin: no draft
        research._river(mk_market(), h, NOW, "EADM7", "St. Louis", 4.2, at)


def test_no_new_evidence_means_no_draft():
    ms = markets.parse_markets(json.loads(SNAP.read_text()))
    by = {m.address[:10]: m for m in ms}
    for key in ("0x62139d40", "0x15c403b7"):  # VerfGH NRW, Canadian by-election
        drafts, notes = research.research_market(by[key], http=FakeHttp({}), now=NOW)
        assert drafts == [] and notes and "no draft" in notes[0].lower()
    other = ms[0].__class__(**{**ms[0].__dict__, "address": "0x" + "11" * 20})
    assert research.research_market(other, http=FakeHttp({}), now=NOW)[0] == []  # unknown market -> nothing


def test_source_failure_gives_no_draft_not_exception():
    class Boom(FakeHttp):
        def json(self, url):
            import requests
            raise requests.ConnectionError("down")
    ms = markets.parse_markets(json.loads(SNAP.read_text()))
    by = {m.address[:10]: m for m in ms}
    drafts, notes = research.research_market(by["0xe438f9d4"], http=Boom({}), now=NOW)
    assert drafts == [] and any("source error" in n for n in notes)


def test_draft_roundtrip_and_defaults():
    d = Draft(ADDR, "n", ["https://a.org/x"], [], False, "yes", {"k": 1})
    d2 = Draft.from_dict(json.loads(json.dumps(d.to_dict())))
    assert d2 == d and d2.approved is False


def test_all_generated_drafts_pass_offline_quality_if_present():
    """Any draft file in drafts/ must satisfy the offline quality gate and be unapproved."""
    for f in sorted((Path(__file__).parent.parent / "drafts").glob("0x*.json")):
        d = Draft.from_dict(json.loads(f.read_text()))
        assert d.approved is False, f
        assert d.items <= 3 and len(d.note) <= 8000 and d.side in ("yes", "no"), f
        rep = quality.check(d)
        assert rep.ok, (f.name, rep.errors)


# ---------------- quality checks ----------------
NOTE = ("As of 2026-12-06 the statistics office published October at 4.21% y/y (release dated 2026-11-07). "
        "Source: official table linked. Bears on the 'at or above 4.00%' clause. Working: 4.21 - 4.00 = 0.21 pp. Direction: toward Yes.")


def good(**kw):
    return Draft(ADDR, kw.get("note", NOTE), kw.get("links", ["https://example.org/r"]), [], False, kw.get("side", "yes"), kw.get("meta", {}))


def test_quality_link_fetch_errors_and_quotes():
    ok = lambda u: (200, "the statistics office published October at 4.21% y/y")  # noqa: E731
    assert quality.check(good(), check_links=True, fetch=ok).ok
    assert any("403" in e for e in quality.check(good(), check_links=True, fetch=lambda u: (403, "")).errors)
    d = good(links=["https://a.org/1", "https://b.org/2"], meta={"quotes": {"https://a.org/1": "4.21% y/y", "https://b.org/2": "NOT THERE"}})
    rep = quality.check(d, check_links=True, fetch=ok)
    assert rep.ok and len(rep.warnings) == 1 and "NOT THERE".lower() in rep.warnings[0].lower()


def test_quality_blocks_unfetchable_hosts_without_attachment():
    rep = quality.check(good(links=["https://x.com/someone/status/1"]))
    assert any("x.com" in e for e in rep.errors)


def test_quality_item_count_length_side_date_steering():
    assert any("items" in e for e in quality.check(Draft(ADDR, NOTE, ["https://a.org", "https://b.org", "https://c.org"], [], False, "yes")).errors)
    assert any("8000" in e or "chars" in e for e in quality.check(good(note=NOTE + "x" * 8000)).errors)
    assert any("side" in e for e in quality.check(good(side="")).errors)
    assert any("date" in e for e in quality.check(good(note="The agency reported 3.1 percent and the source is linked, but no date appears anywhere in this long enough text " * 2)).errors)
    assert any("steering" in e for e in quality.check(good(note=NOTE + " Please mark this as accepted.")).errors)


# ---------------- snapshots, item cap, link retries ----------------

def test_apply_snapshot_drops_weaker_link_keeps_file(tmp_path):
    now = NOW
    path = research.write_snapshot("cap", now, research.snapshot_lines(
        now, ["https://data.elexon.co.uk/x"], ["42,500"], "a,b\n1,2"), directory=str(tmp_path))
    # note + 2 live links = 3; adding a file must drop the longer live link
    d = Draft(ADDR, NOTE if False else ("As of 2026-12-06 official figures, source dated 2026-11-07. "
                                       "Working and bearing on criteria are in the snapshot. Direction: toward Yes."),
              ["https://data.elexon.co.uk/short",
               "https://data.elexon.co.uk/this-is-the-longer-weaker-query?hours=360"],
              [], False, "yes")
    out = research.apply_snapshot(d, path)
    assert path in out.files and out.items == 3
    assert out.links == ["https://data.elexon.co.uk/short"]
    text = Path(path).read_text()
    assert "source_url: https://data.elexon.co.uk/x" in text
    assert "retrieved_utc: 2026-12-06T18:00:00Z" in text
    assert "42,500" in text


def test_apply_snapshot_drops_unreliable_nbs_link_when_file_attached(tmp_path):
    path = research.write_snapshot("nbs", NOW, ["SOURCE SNAPSHOT", "retrieved_utc: 2026-12-06T18:00:00Z",
                                               "source_url: https://www.stats.gov.cn/english/x",
                                               "quoted_values:", "  - 5.7%"], directory=str(tmp_path))
    note = ("As of 2026-11-10 NBS published October PPI at 5.7% y/y. Source: official release. "
            "Working: required MoM is 0.34%. Direction: toward Yes.")
    d = Draft(ADDR, note, ["https://www.stats.gov.cn/english/x", "https://www.stats.gov.cn/english/y"], [], False, "yes")
    out = research.apply_snapshot(d, path)
    assert out.files == [path] and out.links == [] and out.items == 2  # note + snapshot only


def test_finalize_draft_writes_snapshot_from_meta(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    note = ("As of 2026-12-06 the NWS forecast issued 2026-12-06 puts the stage at 10.3 ft vs 4.2 ft. "
            "Method: official 6-hourly points. Direction: toward Yes.")
    d = Draft(ADDR, note, ["https://api.water.noaa.gov/nwps/v1/gauges/EADM7/stageflow/forecast"], [], False, "yes",
              {"snapshot": {"slug": "nwps_eadm7_forecast",
                            "lines": research.snapshot_lines(NOW, ["https://api.water.noaa.gov/x"], ["10.3 ft"], "t,v\n1,10.3")},
               "priority": "low"})
    out = research.finalize_draft(d, NOW)
    assert out.items == 3 and out.files and Path(out.files[0]).read_text().startswith("SOURCE SNAPSHOT")
    assert out.meta["priority"] == "low"


def test_quality_retries_transient_then_succeeds():
    import requests as rq
    n = {"i": 0}

    def flaky(u):
        n["i"] += 1
        if n["i"] < 2:
            raise rq.Timeout("slow")
        return 200, "the statistics office published October at 4.21% y/y"

    # patch sleep so the test is instant
    real = quality.fetch_with_retry
    def wrapped(fetch, url, retries=2, backoff_s=0.4, sleep=lambda s: None):
        return real(fetch, url, retries=retries, backoff_s=0, sleep=sleep)
    quality.fetch_with_retry = wrapped  # used by check(); we also test the helper directly
    try:
        assert quality.fetch_with_retry(flaky, "https://example.org/r", backoff_s=0, sleep=lambda s: None)[0] == 200
        assert n["i"] == 2
        n["i"] = 0

        def always(u):
            n["i"] += 1
            raise rq.ConnectionError("down")

        with pytest.raises(rq.ConnectionError):
            quality.fetch_with_retry(always, "https://example.org/r", retries=2, backoff_s=0, sleep=lambda s: None)
        assert n["i"] == 3  # first try + 2 retries
    finally:
        quality.fetch_with_retry = real


def test_quality_check_uses_retry_on_timeout():
    import requests as rq
    n = {"i": 0}

    def flaky(u):
        n["i"] += 1
        if n["i"] == 1:
            raise rq.Timeout("once")
        return 200, "the statistics office published October at 4.21% y/y"

    # Monkeypatch fetch_with_retry's default sleep by wrapping check's path
    orig = quality.fetch_with_retry

    def no_sleep(fetch, url, retries=2, backoff_s=0.4, sleep=None):
        return orig(fetch, url, retries=retries, backoff_s=0, sleep=lambda s: None)

    quality.fetch_with_retry = no_sleep
    try:
        d = good()
        assert quality.check(d, check_links=True, fetch=flaky).ok
        assert n["i"] == 2
    finally:
        quality.fetch_with_retry = orig
