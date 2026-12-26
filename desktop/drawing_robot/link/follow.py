"""Where the pen is while the plotter draws."""


class Follow:
    """The plotter only says which lines it has taken, and that is a little ahead of the pen. So the program's own clock runs, and is
    kept between the earliest and the latest place that fits the lines taken."""

    def __init__(self, program):
        self.program, self.t = program, 0.0

    def step(self, dt, line):
        """The pen's place in the program (in seconds) after another dt, when `line` is the last line taken."""
        low, high = self.program.between(line)
        t = self.t + dt
        if t < low:                                         # behind: glide there, or jump if it is far
            t = low if low - t > 3 else t + (low - t) * min(1, 6 * dt)
        self.t = max(self.t, min(t, high))
        return self.t
