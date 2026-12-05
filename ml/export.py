"""
Export a YOLO26 .pt model to NCNN, the fastest format on the Raspberry Pi's ARM CPU.

    python export.py                    # stock yolo26n.pt -> models/yolo26n_ncnn_model/
    python export.py models/garden.pt   # fine-tuned model -> models/garden_ncnn_model/

Run it on the Pi (or on a Mac and copy the *_ncnn_model folder into ml/models/).
"""

import argparse
import shutil
from pathlib import Path

from ultralytics import YOLO

import config


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("weights", nargs="?", default=str(config.BASE_MODEL))
    p.add_argument("--imgsz", type=int, default=config.IMGSZ)
    args = p.parse_args()

    exported = Path(YOLO(args.weights).export(format="ncnn", imgsz=args.imgsz))
    config.MODELS_DIR.mkdir(exist_ok=True)
    dest = config.MODELS_DIR / exported.name
    if exported.resolve() != dest.resolve():
        if dest.exists():
            shutil.rmtree(dest)
        shutil.move(str(exported), dest)
    print(f"NCNN model ready: {dest}")


if __name__ == "__main__":
    main()
