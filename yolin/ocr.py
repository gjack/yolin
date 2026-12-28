"""Read the text in a picture with macOS's own text recognition. Nothing leaves the computer."""

import sys
from pathlib import Path
from typing import NamedTuple


class Line(NamedTuple):
    """Some text and where it is, as fractions of the picture from its top left corner."""

    text: str
    x: float
    y: float
    width: float
    height: float


def available() -> bool:
    if sys.platform != "darwin":
        return False
    try:
        import Vision  # noqa: F401
    except ImportError:
        return False
    return True


def read(picture: Path) -> list[Line]:
    import objc
    import Vision
    from Foundation import NSURL

    with objc.autorelease_pool():
        request = Vision.VNRecognizeTextRequest.alloc().init()
        request.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
        request.setUsesLanguageCorrection_(False)  # it would "correct" keys and names
        handler = Vision.VNImageRequestHandler.alloc().initWithURL_options_(NSURL.fileURLWithPath_(str(picture)), None)
        done, error = handler.performRequests_error_([request], None)
        if not done:
            raise RuntimeError(f"macOS couldn't read the text in {picture.name}: {error}")
        lines = []
        for found in request.results():
            box = found.boundingBox()  # measured from the bottom left
            lines.append(Line(str(found.topCandidates_(1)[0].string()), box.origin.x,
                              1 - box.origin.y - box.size.height, box.size.width, box.size.height))
        return lines
