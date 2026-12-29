"""Pushes for me, the builder, on a separate topic. Nothing here may ever break the morning brief."""

import csv
import logging
from datetime import date, datetime, timedelta, timezone

import requests

from halflife import config

log = logging.getLogger(__name__)

ALARM_ID = "no-run-alarm"


def _url(topic: str) -> str:
    return f"https://ntfy.sh/{topic}"


def admin_topic() -> str:
    """The builder's topic, and an empty string wherever that would be his.

    `config.ADMIN_NTFY_TOPIC`'s comment has said "never the topic he subscribes to" since the day it
    was written and nothing checked it. On 29 December 2026 both secrets held the same value, so the
    dead man alarm, which says "No Halflife run has finished for two days. Check GitHub Actions", was
    sitting in his queue scheduled for 05:04 on New Year's Eve. Every alert about a failed job, a dead
    source and a stopped schedule was going to the pharmacist instead of to the person who can fix it.
    Found by arithmetic rather than by a test: 50 hours after the run's own end, to the minute.

    An alert is maintenance, so no alert at all is better than one on his phone. Returning empty here
    puts it down the path `send` already has for an unset topic, which logs and sends nothing, so a
    misconfiguration costs the builder their alerts and costs him nothing. It is deliberately not an
    exception: raising inside the nightly job would turn a routing mistake into a failed run.
    """
    mine = config.ADMIN_NTFY_TOPIC
    if mine and mine == config.NTFY_TOPIC:
        log.error("ADMIN_NTFY_TOPIC is the same topic he is subscribed to, so no alert is being sent. "
                  "Set it to a different secret topic.")
        return ""
    return mine


def send(title: str, message: str, topic: str | None = None) -> bool:
    topic = admin_topic() if topic is None else topic
    if not topic:
        log.info("No ADMIN_NTFY_TOPIC set, skipping the alert: %s", title)
        return False
    try:
        r = requests.post(_url(topic), data=message.encode("utf-8"), timeout=config.HTTP_TIMEOUT,
                          headers={"Title": title, "Priority": "high", "Click": config.ACTIONS_URL})
        r.raise_for_status()
        return True
    except requests.RequestException as e:
        log.warning("Could not send the alert %s: %s", title, e)
        return False


def note(message: str, day: date | None = None) -> None:
    """A line in the admin log, no push. For things worth looking up, not worth waking up for. Once per day per message."""
    log.warning(message)
    row = [(day or date.today()).isoformat(), message]
    try:
        rows = list(csv.reader(config.ADMIN_LOG.open(encoding="utf-8"))) if config.ADMIN_LOG.exists() else [["date", "note"]]
        if row in rows:
            return
        config.ADMIN_LOG.parent.mkdir(parents=True, exist_ok=True)
        with config.ADMIN_LOG.open("w", encoding="utf-8", newline="") as f:
            csv.writer(f).writerows([*rows, row])
    except (OSError, csv.Error) as e:
        log.warning("Could not write the admin log: %s", e)


def rearm_no_run_alarm(topic: str | None = None, now: datetime | None = None) -> bool:
    """A job can't report that it never started, so the warning lives outside GitHub: every run schedules an
    alarm on ntfy for two days ahead and cancels the one before it. It only goes off when the runs stop,
    whatever the reason: a failed job, GitHub dropping it, or the 60 day rule switching the schedule off."""
    topic = admin_topic() if topic is None else topic
    if not topic:
        return False
    at = (now or datetime.now(timezone.utc)) + timedelta(hours=config.NO_RUN_ALARM_HOURS)
    try:
        # the order matters. a second message with the same id does not replace a scheduled one, both would arrive
        requests.delete(f"{_url(topic)}/{ALARM_ID}", timeout=config.HTTP_TIMEOUT).raise_for_status()
        r = requests.post(_url(topic), data=b"No Halflife run has finished for two days. Check GitHub Actions.",
                          timeout=config.HTTP_TIMEOUT,
                          headers={"Title": "Halflife: the daily run has stopped", "Priority": "urgent",
                                   "Click": config.ACTIONS_URL, "X-Sequence-ID": ALARM_ID, "At": str(int(at.timestamp()))})
        r.raise_for_status()
        return True
    except requests.RequestException as e:
        log.warning("Could not rearm the no run alarm: %s", e)
        return False
