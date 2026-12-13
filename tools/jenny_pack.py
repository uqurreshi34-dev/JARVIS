"""Put the Jenny voice's files where JARVIS looks for them, with jenny.json beside them.

    python tools/jenny_pack.py --onnx_dir C:\\Users\\uqurr\\data\\jarvis_jenny ^
        --config C:\\Users\\uqurr\\Projects\\MB_iSTFT_VITS\\logs\\jenny\\config.json ^
        --mb_repo C:\\Users\\uqurr\\Projects\\MB_iSTFT_VITS

--onnx_dir holds graph_a.onnx and graph_b.onnx (and graph_b.onnx.data if the export wrote one),
from MB_iSTFT_VITS's export_onnx.py. --config is the model's config.json and --mb_repo the
MB_iSTFT_VITS folder, whose text/symbols.py is her alphabet. The files are copied to --out
(default: voices.jenny_folder(), LOCALAPPDATA\\JARVIS\\jenny) and jenny.json lists each one's
SHA-256, so JARVIS uses only what this wrote.

The settings default to what her 401-sentence exam and blind tests chose (10 Dec 2026): 90% pace
(length_scale 1.1111), 8 frames before she speaks (lead_in), noise 0.667, graph_b in chunks of 64
frames with 16 either side, and the seam-tone comb notch at Q 60. She calls Umer --address
(boss, chosen 13 Dec 2026); the other voices keep sir.
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

FILES = ("graph_a.onnx", "graph_b.onnx")
OPTIONAL = ("graph_b.onnx.data", "graph_a.onnx.data")
CLEANERS = ("english_cleaners2", "english_cleaners3")


def sha256(path):
    digest = hashlib.sha256()

    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)

    return digest.hexdigest()


def alphabet(mb_repo):
    """(her symbols in order, her punctuation) from MB_iSTFT_VITS's text/symbols.py."""
    path = Path(mb_repo) / "text" / "symbols.py"

    if not path.exists():
        raise SystemExit(f"{path} not found: --mb_repo is the MB_iSTFT_VITS folder")

    found = {}
    exec(compile(path.read_text(encoding="utf-8"), str(path), "exec"), found)
    return list(found["symbols"]), str(found.get("_punctuation", ""))


def pos_model(mb_repo, cleaners):
    """The spaCy model her training tagged heteronyms with (english_cleaners3), from MB_iSTFT_VITS's
    text/cleaners.py; None when she was trained without that step (english_cleaners2)."""
    if "english_cleaners3" not in cleaners:
        return None

    path = Path(mb_repo) / "text" / "cleaners.py"
    found = re.search(r"^_SPACY_MODEL\s*=\s*['\"]([A-Za-z0-9_]+)['\"]", path.read_text(encoding="utf-8"), re.MULTILINE)

    if not found:
        raise SystemExit(f"no _SPACY_MODEL in {path}: cannot tell which spaCy model her training used")

    return found.group(1)


def settings_from(config, args, symbols, punctuation):
    data, model = config["data"], config["model"]
    cleaners = data.get("text_cleaners") or []

    if not any(name in cleaners for name in CLEANERS):
        raise SystemExit(f"text_cleaners {cleaners} is not one of {CLEANERS}: JARVIS reads text as those do")

    if not (model.get("mb_istft_vits") or model.get("ms_istft_vits")):
        raise SystemExit("not a multiband iSTFT model: no seam period to filter")

    return {
        "name": "Jenny (Dioco)",
        "symbols": symbols,
        "punctuation": punctuation,
        "pos_model": pos_model(args.mb_repo, cleaners),
        "sample_rate": int(data["sampling_rate"]),
        "hop": int(data["hop_length"]),
        "add_blank": bool(data.get("add_blank", True)),
        "chunk": args.chunk,
        "ctx": args.ctx,
        "length_scale": args.length_scale,
        "noise_scale": args.noise_scale,
        "lead_in": args.lead_in,
        "seam_period": int(model["subbands"]) * int(model["gen_istft_hop_size"]),
        "notch_q": args.notch_q,
        "address": args.address,
    }


def main(argv=None):
    import voices

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--onnx_dir", required=True)
    ap.add_argument("--config", required=True)
    ap.add_argument("--mb_repo", required=True)
    ap.add_argument("--out", default=None)
    ap.add_argument("--chunk", type=int, default=64)
    ap.add_argument("--ctx", type=int, default=16)
    ap.add_argument("--length_scale", type=float, default=1.1111)
    ap.add_argument("--noise_scale", type=float, default=0.667)
    ap.add_argument("--lead_in", type=int, default=8)
    ap.add_argument("--notch_q", type=float, default=60.0)
    ap.add_argument("--address", default="boss", help="what she calls Umer in place of sir: a word or two, letters only")
    args = ap.parse_args(argv)

    if not voices.ADDRESS_WORD.fullmatch(args.address.strip()):
        raise SystemExit(f"--address {args.address!r} is not a word or two of letters")

    args.address = args.address.strip().casefold()

    with open(args.config, encoding="utf-8") as handle:
        config = json.load(handle)

    manifest = settings_from(config, args, *alphabet(args.mb_repo))
    out = args.out or voices.jenny_folder()
    os.makedirs(out, exist_ok=True)
    files = {}

    for name in FILES + OPTIONAL:
        source = os.path.join(args.onnx_dir, name)

        if not os.path.exists(source):
            if name in FILES:
                raise SystemExit(f"{source} not found")
            continue

        target = os.path.join(out, name)
        shutil.copy2(source, target)
        files[name] = sha256(target)

    manifest["files"] = files
    manifest["id"] = hashlib.sha256("".join(files[name] for name in sorted(files)).encode()).hexdigest()

    partial = os.path.join(out, voices.JENNY_MANIFEST + ".partial")

    with open(partial, "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=1)

    os.replace(partial, os.path.join(out, voices.JENNY_MANIFEST))
    print(f"Jenny's voice is in {out} ({len(files)} files, id {manifest['id'][:12]}). "
          f"Say 'Jarvis, use Jenny' to hear her.")
    return out


if __name__ == "__main__":
    main()
