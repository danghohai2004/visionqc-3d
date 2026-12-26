# VisionQC 3D

Checks manufactured parts for defects from a 3D scan and, for products that need it, a colour image of the same view. The inspector is a standalone C++17 program that runs on a CPU. Every part gets one of four answers:

| Answer | Meaning |
|---|---|
| **OK** | The part passes |
| **REVIEW** | The program is not sure. A person should look; the picture marks where |
| **NG** | The shape is clearly wrong, with position and size in mm |
| **UNMEASURABLE** | The scan cannot be trusted, with the reason |

This is a prototype measured on a public benchmark. It has not been used in a factory; see [what is missing](#what-is-missing-before-factory-use).

[Detailed results](docs/results.md) · [Reproduce, train and inspect](docs/usage.md) · [Tiếng Việt](README.vi.md)

![Animation: six parts slide into view, then each one gets its answer, a ring where the defect is, and what is really wrong with it](docs/images/demo.gif)

*Red ring: the shape is off. Yellow ring: the network sees surface damage. Parts were picked at random and the networks had not seen them; the time shown is the measured one. No defect is missed in these scenes, but some are over all test images. The frames are composed from single scans, not filmed on a conveyor. Images adapted from [MVTec 3D-AD](https://www.mvtec.com/company/research/datasets/mvtec-3d-ad), CC BY-NC-SA 4.0.*

## Results

MVTec 3D-AD test images. A defect counts as missed when it gets OK, because then nobody looks at it again.

| Product | Uses | Defects missed | Good parts sent to review | Good parts rejected |
|---|---|---|---|---|
| `dowel` (wall plug) | Shape | **3 / 104** | 1 / 26 | 0 / 26 |
| `cable_gland` | Shape | 34 / 87 | 0 / 21 | 0 / 21 |
| `cable_gland` | Shape and colour | **1 / 87**, up to 2 on slightly poorer images | 0–2 / 21 | 0 / 21 |

What these numbers do not show:

- **The samples are small.** With 95% confidence, the true miss rate is below 7.3% for `dowel` and below 7.1% for `cable_gland` with colour (counting 2 missed). This does not show that fewer than 1% are missed.
- **The colour result comes from cross-checking.** Networks trained on one half of the defects were scored on the other half, against pass levels written down beforehand. The delivered network was trained on all of them, so it has no score of its own.
- **The test images were scored several times** during development, and the review level was chosen after comparing results on them. New parts may give slightly worse figures.
- **One view sees less than half of the outer surface**, 48% of `dowel` and 42% of `cable_gland`. A defect on the underside is never seen, and the results above do not count it. See [what one view misses](docs/results.md#what-one-view-misses).
- **Most shallow dents pass.** The test images contain none. In simulation, with colour, 47–73% of the smooth dents and bumps of 1 mm were caught and 10–39% of those of 0.5 mm, depending on the light.
- **They cannot be compared with published results on this dataset**, which train on good parts only.

![Six cable glands: a good one marked OK, bent and cut ones marked NG, a small hole and a worn thread sent to review, and one shallow cut that is missed](docs/images/cable_gland.jpg)

*Top: the marked picture for the reviewer. Bottom: how far the surface is from the closest good parts. The hole and the thread damage barely show there, which is why this product needs colour. The last part has a shallow cut that both checks miss. Images adapted from [MVTec 3D-AD](https://www.mvtec.com/company/research/datasets/mvtec-3d-ad), CC BY-NC-SA 4.0.*

Time on a laptop with a Ryzen 7 5800H and no graphics card, including reading the files but not loading the model:

| | One part | Six parts in one frame |
|---|---|---|
| `dowel` | 0.08 s | 0.52 s |
| `cable_gland`, shape and colour | 0.21 s | **1.3–1.4 s** |

The [detailed results](docs/results.md) cover each kind of defect, the smallest detectable size, poorer images, bad scans, several parts in one frame, a trial of the review page with a person, and what was tried and dropped.

## How it works

1. Fit the tray surface and keep what rises above it.
2. Check the scan. An empty tray, a second object, a part touching the image border or too many missing points gives UNMEASURABLE.
3. Align the part (ICP) with 48 good parts (47 for `cable_gland`) and keep the 20 closest.
4. Measure the distance in both directions: part to good part finds extra or deformed material, good part to part finds missing material. Surface that is only hidden from the camera is ignored.
5. A region above the NG limit makes the part NG; one above the lower review limit makes it REVIEW. Both limits come from good parts only.
6. For `cable_gland`, a small U-Net sees the colour image together with the shape map. If it finds surface damage the part becomes REVIEW. **It can only ask for a person; it can never reject a part or overrule the shape check.**

The network is trained in PyTorch, exported to ONNX and run by OpenCV inside the C++ program. Python is used offline to choose limits, simulate defects, train and evaluate. A separate Python version of the shape check gives the same scores as the C++ program, within 0.0001 mm on 711 scans.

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

The tests use synthetic scenes and need no dataset:

```bash
ctest --test-dir cpp/build -j4
```

```bash
.venv/bin/pytest -q
```

If ROS 2 is sourced and pytest fails on the `launch_testing` plugin, set `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`.

With the [dataset](docs/usage.md#dataset) in place, measure `dowel` and then inspect one bent part:

```bash
.venv/bin/python scripts/evaluate_3d.py
```

```bash
cpp/build/visionqc inspect --model results/dowel/inspector_cpp/model.yml.gz --log results/log.csv --heatmap-dir results/heatmap datasets/mvtec_3d_ad/dowel/test/bent/xyz/000.tiff
```

The exit code is 0 OK, 1 REVIEW, 2 NG, 3 UNMEASURABLE or 4 error. The log and the marked picture go to `results/`. Colour images, several parts in one frame, the review page, training and all other options are in [docs/usage.md](docs/usage.md).

## What is missing before factory use

The program judges scans that are already saved as files. Roughly in this order:

| Missing | First step |
|---|---|
| Real scanner and real parts | Scan about 50 good parts and the known defects of one product, then repeat the measurements |
| Views of the other sides. Two still leave the sides open; three catch 91% of simulated 3 mm chips around `cable_gland`, one catches 32% | Turn the part by 120° between three scans, add a camera for each end, then run known defects facing away from the scanner |
| Light that shows dents. More training did not solve this | Try a low light from the side on a few dented parts |
| More defective parts. Showing a miss rate below 1% takes about 300 defects without a single miss | Collect rejected parts from production, and keep some that the network never sees |
| Repeatability on real parts; so far it is only simulated | Scan 10 parts 10 times each, taking them off the tray in between |
| An agreed list of defects that must be caught | Agree on the smallest one with quality control, then test exactly that |
| People for the review. About 50 to 70 of every 1,000 good parts would be held, estimated from fewer than 100 parts | Agree on who checks them, then count again on the first 1,000 real parts |
| Scanner trigger and a signal to a reject gate | The program can already [run all the time](docs/usage.md#running-all-the-time-at-a-station) and answer each scan at once; connect both signals to it |
| Speed for the station. Computing alone allows about 270 `cable_gland` per minute, six per frame | Get the required time per part, then measure on the target computer |
| Watching for drift from tool wear or a moved scanner | Check one reference part every shift and plot its score |

<img src="docs/images/views.png" width="620" alt="Rings showing the cross-section of each part with one, two and three cameras around it. With one or two cameras chips on the sides are missed; with three almost all are caught">

*Simulated 3 mm chips anywhere around the body, without the two ends. Darker means more often caught.*

The realistic first use is a sampling station or an extra check next to a human inspector. It is not ready to replace an inspector.

The [other limitations](docs/results.md#limitations), such as foreign objects lower than 4 mm and scratches on `dowel`, are in the detailed results.

## Repository

| Folder | Content |
|---|---|
| `cpp/` | The inspector: library, command line program, GoogleTest tests |
| `src/visionqc/` | Python reference, dataset reader, simulated defects, network, metrics |
| `scripts/` | Evaluation, training, speed, review page |
| `configs/` | Parameters of each product |
| `tests/` | Python tests, which also run the C++ program |
| `docs/` | Detailed results and usage in English and Vietnamese; [log of every trial](docs/thu-nghiem.md) in Vietnamese |

Code comments and program messages are in Vietnamese.

## Licence and dataset

The code is under the [MIT licence](LICENSE). It does not cover the dataset, networks trained on it, or the images in `docs/images/`. Those are licensed under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/), which allows non-commercial use only.

Paul Bergmann, Xin Jin, David Sattlegger, Carsten Steger: *The MVTec 3D-AD Dataset for Unsupervised 3D Anomaly Detection and Localization*, VISAPP 2022.
