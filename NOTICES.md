# Components and downloads

Parallel packages a standalone CPython interpreter and dynamically loaded libraries. Installed packages and their metadata are included under the bundled site and python directories. The application code is readable in src. No model weights or OCR language files are included.

- [CPython](https://www.python.org/downloads/) via [python-build-standalone](https://github.com/astral-sh/python-build-standalone), with its included licenses.
- [Qt for Python and Qt](https://www.qt.io/qt-for-python) use dynamically loaded libraries and plugins. The open source Qt and PySide components used by this application are available under LGPLv3. They may be replaced or modified under their applicable terms. [LGPLv3](https://www.gnu.org/licenses/lgpl-3.0.html) · [Qt 6.10.3 sources](https://download.qt.io/archive/qt/6.10/6.10.3/single/) · [PySide sources](https://code.qt.io/cgit/pyside/pyside-setup.git/tag/?h=v6.10.3).
- [llama-cpp-python](https://github.com/abetlen/llama-cpp-python) and [llama.cpp](https://github.com/ggml-org/llama.cpp) provide inference. [Tesseract](https://github.com/tesseract-ocr/tesseract) and [tesserocr](https://github.com/sirfz/tesserocr) provide OCR.
- [pypdfium2](https://github.com/pypdfium2-team/pypdfium2) includes PDFium. [python-docx](https://github.com/python-openxml/python-docx) writes Word documents. [Pillow](https://python-pillow.org/) supports page rendering.
- On first use, models are downloaded separately from [Unsloth 2B](https://huggingface.co/unsloth/Qwen3.5-2B-GGUF) or [Unsloth 4B](https://huggingface.co/unsloth/Qwen3.5-4B-GGUF), quantizations of Alibaba's Qwen3.5 under Apache 2.0. OCR data comes from [Tesseract tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast). Each project's terms apply.
