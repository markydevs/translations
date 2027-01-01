# Parallel · PDF Translator

Translate a report, class handout or scanned book on your computer. Compare each passage with its source, fix the wording and export a bilingual Word document. **No account, API key or per-page fee.**

[**Download the desktop project**](https://github.com/markydevs/scholarly-pdf-translator/archive/refs/heads/parallel-desktop.zip)  ·  [Example PDF](examples/Museum-visit.pdf)  ·  [How translation works](#how-translation-works)

![Parallel showing a Spanish museum handout alongside its editable English translation](docs/parallel.png)

## Try it in a minute

Extract the ZIP first. The starter sets up a private Python environment in your user account on first launch. You do not need to install Python or a model server yourself.

| Computer | Open from the extracted folder |
| --- | --- |
| Apple silicon Mac, macOS 15 or newer | `Start.command` |
| Windows x64 | `Start.cmd` |
| Linux x86-64, glibc 2.34+ with a Qt-compatible desktop | Run `sh Start.command` |

The starters need internet on first use to install dependencies. They verify a pinned [uv](https://docs.astral.sh/uv/) download before running it. Keep the extracted project folder for subsequent launches. The starters and app are unsigned. Only open downloads you trust.

1. Select **Explore a translated example**. This opens a saved Spanish-to-English result immediately, before downloading AI weights.
2. Edit a sentence in the right column. Toggle **Include original in export** to choose bilingual or translation-only output. Export as Word, Markdown or plain text.
3. Drop in your own PDF. Choose the language of a scan so the app can download the matching OCR pack. For text PDFs you can use automatic source detection.
4. Choose **Translate PDF**. To test a long book, set a short page range in **Translation settings** first.

## Costs and privacy

Both models run through llama.cpp on your computer. Pick one. The second model is optional.

| Model | One-time weight download | When to use it |
| --- | ---: | --- |
| [Standard · Qwen3.5 2B](https://huggingface.co/unsloth/Qwen3.5-2B-GGUF) | 1.28 GB | Start here for everyday documents |
| [Large · Qwen3.5 4B](https://huggingface.co/unsloth/Qwen3.5-4B-GGUF) | 2.74 GB | Compare difficult passages when you have more memory and time |

- The language menus contain 67 choices. Output quality varies by language, period, subject and scan quality. Test a representative page before trusting a translation.
- PDF text, page images and glossary entries stay on your device. The app fetches missing weights from Hugging Face and OCR data from the Tesseract project on GitHub. Those hosts see ordinary download requests. Select **Use installed models only** to block app downloads.
- The app stores model files, recognized text and completed machine translations locally. **Local files** opens the storage folder. Close the app before removing the hidden `.scholarly` directory to clear translation history. Export manual edits before leaving a document.
- Translation uses local memory and processing time. There is no metered service or fallback to a paid provider.

## How translation works

**Reading.** PDFium extracts embedded text page by page. The reader measures vertical spacing to distinguish wrapped lines from paragraph breaks. Tesseract handles scans and retries faint pages with a different threshold. Physical page numbers are preserved.

**Translation.** Inference runs in a worker thread so the window stays responsive. A local SQLite checkpoint saves each complete passage. The model fingerprint and full prompt, including the language pair and any matching glossary entries, determine reuse. Interrupted downloads can resume, and the app verifies checksums before loading the models.

**Review.** The app flags missing numbers, unusually short results, unchanged passages, glossary mismatches and some missing negatives. For example, the phrase *sin flash* in the sample needs to retain “without flash.” The saved example was produced with the local 2B model. These checks can miss errors. Compare important passages with the original.

**Export.** Documents follow the source page order and can include paired paragraphs, separate footnotes and right-to-left text. Output is reflowed for reading. It does not reproduce the exact page design, diagrams or complex tables.

### Research options

Open **Translation settings** to add your own glossary, group citation lines, separate footnotes, join split sentences or leave selected scripts untranslated. For example, `visita guiada = guided tour` is one glossary entry. Historical languages and technical terms need careful review. The optional theology glossary is a starting point.

## Command line

For development, use Python 3.12 on one of the desktop targets above.

```sh
python -m pip install -r requirements.txt
python app.py
python translation.py examples/Museum-visit.pdf --src es --tgt en --format docx
python translation.py ./books --src fr --tgt en --format md --offline
python translation.py scan.pdf --src ar --first-page 3 --last-page 5 --ocr always --rtl-original
python translation.py --help
```

The CLI writes to `out/` and keeps its checkpoint in `out/.scholarly/`. Run the same command again after an interruption. It reuses completed passages. With `--resume-from N` it requires cached results for earlier pages and restores them in order. Existing exports get a numbered sibling. Use `--first-page N` to intentionally translate just a later range.

**Migrating from the earlier CLI.** The OpenAI backend and `--openai-model` were removed. Use `--model reader` or `--model scholar`. OCR now uses bundled libraries. By default, all scripts are translated, citation lines stay in place, and passages retain their source page boundaries. Enable `--preserve-scripts greek,syriac`, `--apparatus footnotes` or `--stitch-pages` when appropriate.

## Test and package

```sh
python -m unittest discover -s tests -v
python app.py --self-test
python build.py mac
python build.py windows
python build.py linux
```

The automated tests run offline with no weights. They cover interrupted jobs, Arabic and Armenian punctuation, paragraphs, review flags, verified downloads, Word exports and the editor. To test actual inference, run the sample CLI command above and compare the result with [the saved run](examples/translation.json).

The packaging script uses Python 3.12 and uv on a Unix build host. It creates self-contained ZIPs in `dist/` with a private interpreter and runtime. The Mac target is arm64. The Windows and Linux targets are x86-64. The model and optional OCR files download separately. See [component notices](NOTICES.md).
