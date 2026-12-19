"""How finely the simulation keeps what it sends: 4 decimal places.

Every float `json` writes is Python's repr, the shortest decimal that gives
back the same double; after a few ticks' arithmetic that's 16 or 17 digits
(16.275108001239055). So what the server sends and changes every tick is
rounded to DIGITS places where it's worked out, in the simulation itself:
players' positions, height, vertical speed and view (sim.py), staples'
positions and speeds (projectiles.py), how far each door, cubicle door and
lift car has gone, and the lift's clocks (doors.py, cubicles.py, sim.py).
Then the server holds the short number (16.2751), the snapshot is exactly
its state, and a client predicting itself from it, running the same code,
agrees to the last digit (docs/DESIGN.md, Networking, "Sending less", 4).

0.0001 of a cell is ~0.3 mm; of a radian, 0.006 degrees; of a second, far
under a tick. Rounding each tick's increment drops a little each time: up
to 0.1% of walking speed, 0.2% of a door's or the ride's timing. Collision
allows for a box rounded a hair into what stopped it (collision.TOUCH).

Enemies aren't rounded here: clients only draw them, so they're rounded on
the wire (snapshot.DRAWN_DIGITS), and the server's AI keeps every digit.
"""

DIGITS = 4


def kept(value: float) -> float:
    """`value` as the simulation keeps it: to DIGITS places."""
    return round(value, DIGITS)
