"""Download vinai/bertweet-base at a pinned commit and check every file's sha256 (taken 1 Dec 2026).

    python fetch_hf.py <revision> <out_dir>
"""

import hashlib
import os
import sys
import urllib.request

FILES = {
    "config.json": "7926dbeefbaabac88352b291f86c2363b5d54164b8e67437ea0edae7010257a6",
    "pytorch_model.bin": "8831d06dd76f46e41d90b213961a99929862ce2dc778f931f7ecdfabe0dd1c97",
    "vocab.txt": "d3f3d56ed440cdb39bd60a76884b67e1061abca462146fdcc751f1ee40ae9ed3",
    "bpe.codes": "77712739cd1a7f638e6694b0dd832494e4f66e3d05c709fc6a6a2f988ff9e589",
}

if __name__ == "__main__":
    rev, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    for name, want in FILES.items():
        path = os.path.join(out, name)
        url = "https://huggingface.co/vinai/bertweet-base/resolve/%s/%s" % (rev, name)
        urllib.request.urlretrieve(url, path)
        h = hashlib.sha256()
        with open(path, "rb") as fh:
            for block in iter(lambda: fh.read(1 << 20), b""):
                h.update(block)
        if h.hexdigest() != want:
            sys.exit("%s: sha256 %s, expected %s" % (name, h.hexdigest(), want))
        print("ok", name)
