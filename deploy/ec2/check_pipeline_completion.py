import json
import sys
from datetime import datetime, time
from zoneinfo import ZoneInfo

WARSAW = ZoneInfo("Europe/Warsaw")
SCHEDULED_TIME = time(18, 0)
TERMINAL_STATES = {"success", "failed"}


def pipeline_finished(runs: list[dict], now: datetime) -> bool:
    now = now.astimezone(WARSAW)

    if now.weekday() >= 5 or now.time() < SCHEDULED_TIME:
        return False

    if any(run["state"] not in TERMINAL_STATES for run in runs):
        return False

    scheduled_at = datetime.combine(
        now.date(),
        SCHEDULED_TIME,
        tzinfo=WARSAW,
    )

    for run in runs:
        if not run["run_id"].startswith("scheduled__"):
            continue

        run_after = datetime.fromisoformat(
            run["run_after"].replace("Z", "+00:00")
        )

        if run_after == scheduled_at and run.get("end_date"):
            return True

    return False


def main() -> int:
    runs = json.load(sys.stdin)

    if pipeline_finished(runs, datetime.now(WARSAW)):
        print("Scheduled pipeline finished.")
        return 0

    print("Pipeline is not ready for shutdown.")
    return 3


if __name__ == "__main__":
    sys.exit(main())