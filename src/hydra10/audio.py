from __future__ import annotations

import shutil
import subprocess

import numpy as np


class AudioError(RuntimeError):
    pass


def default_monitor() -> str | None:
    try:
        sink = subprocess.check_output(["pactl", "get-default-sink"], text=True).strip()
    except (FileNotFoundError, subprocess.CalledProcessError):
        return None
    return f"{sink}.monitor" if sink else None


def list_monitors() -> list[str]:
    try:
        output = subprocess.check_output(["pactl", "list", "short", "sinks"], text=True)
    except (FileNotFoundError, subprocess.CalledProcessError):
        return []
    monitors = []
    for line in output.splitlines():
        fields = line.split("\t")
        if len(fields) >= 2:
            monitors.append(f"{fields[1]}.monitor")
    return monitors


class ParecSource:
    def __init__(self, monitor: str | None = None, sample_rate: int = 48000):
        self.monitor = monitor or default_monitor()
        if not self.monitor:
            raise AudioError("No monitor source found. Run `hydra audio devices`.")
        self.sample_rate = sample_rate
        self.process: subprocess.Popen | None = None

    def open(self) -> None:
        if shutil.which("parec") is None:
            raise AudioError(
                "parec not found. Install PipeWire/PulseAudio tools, then run `hydra10 audio devices`."
            )
        command = [
            "parec",
            f"--device={self.monitor}",
            "--format=float32le",
            f"--rate={self.sample_rate}",
            "--channels=1",
            "--latency-msec=20",
        ]
        self.process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

    def read(self, frames: int) -> np.ndarray:
        if self.process is None or self.process.stdout is None:
            raise AudioError("audio source is not open")
        raw = self.process.stdout.read(frames * 4)
        if not raw:
            raise AudioError(
                f"no audio from monitor {self.monitor}; run `hydra10 audio devices` "
                "and pass --monitor <name>"
            )
        return np.frombuffer(raw, dtype="<f4")

    def close(self) -> None:
        if self.process is not None:
            self.process.terminate()
            self.process = None


class SilentSource:
    def read(self, frames: int) -> np.ndarray:
        return np.zeros(frames, dtype=np.float32)

    def close(self) -> None:
        pass
