"""Rebuild BERTweet's fairseq checkpoint (BERTweet_base_fairseq/) from VinAI's Hugging Face release.

GazPNE2 loads BERTweet with fairseq (SentWrapper.py: RobertaModel.from_pretrained(
'BERTweet_base_fairseq', checkpoint_file='model.pt') and fastBPE on bpe.codes). The original
archive's host, public.vinai.io, no longer resolves (1 Dec 2026) and the only Internet Archive
copy is truncated. VinAI's Hugging Face model ``vinai/bertweet-base`` is their conversion of
the same checkpoint:

* its bpe.codes is byte-identical to the original's;
* its vocab.txt is fairseq's dict.txt format (63,996 entries + 4 specials + <mask> = 64,001);
* the 81 original tensors that survive in the truncated archive (39.0 M of 184.1 M values,
  layers 2-11 and the LM head's layer norm) are bit-identical to it (the original stores
  fp16, Hugging Face the exact fp32 upcast) — checked 1 Dec 2026, see docs/LOCREF.md.

This script, run inside the GazPNE2 image (Python 3.7, torch 1.4, fairseq 0.10.2,
transformers 3.1.0), maps the Hugging Face weights back to fairseq's names (the reverse of
transformers' convert_roberta_original_pytorch_checkpoint_to_pytorch.py), writes model.pt with
the original checkpoint's own args (fairseq_args.json), dict.txt and bpe.codes, and then
proves the rebuild: GazPNE2's own loading call must succeed, and on fixed sentences the
fairseq model's output logits must equal the Hugging Face model's within ATOL (below) and give
the same top prediction at every position. Any failure stops the build.

    python hf_to_fairseq.py <hf_dir> <fairseq_args.json> <out_dir>
"""

import argparse
import collections
import json
import os
import shutil
import sys

import torch

N_LAYERS = 12
LAYER_MAP = {  # fairseq (0.10.2, original "decoder." prefix) -> Hugging Face RoBERTa
    "self_attn.q_proj": "attention.self.query",
    "self_attn.k_proj": "attention.self.key",
    "self_attn.v_proj": "attention.self.value",
    "self_attn.out_proj": "attention.output.dense",
    "self_attn_layer_norm": "attention.output.LayerNorm",
    "fc1": "intermediate.dense",
    "fc2": "output.dense",
    "final_layer_norm": "output.LayerNorm",
}
TOP_MAP = {
    "decoder.sentence_encoder.embed_tokens.weight": "roberta.embeddings.word_embeddings.weight",
    "decoder.sentence_encoder.embed_positions.weight": "roberta.embeddings.position_embeddings.weight",
    "decoder.sentence_encoder.emb_layer_norm.weight": "roberta.embeddings.LayerNorm.weight",
    "decoder.sentence_encoder.emb_layer_norm.bias": "roberta.embeddings.LayerNorm.bias",
    "decoder.lm_head.weight": "lm_head.decoder.weight",
    # The trained output bias is lm_head.decoder.bias; lm_head.bias is all zeros in this
    # release (checked below). transformers ties the two and loads decoder.bias last.
    "decoder.lm_head.bias": "lm_head.decoder.bias",
    "decoder.lm_head.dense.weight": "lm_head.dense.weight",
    "decoder.lm_head.dense.bias": "lm_head.dense.bias",
    "decoder.lm_head.layer_norm.weight": "lm_head.layer_norm.weight",
    "decoder.lm_head.layer_norm.bias": "lm_head.layer_norm.bias",
}
# The tolerance of transformers' own RoBERTa conversion check (convert_roberta_original_
# pytorch_checkpoint_to_pytorch.py: torch.allclose(..., atol=1e-3)). Two implementations of the
# same fp32 network differ by rounding (fairseq scales q before q·k, transformers after; logits
# are of order 10), about 1e-4 here; a wrong or missing tensor changes logits by order 1.
ATOL = 1e-3
SENTENCES = [
    "Tornado damage reported near Joplin , Missouri this evening",
    "Flooding on I-45 near exit 4 , avoid the area",
    "A 5.2 magnitude earthquake struck 16 km ESE of Shimoda",
    "Power is out across Harris , Fort Bend and Brazoria counties",
    "@USER stay safe out there ! HTTPURL",
]


def fail(msg):
    print("BERTweet rebuild FAILED: " + msg, file=sys.stderr)
    sys.exit(1)


def name_map():
    m = dict(TOP_MAP)
    for i in range(N_LAYERS):
        for fs, hf in LAYER_MAP.items():
            for p in ("weight", "bias"):
                m["decoder.sentence_encoder.layers.%d.%s.%s" % (i, fs, p)] = \
                    "roberta.encoder.layer.%d.%s.%s" % (i, hf, p)
    return m


def convert(hf_dir, args_json, out_dir):
    hf = torch.load(os.path.join(hf_dir, "pytorch_model.bin"), map_location="cpu")
    tte = hf["roberta.embeddings.token_type_embeddings.weight"]
    if tte.abs().max().item() != 0:
        fail("token_type_embeddings are not zero; fairseq RoBERTa has no segment embedding")
    if hf["lm_head.bias"].abs().max().item() != 0:
        fail("lm_head.bias is not the all-zero tensor this script expects; check which bias is trained")
    if not torch.equal(hf["lm_head.decoder.weight"], hf["roberta.embeddings.word_embeddings.weight"]):
        fail("output projection is not tied to the word embeddings")
    unused = {"roberta.embeddings.position_ids", "roberta.embeddings.token_type_embeddings.weight",
              "roberta.pooler.dense.weight", "roberta.pooler.dense.bias", "lm_head.bias"}
    m = name_map()
    left = set(hf) - set(m.values()) - unused
    if left:
        fail("Hugging Face tensors not mapped: %s" % sorted(left))
    model = {}
    for fs, hfk in m.items():
        t = hf[hfk].float()
        h = t.half()
        if not torch.equal(h.float(), t):   # the original was trained and stored in fp16
            fail("%s is not exactly representable in fp16" % hfk)
        model[fs] = h
    spec = json.load(open(args_json))
    if set(spec["_model_keys"]) != set(model):
        fail("tensor names differ from the original checkpoint's")
    model = collections.OrderedDict((k, model[k]) for k in spec["_model_keys"])   # original order
    ns = argparse.Namespace(**spec["args"])
    state = {"args": ns, "model": model,
             "optimizer_history": [spec["_optimizer_history"]],
             "extra_state": {"train_iterator": {"epoch": 1, "iterations_in_epoch": 0, "shuffle": True}},
             "last_optimizer_state": None}
    os.makedirs(out_dir, exist_ok=True)
    torch.save(state, os.path.join(out_dir, "model.pt"))   # torch 1.4: the legacy format, as the original
    shutil.copyfile(os.path.join(hf_dir, "vocab.txt"), os.path.join(out_dir, "dict.txt"))
    shutil.copyfile(os.path.join(hf_dir, "bpe.codes"), os.path.join(out_dir, "bpe.codes"))
    print("wrote %s (%d tensors)" % (out_dir, len(model)))


def verify(hf_dir, out_dir):
    from fairseq.models.roberta import RobertaModel
    from fairseq.data.encoders.fastbpe import fastBPE
    from transformers import RobertaForMaskedLM

    parent, name = os.path.split(os.path.abspath(out_dir))
    cwd = os.getcwd()
    os.chdir(parent)                        # GazPNE2's own call, with its relative path
    fs = RobertaModel.from_pretrained(name, checkpoint_file="model.pt")
    os.chdir(cwd)
    fs.eval()
    fs.bpe = fastBPE(argparse.Namespace(bpe_codes=os.path.join(out_dir, "bpe.codes")))
    hfm = RobertaForMaskedLM.from_pretrained(hf_dir)
    hfm.eval()
    if len(fs.task.source_dictionary) != hfm.config.vocab_size:
        fail("dictionary size %d != Hugging Face vocab %d" % (len(fs.task.source_dictionary),
                                                             hfm.config.vocab_size))
    worst = 0.0
    with torch.no_grad():
        for s in SENTENCES:
            ids = fs.encode(s).unsqueeze(0)
            a = fs.model(ids)[0].float()
            b = hfm(ids)[0].float()
            d = (a - b).abs().max().item()
            worst = max(worst, d)
            same_top = torch.equal(a.argmax(-1), b.argmax(-1))
            print("  %r: max |logit diff| %.2e, logit range %.1f..%.1f, same top token: %s"
                  % (s, d, b.min().item(), b.max().item(), same_top))
            if d > ATOL or not same_top:
                fail("logits differ on %r: max |diff| %.3g (tolerance %g), same top token: %s"
                     % (s, d, ATOL, same_top))
        top = fs.fill_mask("Tornado damage reported near <mask> , Missouri", topk=3)
    print("rebuild verified: %d sentences, max |logit diff| %.2e (tolerance %g); fill_mask: %s"
          % (len(SENTENCES), worst, ATOL, [t[2] for t in top]))


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    hf_dir, args_json, out_dir = sys.argv[1:]
    convert(hf_dir, args_json, out_dir)
    verify(hf_dir, out_dir)
