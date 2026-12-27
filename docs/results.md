# Detailed results

[Back to the README](../README.md) · [Tiếng Việt](results.vi.md)

Everything that was measured, including what failed. The log of every trial, in Vietnamese, is in [thu-nghiem.md](thu-nghiem.md).

## Main result and how to read it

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

## `cable_gland`: from unusable to 1 or 2 missed

![Six cable glands: a good one marked OK, bent and cut ones marked NG, a small hole and a worn thread sent to review, and one shallow cut that is missed](images/cable_gland.jpg)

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
| 0.2% dead pixels, white | 91 | 54 | 38 without the repair below, **3** with it |

More training did not help against dead pixels, so the program now repairs them before the network looks: a pixel that differs clearly from all its neighbours but one is replaced by their median. With black dead pixels, all 91 good parts were held without the repair and 4 with it. On the original images nothing changes: the same 3 parts are held and no further real defect is missed. Three or more dead pixels that touch, or a dead row, are not repaired. One cut that is caught on the original image by a small margin is missed on 13 of the 17 changed versions, and one worn thread on 3 of them.

**What did not work.** Three approaches were dropped because they failed limits that had been fixed beforehand: PatchCore (anomalib) on the colour images; a network trained only on simulated damage, which failed both rounds because its result changed too much from one training run to the next; and an exact projection from 3D points to pixels in place of the simpler affine one. The exact projection cut the misses of the shape check on `cable_gland` from 34 to 28, but it missed one more `dowel` defect, made `cable_gland` fail the test with several parts in one frame, and changed nothing once colour is used. The full record, in Vietnamese, is in the [trial log](thu-nghiem.md).

## `dowel`

![Five wall plugs: a good one marked OK, three defects marked NG, and a small contamination sent to review](images/dowel.jpg)

Of the 104 defects, 95 are NG, 6 go to review and 3 are missed: one bent part and two with a little dirt. Catching those three would mean holding 30% of the good parts.

## Smallest detectable defect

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

## What one view misses

The scanner looks from one side. It never sees the underside, and it sees the sides of a round part at a steep angle. On good parts, one scan has points on **48%** of the outer surface of `dowel` and **42%** of `cable_gland` (96 and 75 training scans).

Having points on a spot does not mean a defect there is caught. To measure that, a chip 2 mm deep was cut into good parts at a known angle around the long axis, where 0° faces the camera. The scan was then computed again, so that hidden surfaces stay hidden, and the delivered program judged it: shape and colour for `cable_gland`, shape for `dowel`. Share that does not get OK, 48 parts per angle range (47 in one), all of which pass without the chip:

| Chip | 0–30° | 30–40° | 40–50° | 50–60° | 60–70° | 70–80° | 80–90° |
|---|---|---|---|---|---|---|---|
| `cable_gland`, 3 mm | 100% | 85% | 85% | 73% | 29% | 0% | 0% |
| `cable_gland`, 5 mm | 100% | 94% | 100% | 92% | 75% | 33% | 4% |
| `dowel`, 3 mm | 100% | 100% | 100% | 100% | 85% | 85% | 60% |
| `dowel`, 5 mm | 100% | 100% | 100% | 100% | 100% | 100% | 85% |

If a chip can sit anywhere around the body and the part is turned evenly between the views:

| Chip | 1 view | 2 views | 3 views | 4 views |
|---|---|---|---|---|
| `cable_gland`, 3 mm | 32% | 64% | **91%** | 95% |
| `cable_gland`, 5 mm | 39% | 78% | **98%** | 99% |
| `dowel`, 3 mm | 46% | 92% | **100%** | 100% |
| `dowel`, 5 mm | 49% | 98% | **100%** | 100% |

![Rings showing the cross-section of each part with one, two and three cameras around it. With one or two cameras the sides stay pale, which means chips there are missed; with three the ring is dark almost all the way round](images/views.png)

- **Two views leave the sides open. Three nearly close them**, and a fourth adds little.
- **Three views do not meet the level fixed beforehand for 3 mm chips on `cable_gland`.** That level asks for 95% of the surface to lie at angles where at least 90% of the front catch rate remains, even if one turn is off by 15°. Three views meet it for `dowel` and for 5 mm chips on `cable_gland`; 3 mm chips there would take six.
- **The 1 / 87 above is mostly about the front.** Of the 65 real `cable_gland` defects that could be measured and are not bends, 58 lie within 45° of the camera direction and only 3 between 45° and 90°. The other 4 are on the inside or at an end.
- **The two ends are not included.** None of 128 scans saw both ends at less than 75°. Turning the part around its long axis does not change that, so the ends need their own cameras.
- **More views mean more review.** If every view holds as many good parts as now, three views would hold about 140 to 200 of every 1,000 instead of 50 to 70.

These chips are simulated. The network was trained on simulated damage too, so the `cable_gland` figures may be slightly too good. The dataset does not say which scans show the same part, so no real part could be checked from several sides. 

## Bad scans and repeatability

- Empty tray, foreign object, 40% of points lost, part out of view (simulated): UNMEASURABLE in all 136 `dowel` and 92 `cable_gland` trials.
- Good parts wrongly reported as UNMEASURABLE: 0 of 300 for `dowel`. For `cable_gland`, 5 of 199 training and validation parts and 0 of 21 test parts.
- Same part turned, tilted and measured again with added noise (simulated): the score varies by 0.012 to 0.025 mm (standard deviation). None of the 40 cases changed its answer.

## Speed

Laptop with a Ryzen 7 5800H, no graphics card, including reading the files but not loading the model. Median:

| | One part, all cores | Six parts in one frame, all cores | Six parts, one core |
|---|---|---|---|
| `dowel` | 0.08 s | 0.52 s | 1.9 s |
| `cable_gland`, shape | 0.15 s | 0.93 s | 4.3 s |
| `cable_gland`, shape and colour | 0.21 s | **1.3–1.4 s** | 5.9 s |

Loading the model takes another 0.5 s (`dowel`) to 2.4 s (`cable_gland` with colour), so at a station the program [keeps running](usage.md#running-all-the-time-at-a-station) and loads it only once. It uses up to 0.48 GB of memory, with six parts in the frame.

A Python reference of the shape check gives the same score as the C++ program, within 0.0001 mm, on all 711 scans compared, and refuses the same scans. The review limit exists only in the C++ program.

## Several parts in one frame

`--multi` gives each separate part its own answer. This was tested on frames composed from single scans, not on a real conveyor:

- `cable_gland` with colour, tested with the current version: every part was found, and 3 of 176 answers differed from the same part photographed alone. All three were good parts: one went from REVIEW to OK, one from OK to REVIEW and one from OK to NG.
- The shape check was tested on earlier, slower versions. For `cable_gland` it passed: no answer changed because of a neighbour.
- `dowel` **did not pass**: scores moved by up to 0.027 mm for 95% of the parts, and the limit was 0.02 mm. One of 170 answers changed without being close to the limit. Treat it as not yet validated.
- Two parts that touch were never passed as OK.

## Checking the doubtful parts

There are two ways: at once, on a screen at the station, or afterwards, many at a time.

**At once.** `scripts/station.py` shows each doubtful part as soon as the program has measured it, together with its place in the frame. The operator presses Good or Defective.

![Station screen: a damaged thread enlarged and circled, two buttons, the place of the part in the frame, and the latest frame with its answers](images/station.jpg)

- A doubtful part waits until somebody answers. It never passes by itself, and neither does a scan that could not be measured.
- The strongest circle lay on the real defect in all 84 defective `cable_gland` parts that got a yellow circle. Weaker circles next to a sure one were wrong more often, so they are no longer shown.
- Every decision is written to a file at once. Nothing reads that file yet: the reject gate is not connected.
- The conveyor is simulated with composed frames of real scans. In one run of 120 parts all 13 defective parts were stopped, 9 by the machine and 4 for the operator. Five good parts were held as well, which are two different parts used several times. This shows that the screen works; it is no new measurement of accuracy, because the parts come from the test images above.

**Afterwards.** `scripts/review_page.py` turns the log and the colour images into one HTML file that works offline. It enlarges and circles each doubtful spot. The reviewer taps only the defective parts and saves the answers as CSV.

![Review page: twenty enlarged spots with a yellow circle each; three are marked as defective](images/review.jpg)

*One screen of the trial below, with its three real defects marked. Images adapted from [MVTec 3D-AD](https://www.mvtec.com/company/research/datasets/mvtec-3d-ad), CC BY-NC-SA 4.0.*

One person tried it once, on 120 `cable_gland` parts. Nine in ten were good, as they would be on a production line:

| | One part per screen | 20 parts per screen |
|---|---|---|
| Time per part | 1.25 s | 1.16 s |
| Defects overlooked | 0 / 3 | 0 / 9 |
| Good parts marked as defective | 1 / 27 | 5 / 81 |

**Showing 20 at once did not save time.** The level fixed beforehand was twice as fast. At this pace, the 5,000 to 7,000 good parts held out of every 100,000 would take about two hours to check. Most good parts in the trial scored below the review limit, so the ones really held may take longer.

Four of the six good parts marked as defective do have a tiny speck, a frayed thread edge or a mould line. The dataset counts them as good, so reviewers need an agreed list of what is still acceptable.

## Limitations

- One view sees less than half of the outer surface; see [what one view misses](#what-one-view-misses).
- Laboratory data, not factory data. The bad scans, the defects of known size and the frames with several parts are simulated or composed.
- The network knows four kinds of real defects, made by hand for the dataset. Of other kinds, only simulated dents and bumps have been tested, and most of the shallow ones pass.
- The network copes with the poorer images listed above, but those were made by software; a real camera can differ in other ways. The program detects images that are too dark, too bright or the wrong size, and repairs single dead pixels, but not larger dead spots or a dead row.
- The answer of the network is not fully stable near its limit. Moving the image by one pixel changed the answer for 3 of 91 good parts and for 1 of 85 defects, the cut mentioned above.
- `dowel` uses shape only, so scratches and colour defects are missed.
- Each new product needs its own good parts and its own input limits.
- The tray must cover more than half of the measured points.
- Foreign objects lower than 4 mm are not reported, because the tray itself is uneven.
- The reported defect size is an estimate, usually too small for shallow defects.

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
| Scanner trigger and a signal to a reject gate | The program can already [run all the time](usage.md#running-all-the-time-at-a-station) and answer each scan at once; connect both signals to it |
| Speed for the station. Computing alone allows about 270 `cable_gland` per minute, six per frame | Get the required time per part, then measure on the target computer |
| Watching for drift from tool wear or a moved scanner | Check one reference part every shift and plot its score |

The realistic first use is a sampling station or an extra check next to a human inspector. It is not ready to replace an inspector.

## How it works

1. Fit the tray surface and keep what rises above it.
2. Check the scan. An empty tray, a second object, a part touching the image border or too many missing points gives UNMEASURABLE.
3. Align the part (ICP) with 48 good parts (47 for `cable_gland`) and keep the 20 closest.
4. Measure the distance in both directions: part to good part finds extra or deformed material, good part to part finds missing material. Surface that is only hidden from the camera is ignored.
5. A region above the NG limit makes the part NG; one above the lower review limit makes it REVIEW. Both limits come from good parts only.
6. For `cable_gland`, a small U-Net sees the colour image together with the shape map. If it finds surface damage the part becomes REVIEW. **It can only ask for a person; it can never reject a part or overrule the shape check.**

The network is trained in PyTorch, exported to ONNX and run by OpenCV inside the C++ program. Python is used offline to choose limits, simulate defects, train and evaluate. A separate Python version of the shape check gives the same scores as the C++ program, within 0.0001 mm on 711 scans.
