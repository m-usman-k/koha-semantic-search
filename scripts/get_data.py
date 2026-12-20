"""Download CISI test collection and copy/prepare all-MiniLM-L6-v2 ONNX model."""

from pathlib import Path
import shutil
import tarfile
import requests

BASE_DIR = Path(__file__).resolve().parent.parent
CISI_URL = "https://ir.dcs.gla.ac.uk/resources/test_collections/cisi/cisi.tar.gz"
HF_CACHE_SNAPSHOT = (
    Path.home()
    / ".cache"
    / "huggingface"
    / "hub"
    / "models--sentence-transformers--all-MiniLM-L6-v2"
    / "snapshots"
    / "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
)


def prepare_cisi() -> Path:
    cisi_dir = BASE_DIR / "data" / "cisi"
    cisi_dir.mkdir(parents=True, exist_ok=True)
    all_file = cisi_dir / "CISI.ALL"
    if all_file.exists():
        print(f"CISI already present at {all_file}")
        return cisi_dir

    tar_path = cisi_dir / "cisi.tar.gz"
    print(f"Downloading {CISI_URL} ...")
    resp = requests.get(CISI_URL, timeout=60)
    resp.raise_for_status()
    tar_path.write_bytes(resp.content)

    with tarfile.open(tar_path, "r:*") as tf:
        tf.extractall(cisi_dir)
    print(f"Extracted CISI files into {cisi_dir}")
    return cisi_dir


def prepare_model() -> Path:
    model_dir = BASE_DIR / "models" / "all-MiniLM-L6-v2"
    model_dir.mkdir(parents=True, exist_ok=True)
    onnx_dst = model_dir / "model.onnx"
    tok_dst = model_dir / "tokenizer.json"

    if onnx_dst.exists() and tok_dst.exists():
        print(f"Model already present at {model_dir}")
        return model_dir

    onnx_src = HF_CACHE_SNAPSHOT / "onnx" / "model.onnx"
    tok_src = HF_CACHE_SNAPSHOT / "tokenizer.json"
    if onnx_src.exists() and tok_src.exists():
        shutil.copy2(onnx_src, onnx_dst)
        shutil.copy2(tok_src, tok_dst)
        print(f"Copied cached all-MiniLM-L6-v2 ONNX files into {model_dir}")
        return model_dir

    raise FileNotFoundError(
        f"Expected cached model at {HF_CACHE_SNAPSHOT}. Please download all-MiniLM-L6-v2."
    )


if __name__ == "__main__":
    prepare_cisi()
    prepare_model()
