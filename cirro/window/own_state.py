"""What is known about the search for the own location: written by
OwnLocation, read where the selected place is described."""

from dataclasses import dataclass


@dataclass
class OwnState:
    live: bool = False  # the own location has a fix from this session
    centre_on_fix: bool = False  # "Show My Location" waits for a fix
    add_on_fix: bool = False  # "Current Location" waits for a fix

    @property
    def searching(self):
        """Whether the user waits for the first fix. Following the own
        location from launch on is no search."""
        return self.centre_on_fix or self.add_on_fix
