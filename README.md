# VisionQC 3D

Finds shape defects on manufactured parts from a 3D scan. It compares each part with known good ones and answers **OK**, **NG** (defect, with position and size) or **UNMEASURABLE** (the scan cannot be trusted, with the reason).

The inspector is a standalone C++17 program. Python is used offline to choose thresholds, simulate defects and evaluate the results.

This is a prototype measured on a public benchmark. It has not been used in a factory; see [what is missing](#what-is-missing-before-factory-use).

[Tiếng Việt](README.vi.md)

![Four wall plugs: a good one marked OK, and bent, cut and contaminated ones marked NG with the defect highlighted](docs/images/dowel.jpg)

*Top: photo of the part. Bottom: how far its surface is from the closest good parts. The photo is not used for the decision. Images adapted from [MVTec 3D-AD](https://www.mvtec.com/company/research/datasets/mvtec-3d-ad), CC BY-NC-SA 4.0.*

## Results

Measured with the C++ program on the MVTec 3D-AD test images.

| Product | Defects found | Good parts rejected | Image AUROC |
|---|---|---|---|
| `dowel` (wall plug) | 101 / 104 | 1 / 26 | 0.995 |
| `cable_gland` | **50 / 85** | 0 / 21 | 0.866 |

The method works on the first product and only partly on the second. Both results are explained below, together with what earlier versions scored.

### `dowel`

- The true miss rate may be up to 7.3% and the true false-reject rate up to 17.0% (95% upper bounds). The threshold is set to reject about 5% of good parts; it rejected 14 of the 274 used to set it.
- These test images were scored several times during development. The previous version found all 104 and rejected none, with a thin margin; the change that helps `cable_gland` costs three detections here (see below).

### `cable_gland`, the second product

![Five cable glands: bent and cut ones are marked NG, while a small hole and a worn thread are missed](docs/images/cable_gland.jpg)

| Defect | Found |
|---|---|
| Bent | 20 / 20 |
| Cut | 17 / 22 |
| Hole | 5 / 21 |
| Thread | 8 / 22 |

Two more defective parts were reported as UNMEASURABLE, not OK.

**First run, `dowel` parameters unchanged: not a single good part could be measured.** This part is almost 40 mm tall, which broke three assumptions. I found the causes on the training and validation images only:

| Problem | Change |
|---|---|
| The tall part pulled the fitted tray surface away from the tray | Start the fit from the half of the points closest to the plane |
| Missing pixels on the dark tray joined up into one large "lost patch" | Ignore gaps narrower than 3 pixels |
| The part hides some of itself from the camera, and the tray ripples higher | Three input limits are now set per product, in `configs/` |

With these changes it found 43 of 85 defects. The parameters were committed before the test images were scored.

**Second run: hidden surface is not missing material.** The tall part hides some of itself, and the program counted the hidden surface as missing. Good parts got high scores, which pushed the threshold up to 0.537 mm and buried the shallow defects. Now a surface that lies *below* what the camera measured is treated as hidden. Places where the sensor returned nothing still count as missing, because a real hole can look like that.

| | First run | Second run |
|---|---|---|
| `cable_gland`: defects found, good rejected, AUROC | 43 / 85, 0 / 21, 0.793 | 50 / 85, 0 / 21, 0.866 |
| `dowel`: defects found, good rejected, AUROC | 104 / 104, 0 / 26, 1.000 | 101 / 104, 1 / 26, 0.995 |
| Simulated defects found on `cable_gland` parts not used to design the fix (8 kinds) | 38% | 49% |
| Simulated defects found on `dowel` (17 kinds) | 79% | 90% |

- The acceptance rules were written down before coding, and the decision was committed before the test images were scored. Both products use the same method.
- **The fix has a cost on `dowel`.** Two of the three missed parts carry dirt that sticks out. The old version also counted the surface under the dirt as missing, which helped by accident. Keeping the old method for `dowel` only would now mean choosing by test results, so I did not.
- The `cable_gland` test images have now been scored twice, and the first run influenced which defect sizes I simulated. The second number is therefore less objective than the first.
- The net gain of 7 defects is 12 newly found and 5 newly missed.

**Why holes and thread damage are missed.** The threshold is 0.362 mm, because good parts differ from each other. Half of the parts with a hole or thread damage score below 0.32 mm, so they disappear in that variation. The photos show them clearly, so this product probably needs colour as well as shape.

**Colour trial: not adopted.** I ran PatchCore (anomalib, ResNet-18) on the colour images, with marks simulated on good parts and limits fixed beforehand. The test images were not used. On 24 parts kept for confirmation it found 75% of dark marks (Ø 3 mm) and 58% of scuffs (Ø 7 mm); the limit was 60% for both. Combined with the 3D score at the same 5% false-reject rate, the share of simulated 3D defects found fell from 55% to 50%, and the limit was 5 points. Both misses are narrow, but a second group of 24 parts gave the same verdict. Several of the highest scores on good parts came from the embossed lettering, so more reference parts may help; that has not been tried.

### Smallest detectable defect

Simulated round defects of known size on validation parts. The share found, with the 95% lower bound:

| `dowel` (34 parts) | Ø 2 mm | Ø 3 mm | Ø 4 mm | Ø 6 mm |
|---|---|---|---|---|
| Dent, 1 mm deep | 79% (≥ 65%) | 97% (≥ 87%) | 97% (≥ 87%) | 100% (≥ 92%) |
| Bump, 1 mm high | 56% (≥ 40%) | 88% (≥ 75%) | 94% (≥ 83%) | 97% (≥ 87%) |
| Missing material | 88% (≥ 75%) | 94% (≥ 83%) | 97% (≥ 87%) | 100% (≥ 92%) |

| `cable_gland` (23 parts) | Ø 2 mm | Ø 3 mm | Ø 4 mm | Ø 6 mm |
|---|---|---|---|---|
| Dent, 1 mm deep | 35% (≥ 19%) | 61% (≥ 42%) | 70% (≥ 50%) | 78% (≥ 60%) |
| Bump, 1 mm high | 4% (≥ 0%) | 52% (≥ 34%) | 74% (≥ 55%) | 74% (≥ 55%) |
| Missing material | 78% (≥ 60%) | 96% (≥ 81%) | 96% (≥ 81%) | 96% (≥ 81%) |

Good parts rejected before any defect was added: 2 of the 34 `dowel` parts and 1 of the 23 `cable_gland` parts, so up to 6 and 4 points of these figures are not real detections.

Smooth, shallow bumps are the weak spot: a rounded 1 mm bump of Ø 4 mm was found in 79% of `dowel` and 4% of `cable_gland` trials.

### Bad scans and repeatability

- Empty tray, foreign object, 40% of points lost, part out of view (simulated): UNMEASURABLE in all 136 `dowel` and 92 `cable_gland` trials.
- Good parts wrongly reported as UNMEASURABLE: 0 of 300 for `dowel`. For `cable_gland`, 5 of 199 training and validation parts and 0 of 21 test parts.
- Same part turned, tilted and measured again with added noise (simulated): the score varies by 0.012 to 0.022 mm (standard deviation). The verdict changed in 1 of 40 cases.

### Speed

Ryzen 7 5800H, per part, including reading the file. Median (95th percentile):

| | One core | All cores |
|---|---|---|
| `dowel` | 1.01 s (1.24) | 0.26 s (0.31) |
| `cable_gland` | 5.32 s (5.59) | 1.10 s (1.19) |

The occlusion fix itself costs at most 3%, measured against the previous version in the same session.

The Python reference and the C++ program give the same verdict on all 711 parts compared, with scores within 0.0001 mm.

## How it works

1. Fit the tray surface and keep what rises above it.
2. Check the scan. An empty tray, a second object, a part touching the image border or too many missing points gives UNMEASURABLE.
3. Align the part (ICP) with 48 good parts and keep the 20 closest. For `cable_gland` 47 are used, because one of the chosen scans was unusable.
4. Measure the distance in both directions: part to good part finds extra or deformed material, good part to part finds missing material, ignoring surface that is only hidden from the camera. At each position the closest of the 20 counts.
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

## What is missing before factory use

This prototype judges scans that are already saved as files. These parts would carry over to a real station:

- A bad scan is reported as UNMEASURABLE instead of being passed as good.
- It runs on a CPU, without a graphics card, and uses under 200 MB of memory.
- Setting up a product needs good parts only. Factories usually have few defective ones.
- Every part can leave a line in a CSV log and a heat map, so a decision can be checked later.

What still has to be done, roughly in this order:

| Missing | Why it matters | First step |
|---|---|---|
| Real scanner and real parts | All scans come from one public dataset. A different scanner has different noise and blind spots | Scan about 50 good parts and the known defects of one product, then repeat the measurements above |
| Repeatability on real parts | So far it is only simulated | Scan 10 parts 10 times each, taking them off the tray in between |
| An agreed defect list | "Good enough" depends on what each miss costs. `cable_gland` still misses 35 of 85 defects | Agree with quality control on the smallest defect that must be caught, then test exactly that |
| A plan for false alarms | The threshold rejects about 5% of good parts, so about 50 of every 1,000 would need a second look | Agree on who checks them, or accept more misses for fewer alarms |
| Line connection | The program reads files. It has no scanner trigger and no signal to a reject gate | Keep it running as a service. Today every start reloads the model, which adds 0.35 s (`dowel`) or 0.75 s (`cable_gland`) |
| Speed for the station | On the laptop used here, computing alone allows about 3 `dowel` per second, or 50 `cable_gland` per minute. Scanning and handling come on top | Get the required time per part first, then measure on the target computer |
| Watching for drift | Tool wear or a moved scanner slowly changes the scores | Check one reference part every shift and plot its score |

With these numbers, the realistic first use is a sampling station or an extra check next to a human inspector, for parts like `dowel`. It is not ready to replace an inspector.

## Limitations

- Laboratory data, not factory data. The bad scans and the defects of known size are simulated.
- Only shape is used. Shallow damage, scratches and colour defects are missed. A first colour trial did not reach its limits.
- Each new product needs its own good parts and its own input limits. On the second product, 35 of 85 defects are still missed.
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
| `docs/` | Design, experiment notes and explanations, in Vietnamese |

Code comments and program messages are in Vietnamese.

## Licence

The code is under the [MIT licence](LICENSE). It does not cover the dataset or the images in `docs/images/`, which allow non-commercial use only; see below.

## Dataset

Paul Bergmann, Xin Jin, David Sattlegger, Carsten Steger: *The MVTec 3D-AD Dataset for Unsupervised 3D Anomaly Detection and Localization*, VISAPP 2022. The dataset and the images in `docs/images/` are licensed under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/).
