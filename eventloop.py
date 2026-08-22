# eventloop.py
# Phase 2 of ROADMAP.md — "a single-threaded event loop", as scoped:
# actor-based concurrency or true parallelism is explicitly out of
# scope for this phase (see ROADMAP.md). This is what makes
# spawn()-ed tasks genuinely interleave at their `await`/`sleep`
# points, instead of the blocking driver's run-one-to-completion
# behavior (VM.run_program / VM._run_task_blocking).
#
# Uses a *virtual* clock rather than real wall-clock time: sleep(n)
# doesn't actually block for n seconds, it advances a simulated clock
# once every ready task is blocked on a timer. This keeps scheduling
# deterministic and fast (good for tests/demos) while still proving
# out real interleaving — e.g. two tasks sleeping different amounts
# resume in the correct relative order.

import heapq
from collections import deque


class EventLoop:
    def __init__(self, vm):
        self.vm = vm
        self.virtual_time = 0.0
        self.ready = deque()          # (task, value_to_send)
        self.sleeping = []            # heap of (wake_time, seq, task)
        self._seq = 0

    def _schedule_ready(self, task, value=None):
        self.ready.append((task, value))

    def _schedule_sleep(self, task, seconds):
        self._seq += 1
        heapq.heappush(self.sleeping, (self.virtual_time + seconds, self._seq, task))

    def _on_task_done(self, task):
        for waiter, waiter_value_slot in task.waiters:
            self._schedule_ready(waiter, task.result)
        task.waiters = []

    def spawn_now(self, task):
        """Used by spawn()'s CALL_BUILTIN handling: schedule a freshly
        created Task to start running on the next loop tick, without
        waiting for anything to await it first."""
        if not task.scheduled:
            task.scheduled = True
            self._schedule_ready(task, None)

    def run_until_complete(self, root_task):
        self.spawn_now(root_task)

        while self.ready or self.sleeping:
            if not self.ready:
                # Nothing runnable right now — jump the virtual clock
                # forward to the next timer instead of spinning.
                wake_time, _, task = heapq.heappop(self.sleeping)
                self.virtual_time = max(self.virtual_time, wake_time)
                self._schedule_ready(task, None)

            task, send_value = self.ready.popleft()
            if task.done:
                continue

            request = task.step(send_value)
            kind = request[0]

            if kind == "done":
                self._on_task_done(task)

            elif kind == "sleep":
                self._schedule_sleep(task, request[1])

            elif kind == "kickoff":
                # gather()'s pre-flight: make sure a spawned-but-not-yet-
                # scheduled Task is actually running, then let the
                # yielding task itself continue right away.
                self.spawn_now(request[1])
                self._schedule_ready(task, None)

            elif kind == "await_task":
                other = request[1]
                if other.done:
                    self._schedule_ready(task, other.result)
                else:
                    other.waiters.append((task, None))

            elif kind == "await_all":
                targets = request[1]
                pending = [t for t in targets if hasattr(t, "done") and not t.done]
                if not pending:
                    results = [t.result if hasattr(t, "result") else t for t in targets]
                    self._schedule_ready(task, results)
                else:
                    remaining = {id(t) for t in pending}
                    results_by_id = {}

                    def make_cb(t):
                        def cb():
                            remaining.discard(id(t))
                            results_by_id[id(t)] = t.result
                            if not remaining:
                                results = [
                                    results_by_id.get(id(x), x.result if hasattr(x, "result") else x)
                                    for x in targets
                                ]
                                self._schedule_ready(task, results)
                        return cb

                    for t in pending:
                        t.waiters.append((_CallbackTask(make_cb(t)), None))

            else:
                raise RuntimeError(f"EventLoop: unknown suspend request {kind}")

        if not root_task.done:
            raise RuntimeError("EventLoop: root task never completed (deadlock?)")
        return root_task.result


class _CallbackTask:
    """A fake 'task' used only so EventLoop can hang a plain Python
    callback off of another task's .waiters list (for gather())."""
    def __init__(self, callback):
        self._callback = callback
        self.done = False
        self.result = None
        self.waiters = []

    def step(self, send_value=None):
        self._callback()
        self.done = True
        return ("done", None)
