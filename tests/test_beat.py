import numpy as np

from hydra10.beat import BeatDetector


def test_click_track_triggers_beats():
    detector = BeatDetector(cooldown=0.1)
    levels = np.zeros(15, dtype=np.float32)
    beats = []
    now = 0.0
    for frame in range(60):
        if frame in (10, 30, 50):
            levels = np.ones(15, dtype=np.float32)
        else:
            levels = np.zeros(15, dtype=np.float32)
        result = detector.process(levels, now)
        if result.is_beat:
            beats.append(frame)
        now += 1 / 30
    assert 10 in beats
    assert 30 in beats
    assert 50 in beats


def test_steady_tone_does_not_trigger_beats():
    detector = BeatDetector(cooldown=0.1)
    stable = np.full(15, 0.6, dtype=np.float32)
    beats = sum(
        detector.process(stable, frame / 30).is_beat
        for frame in range(60)
    )
    assert beats == 0
