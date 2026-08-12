import random


class TrafficLightController:
    """Signal state machine with per-state timers for lane-level control."""

    STATES = ("red", "yellow", "green")

    def __init__(
        self,
        durations=None,
        green_range=(10, 25),
        initial_state="red",
    ):
        self._durations = durations or {"red": 30, "yellow": 8, "green": 30}
        self._green_range = green_range
        self._state = initial_state if initial_state in self.STATES else "red"
        self._ticks_left = self._state_duration(self._state)

    def _state_duration(self, state):
        if state == "green":
            lo, hi = self._green_range
            return random.randint(lo, hi)
        return int(self._durations.get(state, 10))

    def tick(self):
        """Advance one tick and transition if countdown reaches zero."""
        self._ticks_left -= 1
        if self._ticks_left > 0:
            return self._state

        if self._state == "red":
            self._state = "yellow"
        elif self._state == "yellow":
            self._state = "green"
        else:
            self._state = "red"

        self._ticks_left = self._state_duration(self._state)
        return self._state

    def get_state(self):
        return self._state

    def ticks_left(self):
        return self._ticks_left

    def should_video_play(self):
        return self._state == "green"


class IntersectionSignalController:
    """Coordinates multiple lanes so only one lane is green at any moment."""

    def __init__(self, lane_ids, green_ticks=30, yellow_ticks=8):
        self.lane_ids = list(lane_ids)
        if not self.lane_ids:
            raise ValueError("lane_ids cannot be empty")
        self.green_ticks = int(green_ticks)
        self.yellow_ticks = int(yellow_ticks)
        self.current_idx = 0
        self.phase = "green"
        self.ticks_left = self.green_ticks

    def tick(self):
        self.ticks_left -= 1
        if self.ticks_left > 0:
            return

        if self.phase == "green":
            self.phase = "yellow"
            self.ticks_left = self.yellow_ticks
        else:
            self.current_idx = (self.current_idx + 1) % len(self.lane_ids)
            self.phase = "green"
            self.ticks_left = self.green_ticks

    def lane_states(self):
        """Return state and timer for each lane id."""
        current_lane = self.lane_ids[self.current_idx]
        states = {}
        for lane_id in self.lane_ids:
            if lane_id == current_lane:
                states[lane_id] = {
                    "state": self.phase,
                    "timer": self.ticks_left,
                }
            else:
                states[lane_id] = {
                    "state": "red",
                    "timer": self._ticks_until_green(lane_id),
                }
        return states

    def _ticks_until_green(self, lane_id):
        target_idx = self.lane_ids.index(lane_id)
        wait = 0

        if self.phase == "green":
            wait += self.ticks_left + self.yellow_ticks
            idx = (self.current_idx + 1) % len(self.lane_ids)
        else:
            wait += self.ticks_left
            idx = (self.current_idx + 1) % len(self.lane_ids)

        while idx != target_idx:
            wait += self.green_ticks + self.yellow_ticks
            idx = (idx + 1) % len(self.lane_ids)
        return wait
