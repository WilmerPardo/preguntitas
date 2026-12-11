"""Adaptador de captura de pantalla con mss y Pillow."""

import io

import mss
from PIL import Image

from domain.models import ScreenCapture


class MSSScreenCapture:
    def capture_primary(
        self, max_width: int = 1600, *, bounds: tuple[int, int, int, int] | None = None,
    ) -> ScreenCapture:
        with mss.MSS() as sct:
            monitor = sct.monitors[1] if len(sct.monitors) > 1 else sct.monitors[0]
            if bounds is not None:
                left, top, right, bottom = bounds
                x = max(left, monitor["left"])
                y = max(top, monitor["top"])
                width = min(right, monitor["left"] + monitor["width"]) - x
                height = min(bottom, monitor["top"] + monitor["height"]) - y
                if width < 32 or height < 32:
                    raise ValueError("Abre el ejercicio en el monitor principal.")
                monitor = {"left": x, "top": y, "width": width, "height": height}
            raw = sct.grab(monitor)

        screen_width = int(monitor["width"])
        screen_height = int(monitor["height"])
        origin_x = int(monitor.get("left", 0))
        origin_y = int(monitor.get("top", 0))

        image = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")
        if image.width > max_width:
            ratio = max_width / image.width
            image = image.resize(
                (max_width, max(1, round(image.height * ratio))),
                Image.Resampling.LANCZOS,
            )

        buffer = io.BytesIO()
        image.save(buffer, format="JPEG", quality=85, optimize=True)

        return ScreenCapture(
            image_bytes=buffer.getvalue(),
            mime_type="image/jpeg",
            screen_width=screen_width,
            screen_height=screen_height,
            origin_x=origin_x,
            origin_y=origin_y,
            sent_width=image.width,
            sent_height=image.height,
        )
