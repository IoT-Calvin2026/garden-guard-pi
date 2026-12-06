"""Where detection gets its frames: the team's live stream (default) or the camera itself.

Both give the main loop the same two things:
  next_gray()  a small grayscale frame for the motion detector (None if nothing new yet)
  burst(n)     n full-size color frames for YOLO
"""

from __future__ import annotations

import threading
import time
import urllib.error
import urllib.request

import cv2
import numpy as np

import config


class StreamSource:
    """Watches the MJPEG stream from stream.py, the same way a browser does.

    A background thread keeps only the newest JPEG. Decoding happens only when the
    main loop asks, and the motion frame is decoded at 1/4 size in grayscale, which
    is much cheaper than decoding every 1080p frame in full.
    """

    RETRY_S = 5

    def __init__(self, url: str = config.STREAM_URL):
        self.url = url
        self._jpeg: bytes | None = None
        self._count = 0          # goes up by one for every new frame
        self._seen = 0           # the last frame the main loop used
        self._new_frame = threading.Condition()
        self._stopping = threading.Event()
        threading.Thread(target=self._read_forever, daemon=True).start()

    # --- background thread ---

    def _read_forever(self):
        while not self._stopping.is_set():
            try:
                with urllib.request.urlopen(self.url, timeout=10) as response:
                    print(
                        "Detector connected to the Pi-local camera stream. "
                        "That address is for the detector, not a browser on your computer. "
                        "To watch from another device, open http://<PI-IP>:8000/ "
                        "or forward port 8000 in VS Code."
                    )
                    self._read_parts(response)
                print("The live stream ended. Reconnecting...")
            except (urllib.error.URLError, OSError) as error:
                print(f"[waiting] no response or frames from {self.url} ({error}). "
                      f"Check picam.service, then retrying in {self.RETRY_S}s")
            self._stopping.wait(self.RETRY_S)

    def _read_parts(self, response):
        """stream.py sends each frame as headers (with Content-Length), a blank line, then the JPEG."""
        length = None
        while not self._stopping.is_set():
            line = response.readline()
            if not line:
                return                                   # the server closed the connection
            line = line.strip().lower()
            if line.startswith(b"content-length:"):
                length = int(line.split(b":", 1)[1])
            elif line == b"" and length:
                jpeg = response.read(length)
                length = None
                with self._new_frame:
                    self._jpeg = jpeg
                    self._count += 1
                    self._new_frame.notify_all()

    # --- used by the main loop ---

    def _next_jpeg(self, timeout: float = 1.0) -> bytes | None:
        with self._new_frame:
            self._new_frame.wait_for(lambda: self._count > self._seen, timeout=timeout)
            if self._count == self._seen:
                return None                              # nothing new yet
            self._seen = self._count
            return self._jpeg

    def next_gray(self) -> np.ndarray | None:
        jpeg = self._next_jpeg()
        if jpeg is None:
            return None
        return cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_REDUCED_GRAYSCALE_4)

    def burst(self, n: int) -> list[np.ndarray]:
        frames = []
        deadline = time.time() + 5
        while len(frames) < n and time.time() < deadline:
            jpeg = self._next_jpeg()
            if jpeg is not None:
                frame = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
                if frame is not None:
                    frames.append(frame)
        return frames

    def close(self):
        self._stopping.set()


class CameraSource:
    """Opens the Pi camera directly. Only works while stream.py is NOT running."""

    def __init__(self, main_size=config.CAMERA_MAIN_SIZE):
        from picamera2 import Picamera2   # Pi only, installed with: sudo apt install python3-picamera2

        try:
            self.cam = Picamera2()
        except (RuntimeError, IndexError) as error:
            raise SystemExit(
                f"Can't open the camera ({error}).\n"
                "If stream.py is running, it's using the camera. Run detect.py without "
                "--camera to watch the stream instead."
            )
        cfg = self.cam.create_video_configuration(
            main={"size": main_size, "format": "RGB888"},        # BGR byte order, which OpenCV and YOLO expect
            lores={"size": config.MOTION_SIZE, "format": "YUV420"},   # its first plane is a free grayscale image
        )
        self.cam.configure(cfg)
        self.cam.start()
        time.sleep(2)   # let auto-exposure settle
        print(f"Watching the camera directly at {main_size[0]}x{main_size[1]}")

    def next_gray(self) -> np.ndarray:
        w, h = config.MOTION_SIZE
        return self.cam.capture_array("lores")[:h, :w]

    def burst(self, n: int) -> list[np.ndarray]:
        return [self.cam.capture_array("main") for _ in range(n)]

    def close(self):
        self.cam.stop()
