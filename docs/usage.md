# Reproduce, train and inspect

[Back to the README](../README.md)

## Install

### Docker

```bash
docker build -t visionqc .
```

The image runs the same `visionqc` program as below. Without arguments, `docker run --rm visionqc` runs `visionqc demo`, which inspects four made-up parts:

```text
OK  visionqc-demo/good.tiff  0.162672 mm
REVIEW  visionqc-demo/shallow_dent.tiff  near_limit  0.712633 mm
NG  visionqc-demo/deep_dent.tiff  deviation  1.995714 mm
UNMEASURABLE  visionqc-demo/empty_tray.tiff  no_part
```

This shows that the program works, not how accurate it is. To use your own files, give it a folder; paths are then relative to that folder:

```bash
docker run --rm -i --user "$(id -u):$(id -g)" -v "$PWD:/data" visionqc demo
```

This leaves the scans, the model and the marked pictures in `visionqc-demo/`.

### Ubuntu 24.04 package

Install the build tools, build the package, then install it. A station only needs the last command and the `.deb` file:

```bash
sudo apt install cmake dpkg-dev g++ pkg-config libeigen3-dev libopencv-dev libflann-dev libgtest-dev
```

```bash
cmake -S cpp -B cpp/build && cmake --build cpp/build -j4 --target package
```

```bash
sudo apt install ./cpp/build/visionqc_1.0.0_amd64.deb
```

`visionqc demo` then checks the installation: exit code 0 means that all four answers were as expected. `sudo apt remove visionqc` removes the program.

Neither package contains models or networks trained on the dataset, because its licence is non-commercial. Bring your own model file, made with `visionqc build-model` or the scripts below.

### Building from source, and Python

The commands in the rest of this page use `cpp/build/visionqc`, built by the second command above, and the Python packages:

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

The tests need no dataset:

```bash
ctest --test-dir cpp/build -j4
```

```bash
.venv/bin/pytest
```

If ROS 2 is sourced and pytest fails on the `launch_testing` plugin, set `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`.

## Dataset

Download `dowel` and `cable_gland` from [MVTec 3D-AD](https://www.mvtec.com/company/research/datasets/mvtec-3d-ad) and extract them to `datasets/mvtec_3d_ad/dowel` and `datasets/mvtec_3d_ad/cable_gland`. The licence is CC BY-NC-SA 4.0, and the dataset is not part of this repository.

| | `train` (good) | `validation` (good) | `test` |
|---|---|---|---|
| `dowel` | 288 | 34 | 26 good, 104 defective |
| `cable_gland` | 223 | 23 | 21 good, 87 defective |

- Colour: PNG, 400 × 400. 3D: TIFF, 400 × 400 × 3, float32, in metres, on the same pixel grid; `(0, 0, 0)` marks a point that was not measured.
- Check the download: `.venv/bin/python scripts/inspect_dataset.py`

## Reproduce the results

```bash
.venv/bin/python scripts/evaluate_3d.py
```

```bash
.venv/bin/python scripts/characterize_3d.py
```

These use `dowel`. The dents with colour come from `scripts/characterize_colour.py --config configs/cable_gland.yaml`, which needs the trained network and takes about 20 minutes. For the second product add `--config configs/cable_gland.yaml`; each script then takes two to four minutes on 8 cores. Results go to `results/<product>/`.

To compare with the Python reference, which takes about 9 minutes for `cable_gland`:

```bash
.venv/bin/python scripts/evaluate_3d.py --engine python
```

```bash
.venv/bin/python scripts/compare_engines.py --product dowel
```

## Train the network

Only needed for `cable_gland`. The trained weights are not in the repository, because the dataset licence does not allow commercial use. The extra packages are a large download, and a graphics card with 4 GB is enough.

```bash
.venv/bin/pip install -r requirements-train.txt
```

```bash
.venv/bin/python scripts/train_network.py data --config configs/cable_gland.yaml
```

```bash
.venv/bin/python scripts/train_network.py real-gate --config configs/cable_gland.yaml
```

```bash
.venv/bin/python scripts/train_network.py final --config configs/cable_gland.yaml
```

`real-gate` trains six networks, scores each half of the defects once and refuses to score again. `final` only runs if that check passed. It trains three networks on all defects and writes the model to `results/cable_gland/with_network/`. On an RTX 3050 laptop card one network takes about 20 minutes.

After a change to the measurement, `recheck` scores the six networks again without training them, and stops if they got worse. It also writes the two models used for the animation in the README, where each network only sees defects it was not trained on:

```bash
.venv/bin/python scripts/train_network.py recheck --config configs/cable_gland.yaml
```

```bash
.venv/bin/python scripts/make_demo.py
```

## Inspect one part

`evaluate_3d.py` leaves a model file with the good parts and the limits:

```bash
cpp/build/visionqc inspect --model results/dowel/inspector_cpp/model.yml.gz --log results/log.csv --heatmap-dir results/heatmap datasets/mvtec_3d_ad/dowel/test/bent/xyz/000.tiff
```

A model with a network also needs the colour image, a PNG with the same name:

```bash
cpp/build/visionqc inspect --model results/cable_gland/with_network/model.yml.gz --rgb-dir datasets/mvtec_3d_ad/cable_gland/test/hole/rgb --log results/log.csv --heatmap-dir results/heatmap datasets/mvtec_3d_ad/cable_gland/test/hole/xyz/010.tiff
```

- Exit code: 0 OK, 1 REVIEW, 2 NG, 3 UNMEASURABLE, 4 error. With several files it is the highest one, so 0 always means that every part is OK.
- For one part scanned from several sides, pass all its scans in one command: the exit code is the worst answer of the sides. This only combines the answers; no part in the dataset was scanned from several sides to test it.
- The CSV log has one line per part: time, answer, reason, scores, limits, and position and size of each defect.
- `--heatmap-dir` writes the shape map and the marked picture. `--multi` allows several separate parts in one image.
- The program refuses to run without an NG limit, or when a model with a network gets no colour image.

### Running all the time at a station

`--stdin` replaces the list of files: the program loads the model once and then waits. Each line it receives is one XYZ file. Each file is answered at once, ending with a line `DONE  <code>  <file>`, with the same codes as above:

```bash
echo datasets/mvtec_3d_ad/dowel/test/bent/xyz/000.tiff | cpp/build/visionqc inspect --model results/dowel/inspector_cpp/model.yml.gz --log results/log.csv --stdin
```

With Docker, keep the `-i` in the command shown above.

A damaged or missing file gets code 4 and the program goes on. It stops when its input is closed. The link to the scanner trigger and the reject gate is not included, because it depends on the machines at the station.

### The live screen

`scripts/station.py` reads the same kind of input, one scan file per line, and opens a page on which the operator answers the doubtful parts. Without a scanner, `scripts/simulate_line.py` plays the conveyor: it composes a frame of six parts from the dataset every few seconds. It needs the models written by `recheck` (see [training](#train-the-network)); this one has not seen the defects that are shown:

```bash
.venv/bin/python scripts/simulate_line.py | .venv/bin/python scripts/station.py --multi --model results/cable_gland/network/half_A/model.yml.gz --rgb-dir results/line
```

For `dowel`, which uses shape only and needs no training:

```bash
.venv/bin/python scripts/simulate_line.py --config config.yaml --half none | .venv/bin/python scripts/station.py --multi --model results/dowel/inspector_cpp/model.yml.gz --rgb-dir results/line
```

- Add `--conveyor` to the station command to see a belt above the buttons: the parts pass the scanner and are sorted by its answer. The pictures, the answers and the decisions are real; the belt, the grippers and the bins are only drawn, and the drawing runs a few seconds behind the program. Open the page at the start of a run, because it counts only what it has seen.
- Decisions go to `results/station/<start time>/decisions.csv`: `pass`, `reject`, `hold` (nobody has answered yet) or `rescan`. The last line for a part is the one that counts.
- After a restart the screen first asks about the parts still waiting from earlier runs in the same folder; their answers go to the `decisions.csv` of the run that measured them. To drop them, delete the `waiting` folder of that run.
- If one frame gets no answer within 30 seconds, the inspection is stopped and the screen tells the operator to hold all parts. Change the limit with `--timeout`; start the station again to continue.
- What is really wrong with each simulated part is in `results/line/truth.csv`. The screen does not read it.
- Add `--kiosk` to the station command to fill the whole screen, without an address bar or tabs. It needs Chrome, Chromium or Edge; Alt+F4 closes it. This does not lock the computer: that is a setting of the operating system.
- The page opens only on the computer that runs it. Stop with Ctrl+C; parts without an answer stay on `hold` and are asked again next time.

## New products and the review page

For a new product, collect scans of good parts and set the limits in a new file in `configs/`.

To check the doubtful parts of a run, give it a log of its own and build the review page:

```bash
.venv/bin/python scripts/review_page.py --log results/log.csv --rgb-dir datasets/mvtec_3d_ad/cable_gland/test/hole/rgb --out results/review.html
```
