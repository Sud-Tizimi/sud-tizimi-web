"""Downloads the Indra OCR model (85 MB) into backend/models/indra. Run once per computer.

The weights are free for companies under $5M in funding or revenue, see the
LICENSE file next to them. After this nothing is downloaded and no page leaves
the computer.
"""
from pathlib import Path

from huggingface_hub import snapshot_download

TARGET = Path(__file__).parents[1] / "models/indra"

if __name__ == "__main__":
    snapshot_download(
        "datalab-to/indra-ocr", revision="v1.2.0", local_dir=TARGET,
        allow_patterns=["*.onnx", "*.npz", "*.json", "LICENSE"], ignore_patterns=["math_enc*", "math_dec*", "mathcls*"],
    )
    print(f"Indra OCR is in {TARGET}")
