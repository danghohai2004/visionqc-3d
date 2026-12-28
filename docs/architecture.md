# Architecture

[Back to the README](../README.md)

How the system is built and why. Solid boxes exist in this repository. Dashed boxes are needed in a factory and are **not built yet**.

## What drives the design

| Need | How the design answers it |
|---|---|
| A bad part must not pass by mistake | OK is given only after a trusted measurement. A bad scan, a missing colour image or an error never becomes OK |
| Few good parts for a person to check | Two limits: the program decides clear cases. A person sees only parts between the limits, or parts on which the network found surface damage |
| Runs on a plain station computer | The inspector is one C++ program: CPU only, up to 0.48 GB of memory. The screen adds a small Python server |
| Published numbers describe the real program | The evaluation scripts call the same C++ program that is installed at a station |
| A new product without new code | Limits, reference parts and network are all in one model file |

## The system in its surroundings

```mermaid
flowchart LR
    scanner["3D scanner and camera"]:::todo
    trigger["Conveyor trigger"]:::todo
    sim["Line simulator<br/>simulate_line.py"]
    vq["<b>VisionQC</b><br/>measures, decides, records"]
    operator(["Operator"])
    engineer(["Quality engineer"])
    gate["Reject gate / PLC"]:::todo
    mes["Factory database / MES"]:::todo

    trigger -.-> scanner -. "scan + colour image" .-> vq
    sim -- "stands in for the scanner" --> vq
    vq -- "doubtful parts, spot circled" --> operator
    operator -- "Good / Defective" --> vq
    engineer -- "good parts, limits, model" --> vq
    vq -. "pass / reject" .-> gate
    vq -. "results" .-> mes

    classDef todo stroke-dasharray: 5 5
```

## The parts

Training happens offline. A station needs the C++ program and one model file. The operator screen also needs Python and this repository, because only the C++ program is packaged so far.

```mermaid
flowchart TB
    subgraph offline["Offline: engineer's computer (Python)"]
        data[("Scans of good<br/>and defective parts")]
        train["train_network.py<br/>products that need colour"]
        evaluate["evaluate_3d.py<br/>products checked by shape only"]
        build["visionqc build-model"]
    end
    model[["model.yml.gz<br/>reference parts, limits, network"]]
    subgraph station["Station: one computer"]
        source["Scan source<br/>file names, one per line"]
        web["station.py<br/>queue, web server on 127.0.0.1"]
        engine["visionqc inspect --stdin<br/>C++ inspector"]
        browser["Browser page<br/>two buttons"]
        log[("log.csv<br/>every measurement")]
        decisions[("decisions.csv<br/>every decision")]
    end

    data --> train -- "ONNX network, limits" --> build
    data --> evaluate -- "limits" --> build
    build --> model --> engine
    source -- "stdin" --> web
    web -- "file name" --> engine
    engine -- "DONE code file" --> web
    engine --> log --> web
    web <-- "HTTP, JSON" --> browser
    web --> decisions
```

`visionqc` has no idea that a screen exists. It can be used alone from the command line, or be driven by another station program.

## Inside the inspector

```mermaid
flowchart TB
    scan["XYZ scan<br/>(+ colour image)"] --> read["Separate parts from the tray<br/><i>geometry</i>"]
    read --> check{"Can the scan<br/>be trusted?"}
    check -- no --> un["UNMEASURABLE"]
    check -- yes --> align["Align with good parts (ICP),<br/>keep the closest 20<br/><i>geometry, inspector</i>"]
    align --> measure["Deviation map in mm<br/><i>inspector</i>"]
    measure --> limit{"Largest<br/>deviation"}
    limit -- "above NG limit" --> ng["NG"]
    limit -- "between the limits" --> review["REVIEW"]
    limit -- "below both" --> net{"Network in the model:<br/>surface damage?<br/><i>surface</i>"}
    net -- yes --> review
    net -- "no, or no network" --> ok["OK"]
```

The network also looks at NG and REVIEW parts, to mark more spots, but it cannot change those answers.

## One frame at the station

```mermaid
sequenceDiagram
    participant S as Scan source
    participant W as station.py
    participant E as visionqc (C++)
    participant O as Operator

    Note over E: model is loaded once
    S->>W: frame001.tiff
    W->>E: frame001.tiff
    E->>E: measure every part
    E->>E: write log.csv
    E-->>W: DONE 1 frame001.tiff
    W->>W: decisions.csv: pass, reject, hold or rescan
    opt some parts are REVIEW
        W->>O: close-up with the spot circled
        O->>W: Good or Defective
        W->>W: decisions.csv: pass or reject, by person
    end
```

Measuring and answering are independent: the line goes on while parts wait for the operator. A part nobody has answered stays on `hold`, also after a restart; it never turns into `pass` by itself.

## Contracts between the parts

| Contract | Form | Rule |
|---|---|---|
| Scan | TIFF, float32 × 3, metres | `(0, 0, 0)` is a point that was not measured |
| Colour image | PNG, same name and size as the scan | Required if the model has a network, refused if not |
| Model | `model.yml.gz` | Everything the program needs for one product; incomplete files are refused |
| Request and answer | One line in, `DONE  <code>  <file>` out | 0 OK, 1 REVIEW, 2 NG, 3 UNMEASURABLE, 4 error |
| `log.csv` | One line per part | Appended and flushed before `DONE` |
| `decisions.csv` | One line per decision, one file per run | Never edited; the last line for a part counts |
| `waiting/` | One file per waiting part, with its pictures | Written before the `hold` line, removed after the answer |

## When something goes wrong

| Failure | What happens |
|---|---|
| Damaged or missing scan | Code 4, recorded as `rescan`; the program goes on |
| Empty tray, touching parts, too many missing points | UNMEASURABLE with a reason, recorded as `rescan` |
| Image too dark or too bright | UNMEASURABLE, `bad_colour_image` |
| Network returns something that is not a probability | Error, never OK |
| The C++ program stops, or gives no answer for one frame within 30 s | It is ended if needed. The screen tells the operator to hold all parts and call support; no further scans are measured |
| The station is switched off or crashes | Parts still waiting are saved with their pictures and are asked first after the restart |
| Operator presses the wrong button | Undo, one step; both decisions stay in the file |
| A website tries to reach the station page | Refused: only this computer, checked by host name and content type |

## Decisions and their price

| Decision | Why | Price |
|---|---|---|
| Compare with good parts instead of only training a detector | Few defective parts exist, and a deviation in mm can be explained | Slower than a single network; a new product needs its own good parts |
| The network may only ask for a person | It learned from few defects, so it must not reject parts on its own | More parts to check by hand |
| Measure in C++; use Python for training, evaluation and the screen | The part that decides is one small program to install; the rest stays quick to change | The shape check exists twice; tests and a comparison script keep both equal |
| Separate processes joined by lines of text | A crash is visible, each side can be tested or replaced alone | Works on one computer only |
| CSV files instead of a database | Nothing to install, readable by anyone | No search across stations, no built-in retention |
| Page served only on `127.0.0.1` | No login needed, nothing open to the network | No remote view |

## Gaps before a factory

Found by checking the code with a real line in mind, most important first:

1. **No automatic restart.** When the inspection fails, the operator is told, but someone has to start the station again. The frame being measured has no decision and must be scanned again.
2. **No part identity.** Parts are known by file name and position in the frame, not by a serial number.
3. **No model version in the log.** The NG limit is logged, but not which model file gave the answer.
4. **No operator identity.** The file says `person`, not who.
5. **Power loss is not tested.** Decisions and waiting parts are forced to disk, `log.csv` is not. Only a killed program was tried, not a power cut.
6. **The operator screen is not packaged.** The `.deb` and the Docker image contain only the C++ program.
7. **No connection** to a scanner, a reject gate or a factory database.

A possible next step for several lines, **not built**:

```mermaid
flowchart LR
    subgraph line1["Station (one per line)"]
        adapter["Scanner adapter"]:::todo
        core["visionqc + station.py"]
        store[("Queue of results<br/>not yet sent")]:::todo
        plc["PLC adapter"]:::todo
    end
    subgraph plant["Plant server"]
        results[("Results by part and model")]:::todo
        registry[("Approved models")]:::todo
        dash["Trends and alarms"]:::todo
    end
    adapter -.-> core -.-> plc
    core -.-> store -. "sent when the network is up" .-> results -.-> dash
    registry -. "signed model file" .-> core

    classDef todo stroke-dasharray: 5 5
```

Each station keeps deciding on its own when the network is down; the server only collects results and hands out models.
