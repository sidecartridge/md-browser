"""What the file suites share: an emulated device, and a folder of its own on
the card for each test."""
import time
import unittest

from emu import Device

CHUNK = 8192  # UPLOAD_CHUNK_SIZE in fmanager_home.shtml


class FileCase(unittest.TestCase):
    device = {}

    @classmethod
    def setUpClass(cls):
        cls.dev = Device(name=cls.__name__.lower(), **cls.device).start()
        cls.addClassCleanup(cls.dev.stop)

    def setUp(self):
        # A folder of its own on the card for each test
        self.name = self._testMethodName.upper()[5:]
        self.folder = "/" + self.name
        self.path = self.dev.sd / self.name
        self.path.mkdir()

    def names(self, folder=None):
        items = self.dev.get("ls.cgi", folder=folder or self.folder)
        return sorted(item["n"] for item in items if "n" in item)

    def ok(self, answer):
        self.assertFalse(answer.get("error"), answer)

    def wait(self, status, limit=40, want=("completed",)):
        """Poll a job until it ends; how it ended."""
        end = time.monotonic() + limit
        while True:
            answer = self.dev.get(status)
            if answer.get("status") in ("completed", "failed", "cancelled"):
                self.assertIn(answer["status"], want, answer)
                return answer["status"]
            self.assertLess(time.monotonic(), end, answer)
            time.sleep(0.05)

    def upload(self, name, data, token="T1"):
        answer = self.dev.get("upload_start.cgi", token=token, folder=self.folder, src=name)
        self.ok(answer)
        for n, at in enumerate(range(0, len(data), CHUNK)):
            body = self.dev.raw("upload_chunk.cgi", data=data[at:at + CHUNK], token=token, chunk=n)
            self.assertNotIn(b"error", body, f"chunk {n}")
        self.ok(self.dev.get("upload_end.cgi", token=token))
