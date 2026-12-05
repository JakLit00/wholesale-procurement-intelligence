from datetime import datetime

import pytest

from deploy.ec2.check_pipeline_completion import pipeline_finished


def scheduled_run(
    state: str = "success",
    run_after: str = "2026-12-07T17:00:00+00:00",
    end_date: str | None = "2026-12-07T17:03:00+00:00",
):
    return {
        "run_id": f"scheduled__{run_after}",
        "state": state,
        "run_after": run_after,
        "end_date": end_date,
    }


@pytest.mark.parametrize("state", ["success", "failed"])
def test_completed_scheduled_run(state):
    now = datetime.fromisoformat("2026-12-07T18:05:00+01:00")

    assert pipeline_finished([scheduled_run(state)], now)


@pytest.mark.parametrize("state", ["running", "queued"])
def test_unfinished_scheduled_run(state):
    now = datetime.fromisoformat("2026-12-07T18:05:00+01:00")

    assert not pipeline_finished(
        [scheduled_run(state, end_date=None)],
        now,
    )


def test_stale_scheduled_run():
    now = datetime.fromisoformat("2026-12-08T18:05:00+01:00")

    assert not pipeline_finished([scheduled_run()], now)


def test_manual_run_only():
    now = datetime.fromisoformat("2026-12-07T18:05:00+01:00")
    run = scheduled_run()
    run["run_id"] = "manual__test"

    assert not pipeline_finished([run], now)


def test_active_manual_run_prevents_shutdown():
    now = datetime.fromisoformat("2026-12-07T18:05:00+01:00")
    manual_run = scheduled_run("running", end_date=None)
    manual_run["run_id"] = "manual__test"

    assert not pipeline_finished(
        [scheduled_run(), manual_run],
        now,
    )


def test_weekend():
    now = datetime.fromisoformat("2026-12-12T18:05:00+01:00")

    assert not pipeline_finished([scheduled_run()], now)


def test_before_scheduled_time():
    now = datetime.fromisoformat("2026-12-07T17:55:00+01:00")

    assert not pipeline_finished([scheduled_run()], now)


def test_missing_end_date():
    now = datetime.fromisoformat("2026-12-07T18:05:00+01:00")

    assert not pipeline_finished(
        [scheduled_run(end_date=None)],
        now,
    )


def test_no_runs():
    now = datetime.fromisoformat("2026-12-07T18:05:00+01:00")

    assert not pipeline_finished([], now)


def test_summer_time():
    now = datetime.fromisoformat("2026-07-06T18:05:00+02:00")
    run = scheduled_run(
        run_after="2026-07-06T16:00:00+00:00",
        end_date="2026-07-06T16:03:00+00:00",
    )

    assert pipeline_finished([run], now)