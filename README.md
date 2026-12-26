# VisionQC 3D

Checks manufactured parts for defects from a 3D scan and, for products that need it, a colour image of the same view. Every part gets one of four answers:

| Answer | Meaning |
|---|---|
| **OK** | The part passes |
| **REVIEW** | The program is not sure. A person should look; the picture marks where |
| **NG** | The shape is clearly wrong, with position and size in mm |
| **UNMEASURABLE** | The scan cannot be trusted, with the reason |

The inspector is a standalone C++17 program that runs on a CPU. Python is used offline to choose limits, simulate defects, train the network and evaluate the results.

This is a prototype measured on a public benchmark. It has not been used in a factory; see [what is missing](#what-is-missing-before-factory-use).

[Tiếng Việt](README.vi.md)

![Animation: six parts slide into view, then each one gets its answer, a ring where the defect is, and what is really wrong with it](docs/images/demo.gif)

*Red ring: the shape is off. Yellow ring: the network sees surface damage. The time shown is the measured one. Each scene has two good parts and one of each defect kind, picked at random with a fixed seed, not chosen by hand. None of the defects in these scenes is missed; over all test images some are, see [Results](#results). The networks had not seen these parts. The frames are composed from single scans, not filmed on a conveyor, and brightened for display. Images adapted from [MVTec 3D-AD](https://www.mvtec.com/company/research/datasets/mvtec-3d-ad), CC BY-NC-SA 4.0.*

## Results

MVTec 3D-AD test images. A defect counts as missed when it gets OK, because then nobody looks at it again.

| Product | Uses | Defects missed | Good parts sent to review | Good parts rejected |
|---|---|---|---|---|
| `dowel` (wall plug) | Shape | **3 / 104** | 1 / 26 | 0 / 26 |
| `cable_gland` | Shape | 34 / 87 | 0 / 21 | 0 / 21 |
| `cable_gland` | Shape and colour | **1 / 87**, up to 2 on slightly poorer images | 0–2 / 21 | 0 / 21 |

Please read these with the following in mind:

- **The samples are small.** With 95% confidence, the true miss rate is below 7.3% for `dowel` and below 7.1% for `cable_gland` with colour (counting 2 missed). This does not show that fewer than 1% are missed.
- **The colour result comes from cross-checking.** The defect images were split into two halves. Networks trained on one half were scored on the other, against pass levels written down beforehand. One half held 2 good parts, the other none.
- **It cannot be compared with published results on this dataset**, which train on good parts only.
- **This is the second scoring on the same defect images.** The first network missed 2 and held 4 and 2 good parts, but failed on noisy images (see below), so it was retrained and scored again. One defect more or less out of 87 is chance, not progress. The same networks were scored again to check faster versions of the program and to choose the review level below.
- **The delivered network has no score of its own.** It was trained on all the defect images, so none are left to test it on.
- **The test images were scored several times** during development, so they are not fully independent any more. One setting was chosen after comparing results on them: how many good parts are sent to a person. New parts may therefore give slightly worse figures.
- **How many good parts go to a person is a choice.** The limits hold at most 5% of the good parts they were set on; earlier it was 10%. On the test images the same number of defects was missed at both levels, but at 2% it rose to 4 / 87 and 6 / 104. The limits rest on fewer than 100 good parts per product. Drawing those parts again at random 1,000 times gave 1.5 of 87 and 3.3 of 104 missed on average, and at most 4 in 95% of the draws. About 7% of the `cable_gland` parts left out of a draw were held.

### `cable_gland`: from unusable to 1 or 2 missed

![Six cable glands: a good one marked OK, bent and cut ones marked NG, a small hole and a worn thread sent to review, and one shallow cut that is missed](docs/images/cable_gland.jpg)

*Top: the marked picture for the reviewer. Red ring: the shape is off. Yellow ring: the network sees surface damage. Bottom: how far the surface is from the closest good parts. The hole and the thread damage barely show there, which is why this product needs colour. The last part has a shallow cut next to the thread that both checks miss. The networks used for this picture had not seen these parts. Images adapted from [MVTec 3D-AD](https://www.mvtec.com/company/research/datasets/mvtec-3d-ad), CC BY-NC-SA 4.0.*

| Step | Defects missed, of 87 |
|---|---|
| Parameters of `dowel` unchanged | Not a single good part could be measured |
| Input limits set for this product | 42 |
| Surface hidden from the camera no longer counts as missing material | 35 |
| Parts close to the limit go to a person instead of passing | 30 |
| Small network that looks at the colour image and the shape map | 2 |
| The same network, also trained on degraded images | 1 |
| Faster alignment, same networks | 1 |
| Half as many good parts sent to a person, same networks | 1 |

The shape check alone cannot get much further. Good parts already differ from each other by up to 0.3 mm, and most holes and worn threads change the shape by less than that. In the colour image they are easy to see.

| Defect | Missed by shape alone | Missed with colour |
|---|---|---|
| Bent | 0 / 21 | 0 / 21 |
| Cut | 4 / 22 | 1 / 22 |
| Hole | 16 / 22 | 0 / 22 |
| Thread | 14 / 22 | 0 / 22 |

The two columns use slightly different limits (0.351 mm, and 0.373 or 0.384 mm plus the network). When both limits were chosen from the same good parts, shape alone missed 34 and the network version 1. Eight defects lie between 0.316 and 0.351 mm, so the shape result depends strongly on the limit.

**Poorer colour images.** The first network held almost every good part as soon as the image had a little noise or compression, so it would hardly have worked with a real camera. It was trained again, with half of the training images made worse at random. Good parts held for a person, of 91 not used for training:

| Colour image (changed by software) | First network, 10% level | Current network, 10% level | Current network, 5% level (now) |
|---|---|---|---|
| Original | 8 | 9 | 3 |
| Noise, JPEG 90, sharpened, jagged edges | 91, 44, 33, 90 | 9, 9, 12, 9 | 3, 6, 4, 4 |
| Eight other small changes, such as light, blur and resolution | 6–12 | 7–10 | 3–6 |
| Strong noise, JPEG 70 | 91, 74 | 7, 8 | 3, 4 |
| 0.2% dead pixels | 91 | 54 | **38** |

Dead pixels still break it, so they must be repaired before the image reaches the program. One cut that is caught on the original image by a small margin is missed on 13 of the 17 changed versions, and one worn thread on 3 of them.

**What did not work.** Two approaches were dropped because they failed limits that had been fixed beforehand: PatchCore (anomalib) on the colour images, and a network trained only on simulated damage. The network failed both rounds, because its result changed too much from one training run to the next. The full record, in Vietnamese, is in [docs/thu-nghiem](docs/thu-nghiem/).

### `dowel`

![Five wall plugs: a good one marked OK, three defects marked NG, and a small contamination sent to review](docs/images/dowel.jpg)

Of the 104 defects, 95 are NG, 6 go to review and 3 are missed: one bent part and two with a little dirt. Catching those three would mean holding 30% of the good parts.

### Smallest detectable defect

Simulated round defects of known size on good validation parts, **shape check only**. Share that does not get OK, with the 95% lower bound:

| `dowel` (34 parts) | Ø 2 mm | Ø 3 mm | Ø 4 mm | Ø 6 mm |
|---|---|---|---|---|
| Dent, 1 mm deep | 82% (≥ 68%) | 97% (≥ 87%) | 97% (≥ 87%) | 100% (≥ 92%) |
| Bump, 1 mm high | 56% (≥ 40%) | 91% (≥ 79%) | 94% (≥ 83%) | 97% (≥ 87%) |
| Missing material | 85% (≥ 72%) | 94% (≥ 83%) | 97% (≥ 87%) | 100% (≥ 92%) |

| `cable_gland` (23 parts) | Ø 2 mm | Ø 3 mm | Ø 4 mm | Ø 6 mm |
|---|---|---|---|---|
| Dent, 1 mm deep | 39% (≥ 22%) | 65% (≥ 46%) | 70% (≥ 50%) | 78% (≥ 60%) |
| Bump, 1 mm high | 9% (≥ 2%) | 52% (≥ 34%) | 74% (≥ 55%) | 78% (≥ 60%) |
| Missing material | 83% (≥ 65%) | 96% (≥ 81%) | 96% (≥ 81%) | 96% (≥ 81%) |

Before any defect was added, 3 of the 34 `dowel` parts and 2 of the 23 `cable_gland` parts already did not get OK, so up to 9 points of these figures are not real detections. Smooth, shallow bumps are the weak spot: a rounded 1 mm bump of Ø 4 mm was caught in 79% of the `dowel` and 17% of the `cable_gland` trials. Over all 17 simulated defects, on parts that passed before, the shape check catches 87% for `dowel` and 60% for `cable_gland`. Before the faster alignment and the lower review level it was 90% and 64%.

**Smooth dents and bumps with colour.** The test images contain no dents, so the 1 / 87 above says nothing about them. They were simulated under conditions closer to a production line: six `cable_gland` per frame, slightly poorer images, random positions, 91 good parts the network was not trained on. The brightness inside each dent was changed under three simulated lights: one fitted to the image, a softer one and a glossy surface. Share that does not get OK, Ø 2 to 6 mm together:

| Depth or height | Shape only | Shape and colour, depending on the light |
|---|---|---|
| 1 mm | 20% | **47–73%** |
| 0.5 mm | 2% | 10–39% |
| 0.3 mm | 1% | 0–9% |

Colour helps a lot, but **most smooth dents shallower than 1 mm still pass**. As a control, dents of 0.05 mm were added too. None of 87 was held with colour, and 1 of 86 by the shape check alone. The light is simulated without cast shadows, and there was no real dent to compare it with.

The limit is what the picture shows. Of the dents that change the brightness by at least 40 of 255 levels, 81% were caught; below 15 levels, 4%. Networks trained on such dents caught only 4 points more at 0.5 mm. The level fixed beforehand was 15, so they were dropped.

### Bad scans and repeatability

- Empty tray, foreign object, 40% of points lost, part out of view (simulated): UNMEASURABLE in all 136 `dowel` and 92 `cable_gland` trials.
- Good parts wrongly reported as UNMEASURABLE: 0 of 300 for `dowel`. For `cable_gland`, 5 of 199 training and validation parts and 0 of 21 test parts.
- Same part turned, tilted and measured again with added noise (simulated): the score varies by 0.012 to 0.025 mm (standard deviation). None of the 40 cases changed its answer.

### Speed

Laptop with a Ryzen 7 5800H, no graphics card, including reading the files but not loading the model. Median:

| | One part, all cores | Six parts in one frame, all cores | Six parts, one core |
|---|---|---|---|
| `dowel` | 0.08 s | 0.52 s | 1.9 s |
| `cable_gland`, shape | 0.15 s | 0.93 s | 4.3 s |
| `cable_gland`, shape and colour | 0.21 s | **1.3–1.4 s** | 5.9 s |

Loading the model takes another 0.5 s (`dowel`) to 2.4 s (`cable_gland` with colour), so a station should load it once and inspect many images. It uses up to 0.48 GB of memory, with six parts in the frame.

A Python reference of the shape check gives the same score as the C++ program, within 0.0001 mm, on all 711 scans compared, and refuses the same scans. The review limit exists only in the C++ program.

### Several parts in one frame

`--multi` gives each separate part its own answer. This was tested on frames composed from single scans, not on a real conveyor:

- `cable_gland` with colour, tested with the current version: every part was found, and 3 of 176 answers differed from the same part photographed alone. All three were good parts: one went from REVIEW to OK, one from OK to REVIEW and one from OK to NG.
- The shape check was tested on earlier, slower versions. For `cable_gland` it passed: no answer changed because of a neighbour.
- `dowel` **did not pass**: scores moved by up to 0.027 mm for 95% of the parts, and the limit was 0.02 mm. One of 170 answers changed without being close to the limit. Treat it as not yet validated.
- Two parts that touch were never passed as OK.

### Checking the doubtful parts

`scripts/review_page.py` turns the log and the colour images into one HTML file that works offline. It enlarges and circles each doubtful spot. The reviewer taps only the defective parts and saves the answers as CSV.

![Review page: twenty enlarged spots with a yellow circle each; three are marked as defective](docs/images/review.jpg)

*One screen of the trial below, with its three real defects marked. Images adapted from [MVTec 3D-AD](https://www.mvtec.com/company/research/datasets/mvtec-3d-ad), CC BY-NC-SA 4.0.*

One person tried it once, on 120 `cable_gland` parts. Nine in ten were good, as they would be on a production line:

| | One part per screen | 20 parts per screen |
|---|---|---|
| Time per part | 1.25 s | 1.16 s |
| Defects overlooked | 0 / 3 | 0 / 9 |
| Good parts marked as defective | 1 / 27 | 5 / 81 |

**Showing 20 at once did not save time.** The level fixed beforehand was twice as fast. At this pace, the 5,000 to 7,000 good parts held out of every 100,000 would take about two hours to check. Most good parts in the trial scored below the review limit, so the ones really held may take longer.

Four of the six good parts marked as defective do have a tiny speck, a frayed thread edge or a mould line. The dataset counts them as good, so reviewers need an agreed list of what is still acceptable.

## How it works

1. Fit the tray surface and keep what rises above it.
2. Check the scan. An empty tray, a second object, a part touching the image border or too many missing points gives UNMEASURABLE.
3. Align the part (ICP) with 48 good parts and keep the 20 closest. For `cable_gland` 47 are used, because one of the chosen scans was unusable. To save time, the fine alignment uses every fourth point; the measurement after it uses all of them.
4. Measure the distance in both directions: part to good part finds extra or deformed material, good part to part finds missing material, ignoring surface that is only hidden from the camera. At each position the closest of the 20 counts.
5. A region above the NG limit makes the part NG; one above the lower review limit makes it REVIEW. The NG limit is exceeded by 1% of the good parts it was set on.
6. For `cable_gland`, a small U-Net sees the colour image together with the shape map, cut to a 256 × 256 pixel tile around the part. If it finds surface damage the part becomes REVIEW. **It can only ask for a person; it can never reject a part or overrule the shape check.**

The network is trained in PyTorch, exported to ONNX and run by OpenCV inside the C++ program. On 91 good parts both gave the same answer for every part.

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

These use `dowel`. The dents with colour come from `scripts/characterize_colour.py --config configs/cable_gland.yaml --frames`, which needs the trained network and takes about 20 minutes. For the second product add `--config configs/cable_gland.yaml`; each script then takes two to four minutes on 8 cores. Results go to `results/<product>/`.

To compare with the Python reference, which takes about 9 minutes for `cable_gland`:

```bash
.venv/bin/python scripts/evaluate_3d.py --engine python
```

```bash
.venv/bin/python scripts/compare_engines.py --product dowel
```

### Train the network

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

After a change to the measurement, `recheck` scores the six networks again without training them, and stops if they got worse. It also writes the two models used for the animation above, where each network only sees defects it was not trained on:

```bash
.venv/bin/python scripts/train_network.py recheck --config configs/cable_gland.yaml
```

```bash
.venv/bin/python scripts/make_demo.py
```

### Inspect one part

`evaluate_3d.py` leaves a model file with the good parts and the limits:

```bash
cpp/build/visionqc inspect --model results/dowel/inspector_cpp/model.yml.gz --log results/log.csv --heatmap-dir results/heatmap datasets/mvtec_3d_ad/dowel/test/bent/xyz/000.tiff
```

A model with a network also needs the colour image, a PNG with the same name:

```bash
cpp/build/visionqc inspect --model results/cable_gland/with_network/model.yml.gz --rgb-dir datasets/mvtec_3d_ad/cable_gland/test/hole/rgb --log results/log.csv --heatmap-dir results/heatmap datasets/mvtec_3d_ad/cable_gland/test/hole/xyz/010.tiff
```

- Exit code: 0 OK, 1 REVIEW, 2 NG, 3 UNMEASURABLE, 4 error. With several files it is the highest one, so 0 always means that every part is OK.
- The CSV log has one line per part: answer, reason, scores, limits, and position and size of each defect.
- `--heatmap-dir` writes the shape map and the marked picture. `--multi` allows several separate parts in one image.
- The program refuses to run without an NG limit, or when a model with a network gets no colour image.

For a new product, collect scans of good parts and set the limits in a new file in `configs/`.

To check the doubtful parts of a run, give it a log of its own and build the review page:

```bash
.venv/bin/python scripts/review_page.py --log results/log.csv --rgb-dir datasets/mvtec_3d_ad/cable_gland/test/hole/rgb --out results/review.html
```

## What is missing before factory use

This prototype judges scans that are already saved as files. These parts would carry over to a real station:

- A bad scan is reported as UNMEASURABLE and a doubtful part as REVIEW, instead of being passed as good.
- It runs on a CPU, without a graphics card, and uses less than 0.5 GB of memory.
- The shape check needs good parts only. Factories usually have few defective ones.
- Every part can leave a line in a CSV log and a marked picture, so a decision can be checked later.

What still has to be done, roughly in this order:

| Missing | Why it matters | First step |
|---|---|---|
| Real scanner and real parts | All scans come from one public dataset. A different scanner or camera has different noise and blind spots, and the network reacts to image quality | Scan about 50 good parts and the known defects of one product, then repeat the measurements above |
| Light that shows dents | Shallow dents pass because they barely change the picture. More training did not solve this | Try a low light from the side on a few dented parts, then measure again |
| More defective parts | 87 defects cannot show a miss rate below 1%. About 300 defects without a single miss would be needed | Collect rejected parts from production, and keep some that the network never sees |
| Repeatability on real parts | So far it is only simulated | Scan 10 parts 10 times each, taking them off the tray in between |
| An agreed defect list | "Good enough" depends on what each miss costs | Agree with quality control on the smallest defect that must be caught, then test exactly that |
| People for the review | About 50 to 70 of every 1,000 good parts would be held, estimated from fewer than 100 parts | Agree on who checks them and what still counts as good, then count again on the first 1,000 real parts |
| Line connection | The program reads files. It has no scanner trigger and no signal to a reject gate | Keep it running as a service, so the model is loaded only once |
| Speed for the station | On the laptop used here, computing alone allows about 270 `cable_gland` per minute with colour, six per frame. Scanning and handling come on top | Get the required time per part first, then measure on the target computer |
| Watching for drift | Tool wear or a moved scanner slowly changes the scores | Check one reference part every shift and plot its score |

With these numbers, the realistic first use is a sampling station or an extra check next to a human inspector. It is not ready to replace an inspector.

## Limitations

- Laboratory data, not factory data. The bad scans, the defects of known size and the frames with several parts are simulated or composed.
- The network knows four kinds of real defects, made by hand for the dataset. Of other kinds, only simulated dents and bumps have been tested, and most of the shallow ones pass.
- The network copes with the poorer images listed above, but those were made by software; a real camera can differ in other ways. The program detects images that are too dark, too bright or the wrong size. It does not detect dead pixels, which make the network hold most good parts.
- The answer of the network is not fully stable near its limit. Moving the image by one pixel changed the answer for 3 of 91 good parts and for 1 of 85 defects, the cut mentioned above.
- `dowel` uses shape only, so scratches and colour defects are missed.
- Each new product needs its own good parts and its own input limits.
- The tray must cover more than half of the measured points.
- Foreign objects lower than 4 mm are not reported, because the tray itself is uneven.
- The reported defect size is an estimate, usually too small for shallow defects.

## Repository

| Folder | Content |
|---|---|
| `cpp/` | The inspector: library, command line program, GoogleTest tests |
| `src/visionqc/` | Python reference, dataset reader, simulated defects, network, metrics |
| `scripts/` | Dataset check, evaluation, characterisation, training, speed, C++ against Python |
| `configs/` | Parameters of each product |
| `tests/` | Python tests, which also run the C++ program |
| `docs/` | Design, experiment notes and explanations, in Vietnamese |

Code comments and program messages are in Vietnamese.

## Licence

The code is under the [MIT licence](LICENSE). It does not cover the dataset, networks trained on it, or the images in `docs/images/`, which allow non-commercial use only; see below.

## Dataset

Paul Bergmann, Xin Jin, David Sattlegger, Carsten Steger: *The MVTec 3D-AD Dataset for Unsupervised 3D Anomaly Detection and Localization*, VISAPP 2022. The dataset and the images in `docs/images/` are licensed under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/).
