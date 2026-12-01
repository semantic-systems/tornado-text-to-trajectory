"""Point transformers 3.1's model downloads at the S3 bucket instead of cdn.huggingface.co.

transformers 3.1.0 (pinned by GazPNE2) fetches weights from https://cdn.huggingface.co,
which no longer answers (1 Dec 2026); the S3 bucket it uses for configs and vocabularies,
https://s3.amazonaws.com/models.huggingface.co/bert, still serves the same legacy file names
for the models GazPNE2 loads (bert-large-cased-whole-word-masking, distilbert-base-uncased,
bert-base-uncased). Only the address changes; the build fails if the line is not found.
"""

import sys

import transformers.file_utils as fu

OLD = 'CLOUDFRONT_DISTRIB_PREFIX = "https://cdn.huggingface.co"'
NEW = ('CLOUDFRONT_DISTRIB_PREFIX = "https://s3.amazonaws.com/models.huggingface.co/bert"'
       '  # cdn.huggingface.co is gone (locref build)')

src = open(fu.__file__).read()
if NEW in src:
    print("already patched")
elif OLD not in src:
    sys.exit("transformers %s: %r not found in %s" % (getattr(sys.modules.get("transformers"), "__version__", "?"),
                                                    OLD, fu.__file__))
else:
    open(fu.__file__, "w").write(src.replace(OLD, NEW))
    print("patched", fu.__file__)
