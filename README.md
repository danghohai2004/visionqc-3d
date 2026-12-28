# VisionQC 3D

Finds defects on manufactured parts from a 3D scan and a colour image. Clear cases are decided by the program; doubtful parts go to a person, with the suspicious spot already marked.

[Tiếng Việt](README.vi.md)

![Animation: six parts slide into view, then each one gets its answer, a ring where the defect is, and what is really wrong with it](docs/images/demo.gif)

*Frames composed from single scans. Images adapted from [MVTec 3D-AD](https://www.mvtec.com/company/research/datasets/mvtec-3d-ad), CC BY-NC-SA 4.0.*

## Results

| Product | Defects missed | Good parts rejected | Six parts in one frame |
|---|---|---|---|
| Wall plug (`dowel`), 3D only | **3 / 104** | 0 / 26 | 0.52 s |
| Cable gland (`cable_gland`), 3D and colour | **1 / 87** * | 0 / 21 | 1.3–1.4 s |

Public benchmark images, on a laptop CPU without a graphics card. A few good parts are sent to a person: 1 / 26 and up to 2 / 21.

\* Cross-checked: each network was scored only on defects it had not seen. Slightly poorer images can raise this to 2.

## Highlights

- **Runs in C++ on a plain CPU.** Several parts per frame, and it can keep running at a station.
- **3D and colour together.** 3D alone misses 34 of the 87 cable gland defects, mostly small holes and worn threads.
- **A live screen for the operator.** A doubtful part appears at once, enlarged and circled, with two buttons: Good or Defective ([picture](docs/results.md#checking-the-doubtful-parts)).
- **Honest testing.** Pass levels were written down before measuring, and [failed trials](docs/results.md#cable_gland-from-unusable-to-1-or-2-missed) are published too.

**Built with:** C++17, OpenCV, Eigen, FLANN, OpenMP, Python, PyTorch, ONNX, GoogleTest, GitHub Actions.

## How it works

1. Separate the part from the tray and refuse scans that cannot be trusted.
2. Align it with good parts and measure the difference in mm.
3. Let a small U-Net look at the colour image for surface damage.
4. Answer OK, REVIEW (a person looks), NG or UNMEASURABLE.

[Architecture](docs/architecture.md): diagrams, contracts, failure handling, decisions and gaps.

## The simulated line

![Video of the simulated conveyor: parts pass under the scanner, are labelled and sorted, and a doubtful part waits for the operator's answer](docs/images/conveyor.webp)

A small simulator plays the conveyor. Every few seconds it turns six real scans at random and composes them into one frame; about one part in ten is defective, and the inspector is not told which. Good parts pass, defective ones are rejected, doubtful ones wait for the operator.

**Real:** the scans, the answers, the buttons and the decision log. **Only drawn:** the belt and its speed, the scanner, grippers and bins. It shows the whole station at work, not its accuracy or speed in a factory. In the video a script presses the buttons.

## Try it

**Just looking?** The two animations above show it at work; there is nothing to install.

**Testing it yourself**, on Ubuntu 24.04, with the wall plug:

1. [Build the program](docs/usage.md#ubuntu-2404-package) and [install the Python packages](docs/usage.md#building-from-source-and-python).
2. [Download the images](docs/usage.md#dataset) (0.9 GB unpacked).
3. Measure all the test images. This prints the results and writes the model:

   ```bash
   .venv/bin/python scripts/evaluate_3d.py
   ```

4. Start the line and press the buttons:

   ```bash
   .venv/bin/python scripts/simulate_line.py --config config.yaml --half none | .venv/bin/python scripts/station.py --conveyor --multi --model results/dowel/inspector_cpp/model.yml.gz --rgb-dir results/line
   ```

The cable gland in the video also needs its network [trained](docs/usage.md#train-the-network) first. For a station there are a `.deb` package and a [Docker image](docs/usage.md#install), which check themselves without any images.

## Limits

- A prototype. It has not been tried on a real scanner or in a factory.
- One scan sees less than half of the part, so the hidden side is not checked.
- Most shallow dents still pass.

[Detailed results, limits and next steps](docs/results.md) · [Trial log](docs/thu-nghiem.md) (in Vietnamese)

## Licence

Code: [MIT](LICENSE). Images in `docs/images/` and networks trained on the dataset: [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/), non-commercial. Dataset: Bergmann et al., *The MVTec 3D-AD Dataset for Unsupervised 3D Anomaly Detection and Localization*, VISAPP 2022.
