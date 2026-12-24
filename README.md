# VisionQC 3D

Finds shape defects on manufactured parts from a 3D scan. It compares each part with known good ones and answers **OK**, **NG** (defect, with position and size) or **UNMEASURABLE** (the scan cannot be trusted, with the reason).

The inspector is a standalone C++17 program. Python is used offline to choose thresholds, simulate defects and evaluate the results.

This is a prototype measured on a public benchmark. It has not been used in a factory.

[Tiếng Việt](README.vi.md)

![Four wall plugs: a good one marked OK, and bent, cut and contaminated ones marked NG with the defect highlighted](docs/images/dowel.jpg)

*Top: photo of the part. Bottom: how far its surface is from the closest good parts. The photo is not used for the decision. Images adapted from [MVTec 3D-AD](https://www.mvtec.com/company/research/datasets/mvtec-3d-ad), CC BY-NC-SA 4.0.*

## Results

Measured with the C++ program on the MVTec 3D-AD test images.

| Product | Defects found | Good parts rejected | Image AUROC |
|---|---|---|---|
| `dowel` (wall plug) | 104 / 104 | 0 / 26 | 1.000 |
| `cable_gland` | **43 / 85** | 0 / 21 | 0.793 |

The method works on the first product and only partly on the second. Both results are explained below.

### `dowel`

- The true miss rate may be up to 2.8% and the true false-reject rate up to 10.9% (95% upper bounds). The threshold is set to reject about 5% of good parts; it rejected 13 of the 274 used to set it.
- The margin is thin. The threshold is 0.339 mm, the weakest defect scores 0.349 mm and the highest good part 0.330 mm.
- These test images were scored several times during development, so this number is optimistic. An earlier version missed 3 defects and rejected 3 good parts.

### `cable_gland`, the second product

![Five cable glands: bent and cut ones are marked NG, while a small hole and a worn thread are missed](docs/images/cable_gland.jpg)

| Defect | Found |
|---|---|
| Bent | 20 / 20 |
| Cut | 16 / 22 |
| Hole | 3 / 21 |
| Thread | 4 / 22 |

Two more defective parts were reported as UNMEASURABLE, not OK.

**First run, `dowel` parameters unchanged: not a single good part could be measured.** This part is almost 40 mm tall, which broke three assumptions. I found the causes on the training and validation images only:

| Problem | Change |
|---|---|
| The tall part pulled the fitted tray surface away from the tray | Start the fit from the half of the points closest to the plane |
| Missing pixels on the dark tray joined up into one large "lost patch" | Ignore gaps narrower than 3 pixels |
| The part hides some of itself from the camera, and the tray ripples higher | Three input limits are now set per product, in `configs/` |

The `dowel` results did not change. The `cable_gland` parameters were committed before its test images were scored, and not tuned afterwards.

**Why holes and thread damage are missed.** Good cable glands already differ from each other: their median score is 0.41 mm, against 0.24 mm for dowels. The threshold therefore ends up at 0.537 mm. The holes and thread damage are shallow, with a median deviation of 0.26 mm and 0.34 mm, so they disappear in that variation. The photos show them clearly, so this product probably needs colour as well as shape. That has not been tried.

### Smallest detectable defect

Simulated round defects of known size on validation parts. The share found, with the 95% lower bound:

| `dowel` (34 parts) | Ø 2 mm | Ø 3 mm | Ø 4 mm | Ø 6 mm |
|---|---|---|---|---|
| Dent, 1 mm deep | 24% (≥ 12%) | 82% (≥ 68%) | 91% (≥ 79%) | 100% (≥ 92%) |
| Bump, 1 mm high | 29% (≥ 17%) | 88% (≥ 75%) | 97% (≥ 87%) | 100% (≥ 92%) |
| Missing material | 41% (≥ 27%) | 94% (≥ 83%) | 97% (≥ 87%) | 100% (≥ 92%) |

| `cable_gland` (23 parts) | Ø 2 mm | Ø 3 mm | Ø 4 mm | Ø 6 mm |
|---|---|---|---|---|
| Dent, 1 mm deep | 0% | 4% (≥ 0%) | 52% (≥ 34%) | 65% (≥ 46%) |
| Bump, 1 mm high | 4% (≥ 0%) | 0% | 57% (≥ 38%) | 70% (≥ 50%) |
| Missing material | 4% (≥ 0%) | 74% (≥ 55%) | 91% (≥ 75%) | 96% (≥ 81%) |

3 of the 34 `dowel` parts were already rejected before any defect was added, so up to 9 points of the small-defect `dowel` figures are not real detections. None of the 23 `cable_gland` parts were.

### Bad scans and repeatability

- Empty tray, foreign object, 40% of points lost, part out of view (simulated): UNMEASURABLE in all 136 `dowel` and 92 `cable_gland` trials.
- Good parts wrongly reported as UNMEASURABLE: 0 of 300 for `dowel`. For `cable_gland`, 5 of 199 training and validation parts and 0 of 21 test parts.
- Same part turned, tilted and measured again with added noise (simulated): the score varies by 0.007 to 0.019 mm (standard deviation). The verdict changed in 0 of 40 cases.

### Speed

Ryzen 7 5800H, per part, including reading the file. Median (95th percentile):

| | One core | All cores |
|---|---|---|
| `dowel`, C++ | 0.88 s (1.09) | 0.22 s (0.25) |
| `dowel`, Python + Open3D | 1.46 s (1.74) | 0.82 s (0.88) |
| `cable_gland`, C++ | 4.88 s (5.12) | 0.96 s (1.10) |

The Python reference and the C++ program give the same verdict on all 711 parts compared, with scores within 0.0001 mm.

## How it works

1. Fit the tray surface and keep what rises above it.
2. Check the scan. An empty tray, a second object, a part touching the image border or too many missing points gives UNMEASURABLE.
3. Align the part (ICP) with 48 good parts and keep the 20 closest. For `cable_gland` 47 are used, because one of the chosen scans was unusable.
4. Measure the distance in both directions: part to good part finds extra or deformed material, good part to part finds missing material. At each position the closest of the 20 counts.
5. Every region above the threshold is a defect. The threshold keeps 95% of the good parts that are not used as references.

## Run it

Ubuntu 24.04, Python 3.12.

```bash
sudo apt install cmake g++ pkg-config libeigen3-dev libopencv-dev libflann-dev libgtest-dev
```

```bash
cmake -S cpp -B cpp/build && cmake --build cpp/build -j4
```

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

Run the tests. They use synthetic scenes and need no dataset:

```bash
ctest --test-dir cpp/build -j4
```

```bash
.venv/bin/pytest -q
```

If ROS 2 is sourced and pytest fails on the `launch_testing` plugin, set `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`.

### Reproduce the results

Download `dowel` and `cable_gland` from [MVTec 3D-AD](https://www.mvtec.com/company/research/datasets/mvtec-3d-ad) and extract them to `datasets/mvtec_3d_ad/dowel` and `datasets/mvtec_3d_ad/cable_gland`. The licence is CC BY-NC-SA 4.0, and the dataset is not part of this repository.

```bash
.venv/bin/python scripts/evaluate_3d.py
```

```bash
.venv/bin/python scripts/characterize_3d.py
```

These use `dowel`. For the second product add `--config configs/cable_gland.yaml`; each script then takes about five minutes on 8 cores. Results go to `results/<product>/`.

To compare with the Python reference:

```bash
.venv/bin/python scripts/evaluate_3d.py --engine python
```

```bash
.venv/bin/python scripts/compare_engines.py --product dowel
```

### Inspect one part

`evaluate_3d.py` leaves a model file with the good parts, the limits and the threshold:

```bash
cpp/build/visionqc inspect --model results/dowel/inspector_cpp/model.yml.gz --log results/log.csv --heatmap-dir results/heatmap datasets/mvtec_3d_ad/dowel/test/bent/xyz/000.tiff
```

The exit code is 0 for OK, 1 for NG, 2 for UNMEASURABLE and 3 for an error. With several files it is the highest one, so 0 always means that every part is OK. The program refuses to run without a valid threshold.

For a new product, collect scans of good parts and set the limits in a new file in `configs/`.

## Limitations

- Laboratory data, not factory data. The bad scans and the defects of known size are simulated.
- Only shape is used. Shallow damage, scratches and colour defects are missed.
- Each new product needs its own good parts and its own input limits. On the second product, half of the defects were still missed.
- The tray must cover more than half of the measured points.
- Foreign objects lower than 4 mm are not reported, because the tray itself is uneven.
- The reported defect size is an estimate, usually too small for shallow defects.

## Repository

| Folder | Content |
|---|---|
| `cpp/` | The inspector: library, command line program, GoogleTest tests |
| `src/visionqc/` | Python reference, dataset reader, simulated defects, metrics |
| `scripts/` | Dataset check, evaluation, characterisation, C++ against Python |
| `configs/` | Parameters of each product |
| `tests/` | Python tests, which also run the C++ program |
| `docs/` | Design, plans and explanations, in Vietnamese |

Code comments and program messages are in Vietnamese.

## Dataset

Paul Bergmann, Xin Jin, David Sattlegger, Carsten Steger: *The MVTec 3D-AD Dataset for Unsupervised 3D Anomaly Detection and Localization*, VISAPP 2022. The dataset and the images in `docs/images/` are licensed under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/).
