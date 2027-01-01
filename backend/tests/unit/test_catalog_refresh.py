"""Unit tests for deterministic periodic catalog refresh topic rotation."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.worker import select_auto_refresh_topic


def test_select_auto_refresh_topic_rotates_deterministically() -> None:
    topics = ["ai python", "cybersecurity", "iot esp32"]
    t0 = datetime(2027, 1, 1, 0, 0, tzinfo=UTC)
    topic_0, bucket_0 = select_auto_refresh_topic(topics, interval_hours=6, now=t0)
    topic_same, bucket_same = select_auto_refresh_topic(
        topics, interval_hours=6, now=t0 + timedelta(hours=2)
    )
    topic_1, bucket_1 = select_auto_refresh_topic(
        topics, interval_hours=6, now=t0 + timedelta(hours=6)
    )
    topic_2, _ = select_auto_refresh_topic(
        topics, interval_hours=6, now=t0 + timedelta(hours=12)
    )
    topic_wrap, _ = select_auto_refresh_topic(
        topics, interval_hours=6, now=t0 + timedelta(hours=18)
    )

    assert topic_same == topic_0
    assert bucket_same == bucket_0
    assert bucket_1 != bucket_0
    assert {topic_0, topic_1, topic_2} == set(topics)
    assert topic_wrap == topic_0
