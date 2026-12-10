"""The photos on the SD card, in the order they were uploaded."""

import json
import os


class Gallery:
    def __init__(self, directory):
        self.directory = directory
        self.state_path = directory + "/gallery.json"
        try:
            os.mkdir(directory)
        except OSError:
            pass  # already there

        self.names = sorted(
            entry[0] for entry in os.ilistdir(directory) if self._is_photo(entry[0])
        )
        self.current = None
        self.interval = 60  # minutes between photos, 0 to stay on one
        self.next_id = 1
        try:
            with open(self.state_path) as f:
                state = json.load(f)
            self.current = state["current"]
            self.interval = state["interval"]
            self.next_id = state["next_id"]
        except (OSError, ValueError, KeyError):
            pass  # first run, or power was cut while saving
        if self.names:
            # ids are never reused: browsers cache photos by name
            self.next_id = max(self.next_id, int(self.names[-1].split(".")[0]) + 1)
        if self.current not in self.names:
            self.current = self.names[-1] if self.names else None

    @staticmethod
    def _is_photo(name):
        stem, _, extension = name.partition(".")
        return len(stem) == 6 and stem.isdigit() and extension in ("png", "jpg")

    def path(self, name):
        return self.directory + "/" + name

    def save(self):
        with open(self.state_path, "w") as f:
            json.dump(
                {
                    "current": self.current,
                    "interval": self.interval,
                    "next_id": self.next_id,
                },
                f,
            )

    def add(self, source, extension):
        """Move the file at `source` into the gallery and return its new name."""
        name = "{:06d}.{}".format(self.next_id, extension)
        os.rename(source, self.path(name))
        self.next_id += 1
        self.names.append(name)
        if self.current is None:
            self.current = name
        self.save()
        return name

    def remove(self, name):
        position = self.names.index(name)
        os.remove(self.path(name))
        self.names.pop(position)
        if name == self.current:
            # the photo that took its place, or the first one after the last
            self.current = self.names[position % len(self.names)] if self.names else None
        self.save()

    def step(self, offset):
        """The photo `offset` places from the current one, wrapping around."""
        if not self.names:
            return None
        return self.names[(self.names.index(self.current) + offset) % len(self.names)]
