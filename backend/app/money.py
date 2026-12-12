"""Money helpers.

All money is stored and calculated as INTEGER PAISE (1 rupee = 100 paise).
Floats are only used at the very edge, to display a value to a human.
"""


def paise_to_rupees(paise):
    """Convert integer paise to a rupee float for API responses (display only)."""
    return round(paise / 100, 2)
