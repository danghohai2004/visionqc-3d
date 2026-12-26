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

## Run it

With Docker. No dataset is needed:

```bash
docker build -t visionqc .
```

```bash
docker run --rm visionqc
```

The second command inspects four made-up parts and answers:

```text
OK  visionqc-demo/good.tiff  0.162672 mm
REVIEW  visionqc-demo/shallow_dent.tiff  near_limit  0.712633 mm
NG  visionqc-demo/deep_dent.tiff  deviation  1.995714 mm
UNMEASURABLE  visionqc-demo/empty_tray.tiff  no_part
```

This shows that the program works, not how accurate it is; for that, see the results above.

For a station with Ubuntu 24.04 there is also a small `.deb` package. Installing it, building from source, inspecting your own parts and training: [usage guide](docs/usage.md).

## Limits

- A prototype. It has not been tried on a real scanner or in a factory.
- One scan sees less than half of the part, so the hidden side is not checked.
- Most shallow dents still pass.

[Detailed results, limits and next steps](docs/results.md) · [Trial log](docs/thu-nghiem.md) (in Vietnamese)

## Licence

Code: [MIT](LICENSE). Images in `docs/images/` and networks trained on the dataset: [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/), non-commercial. Dataset: Bergmann et al., *The MVTec 3D-AD Dataset for Unsupervised 3D Anomaly Detection and Localization*, VISAPP 2022.
