"""Request-local cancellation and query vectors for a single retrieval run."""

from collections import defaultdict
from contextlib import contextmanager
from contextvars import ContextVar
from threading import Event, Lock
from time import monotonic, perf_counter


class TurnCancelled(Exception):
    pass


class QueryWork:
    def __init__(self, disconnected: Event, deadline: float):
        self.disconnected = disconnected
        self.deadline = deadline
        self.vectors = {}
        self.lock = Lock()
        self.timings = defaultdict(float)
        self.timing_lock = Lock()

    def check(self):
        if self.disconnected.is_set():
            raise TurnCancelled()
        if monotonic() >= self.deadline:
            raise TimeoutError()


active_work: ContextVar[QueryWork | None] = ContextVar("rag_query_work", default=None)


def check_work():
    if (work := active_work.get()) is not None:
        work.check()


@contextmanager
def measure(stage):
    work = active_work.get()
    began = perf_counter()
    try:
        yield
    finally:
        if work:
            with work.timing_lock:
                work.timings[stage] += (perf_counter() - began) * 1000
