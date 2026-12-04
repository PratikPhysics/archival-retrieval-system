# Third-party notices

This repository bundles one third-party file so the app works fully offline:

| File | Project | License |
|---|---|---|
| `ui/vendor/vis-network.min.js` | [vis-network](https://github.com/visjs/vis-network) 9.1.9 | Dual-licensed Apache-2.0 / MIT |

Python packages (Flask, PyMuPDF, scikit-learn, OpenCV, sentence-transformers, spaCy, pywebview, …) are
installed from PyPI by `setup.bat` and are not included here; each keeps its own license. Note that
**PyMuPDF is licensed under AGPL-3.0** (or a commercial license from Artifex), which matters if you
redistribute this app as a closed-source product.

AI models (`all-MiniLM-L6-v2`, `clip-ViT-B-32`, `en_core_web_sm`, and any Ollama model you choose) are
downloaded on first use and are subject to their own licenses.
