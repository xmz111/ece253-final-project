# ECE 253: low-light enhancement and motion deblurring for text recognition

Zanyi Wang and Max Huang, December 2026.

This repository contains the code, generated data, recorded results, and report source for our final project. We compare MSRCR, gamma correction, Wiener filtering, Richardson–Lucy, processing order, and two OCR-based selection rules. The experiment runs on CPU.

The completed scope uses classical restoration. The instruction-based editor, CGR, and camera collection in the original proposal were not completed. Our own images are generated documents, not photographs. The public checks use three LOL examples and two GoPro pairs, not the full benchmarks.

The report's text and experiments are complete. **The authors' contribution percentages still need to be supplied before course submission.** The PDF marks this missing field explicitly.

| Test setting | Input CER | Mean-confidence CER | Coverage CER |
|---|---:|---:|---:|
| Low light | 11.19% | 7.48% | 7.92% |
| Motion blur | 62.01% | 13.47% | 13.37% |
| Combined | 65.80% | 45.94% | 52.38% |

## Files

| Location | Contents |
|---|---|
| `Final_Submission/Final_Report.pdf` | Report revision; author contribution percentages pending |
| `final_project/run_final.py` | Data generation, parameter selection, evaluation, and aggregation |
| `final_project/data/original/` | All 160 original PNG images |
| `final_project/data/manifest.json` | Exact text labels, source IDs, split, and image hashes |
| `final_project/data/parameters/`, `kernels/` | Saved degradation parameters and synthetic PSFs |
| `final_project/results/rows.json`, `metrics.csv` | All 7,680 test method/image records |
| `final_project/results/tuning*.json` | Validation parameter search |
| `final_project/results/summary.json` | Aggregate metrics, severity results, and bootstrap intervals |
| `final_project/results/images/*/062_medium/` | The preselected main figure's saved outputs |
| `final_project/results/public/` | Processed public examples and kernel-search records |
| `artifacts/ocr_outputs.zip` | Raw TSV, words, confidence, and timing for the corrected OCR run |
| `final_project/report_icassp/` | LaTeX report, generated tables, official template and provenance |
| `project_update/run_pilot.py`, `fonts/` | Reused renderer, classical methods, and exact fonts |

Full degraded images and candidate outputs can be regenerated. They are excluded from Git to keep the repository smaller. Public inputs are downloaded from the authors' pinned URLs and checked against SHA-256 hashes.

## Check the recorded results

Use Python 3.14 on Linux. Exact package versions used for the report are listed in `requirements.lock.txt` and `final_project/environment.json`.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock.txt
.venv/bin/python final_project/test_ocr_tsv.py
.venv/bin/python final_project/check_saved_results.py
```

The fast audit checks the 160 source hashes, disjoint source split, every aggregate, and both selectors' 2,304 choices. It does not rerun OCR. The TSV tests cover literal quotes, empty rows, and nonword rows.

## Run the experiment again

The pinned OCR packages were built for x86-64 Ubuntu 26.04. `dpkg-deb` is needed to extract them. The setup script writes only to `final_project/tools/runtime`, checks package hashes, and verifies the English language model hash. The archive packages retain their upstream copyright and license files. Other Linux distributions may require compatible system libraries.

```bash
.venv/bin/python final_project/setup_runtime.py
.venv/bin/python final_project/download_public.py

# Preserve the published metric records before making a fresh run.
mv final_project/results final_project/results_recorded
.venv/bin/python final_project/run_final.py prepare
.venv/bin/python final_project/run_final.py tune
.venv/bin/python final_project/run_final.py evaluate
.venv/bin/python final_project/run_final.py public
.venv/bin/python final_project/run_final.py summarize
.venv/bin/python final_project/make_figures.py
.venv/bin/python final_project/check_saved_results.py
```

The source images are rendered with the included fonts. `prepare` produces 1,440 degraded PNGs from 160 originals. The 32 validation sources select parameters; the remaining 128 sources provide 384 test pairs for each of the three artifact settings. The original pilot's IDs 0–29 are excluded.

The full run uses four worker processes. Allow several GB of disk space. Runtime depends on the CPU and library versions. Exact timing values are not expected to match across machines.

The optional Dockerfile documents a Linux environment. Build it with `docker build -t ece253 .`. The default command runs the saved-result audit; the full experiment can be run in an interactive container. The reported measurements were collected in the native environment described above, not in this container.

## Build the documents

Install [Tectonic 0.17.0](https://github.com/tectonic-typesetting/tectonic/releases/tag/tectonic%400.17.0) on `PATH`. After the result figures have been generated, rebuild the current report revision with:

```bash
.venv/bin/python final_project/report_icassp/make_report_data.py
cd final_project/report_icassp
tectonic report.tex
```

The report for handout 7 is `final_project/report_icassp/report.tex`. The official ICASSP 2027 files are included unchanged; their URLs and hashes are in `template_provenance.json`. The course requires at least eight pages, so the conference's shorter submission page limit does not apply here. Once the authors supply contribution percentages in `settings.json`, running `build_report.py` from the repository root also checks the required fields and copies the PDF to `Final_Submission/`.

The optional `build_deliverables.py` can rebuild a presentation and notes from these results. Those presentation files are outside this report revision and are not included here.

## How to read the results

- Main CER is the mean per-image edit distance divided by correct-text length. Strings are uppercased and restricted to A–Z and digits. Spaces, punctuation, and decimal points are not evaluated.
- PSNR and SSIM use RGB images with a 16-pixel border crop. OCR uses the full unscaled image.
- Synthetic deblurring uses the true kernel. Public deblurring uses an estimated straight-line kernel.
- Both selection rules use OCR words and confidence, never the correct text or clean reference to choose a test output. The original input is a candidate.
- Bootstrap intervals resample complete source images, keeping all three severity variants together.
- Public LOL images have no downloaded paired references. No PSNR, SSIM, or OCR accuracy is reported for them.
- The public joint check adds synthetic darkness to real blurred images. It estimates the kernel from the brighter original input, which supplies extra information.
- Fixed-method timing excludes OCR and disk I/O. Selector timing sums all candidate-generation and OCR-call times; it is not parallel batch throughput.

## OCR parsing correction

The final report uses the corrected December 7 run. An earlier parser incorrectly treated Tesseract's raw TSV as CSV-quoted text. In 88 cached calls, a recognized quote caused later TSV fields to be absorbed into the word text. This affected CER and candidate scores. The parser now treats quotes literally, stores raw TSV, and has regression tests. Parameter selection and all evaluation were rerun with a fresh cache. Earlier December 4 OCR numbers are superseded.

## Sources and assistance

Public-image URLs and hashes are in `final_project/data/public_provenance.json`. LOL examples are from the Retinex-Net authors; GoPro examples are from the DeepDeblur authors, whose dataset page specifies CC BY 4.0. The download script obtains those originals rather than redistributing a full public dataset. Fonts include their license files. OCR package copyright notices are retained in the Debian archives and extracted runtime.

The report cites the methods and data sources. AI-assisted coding tools were used for implementation, running experiments, figures, and drafting. This repository provides the code and saved records for checking the reported results.
