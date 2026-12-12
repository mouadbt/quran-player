"""Work the user has to wait for. While one runs, the app takes no input."""

import time

GRACE = 0.15  # seconds; anything faster passes without showing the indicator


class Task:
    def __init__(self, label):
        self.label = label
        self.started = time.monotonic()
        self.total = 0  # known amount of work, 0 when unknown
        self.finished = []  # grows up to total, from any thread

    @property
    def age(self):
        return time.monotonic() - self.started

    @property
    def visible(self):
        return self.age >= GRACE
