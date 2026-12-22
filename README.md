# Paddle Shifter End-of-Line Tester

[![CI](https://github.com/chahineelleuch/paddle-shifter-eol-tester/actions/workflows/ci.yml/badge.svg)](https://github.com/chahineelleuch/paddle-shifter-eol-tester/actions/workflows/ci.yml)
[![License MIT](https://img.shields.io/badge/license-MIT-lightgrey.svg)](LICENSE)

[Version française](README.fr.md)

A simulated test station for steering-wheel gear paddles. It presses each paddle, measures the
resistance of the contact, and decides PASS or FAIL. The project looks at one question: **can we trust that
decision?**

> **Everything here is simulated.** No hardware was built. The paddle, the operator, the press and the
> communication bus (CAN) are Python models, and the limits are project assumptions, not Valeo data.

## 1. The problem

Before a paddle module leaves the factory, it goes through a last check, called the end-of-line (EOL) test.
An operator plugs it in, presses UP, presses DOWN, and a screen shows PASS or FAIL.

Under each paddle, a carbon pill closes a contact on a circuit board, like in a TV remote. A good contact has a
low resistance. But this resistance also depends on **how hard you press**:

![Contact resistance versus press force](docs/img/01_resistance_vs_force.png)

Each curve is one part. USL is the upper limit, 150 Ω.

A bad part pressed hard can look like a good one. With a hand press, nobody controls the force, so the station
ends up measuring the operator as much as the part.

The idea comes from my 2026 internship at **Valeo** (Tunisia), where I saw paddles pressed by hand at the final
test. I do not know which criterion the real station uses. Contact resistance is the one I chose to study here.

## 2. The solution

```mermaid
flowchart LR
    A["Press<br/>controlled force"] --> B["Measure<br/>contact resistance"]
    B --> C["Decide<br/>limit with a margin"]
    C --> D["Record<br/>database + label"]
    E["Daily check<br/>known good and bad parts"] --> A
```

1. **Control the force.** A simulated actuator (a small machine that presses in place of the hand) presses at
   0.98 N, the weight of 100 g, with a spread of only 0.02 N.
2. **Keep a margin.** The limit is 150 Ω, but the station only accepts up to 146.4 Ω. The 3.6 Ω margin (guard
   band) covers the measurement uncertainty.
3. **Check the station every day.** It must accept a known good part and reject a known bad one, otherwise it
   refuses to test.

## 3. Results

Simulated batch of poor quality, in which 5.8 % of the parts are bad:

| | Hand press, no margin | Actuator + margin |
|---|:---:|:---:|
| Bad parts accepted | 71 % | **0.09 %** |
| Good parts rejected | 2.4 % | **1.4 %** |

In a separate study (10 parts, 3 operators, 3 tries each), the spread of the measurement uses 74 % of the tolerance
with a hand press and **2.6 %** with the actuator. The usual target is below 10 %. This study is called Gage R&R
(repeatability and reproducibility).

![Measured versus true resistance, hand press and actuator](docs/img/05_decision_scatter.png)

Each dot is a part. On the left (hand press) the measured value is far from the true one. On the right (actuator)
it follows it.
Both graphs use the margin. Dots to the right of the dashed line are bad parts; those below the dotted line are
accepted.

The margin alone is not enough: with a hand press and the same margin, 69 % of the bad parts still pass. The force
has to be controlled first.

## 4. How it works

```mermaid
flowchart LR
    H["Operator or actuator<br/>(simulated)"] -->|force| P["Paddle module<br/>(simulated)"]
    P <-->|"virtual CAN bus"| S["Test station"]
    S --> DB[("SQLite database")]
    S --> L["DataMatrix label<br/>if PASS"]
```

A DataMatrix is a small square barcode. SQLite is a database stored in one file.

The paddle module measures its own contact and sends the value over CAN, the communication bus used in cars. The
station reads it with UDS, the standard diagnostic protocol.

| Folder | Content |
|---|---|
| [`src/eol_twin/core/`](src/eol_twin/core/) | Contact model, measurement errors, PASS/FAIL rule, statistics |
| [`src/eol_twin/dut/`](src/eol_twin/dut/) | Simulated paddle module (DUT: device under test) |
| [`src/eol_twin/station/`](src/eol_twin/station/) | Test sequence, database, label |
| [`recipes/`](recipes/) | Limits and timings of the test |
| [`studies/`](studies/) | Demo and script that produces the figures and results |
| [`tests/`](tests/) | 81 automatic tests |
| [`docs/`](docs/) | Detailed documentation, in French |

## 5. Run it

You need Python 3.10 or newer, and Git.

```powershell
git clone https://github.com/chahineelleuch/paddle-shifter-eol-tester.git
cd paddle-shifter-eol-tester
python -m venv .venv
.venv\Scripts\Activate.ps1          # Linux / macOS: source .venv/bin/activate
pip install -e ".[dev]"

python studies/demo_station.py      # tests one good part and one bad part
python studies/run_all.py           # recomputes all figures and results
python -m pytest -q                 # runs the tests
```

## 6. Limits

- The numbers depend on assumed values: the 150 Ω limit, how hard operators press, and how the pill reacts to
  force. They show that the method works, not how a real station would perform.
- One check fails: the measurement error should be the same for small and large resistances, and it is not. It stays
  below 1 Ω on the simulated module, less than the margin.
- If the actuator slowly starts pressing 5 to 14 % too hard, the daily check does not see it. Following the known
  good part day after day on a chart should show it. This was only simulated for a force that decreases, and it is
  not connected to the station yet.
- Next step: measure real carbon pills on a small force bench, then run the studies again.

## Documentation (in French)

[Requirements](docs/01_cahier_des_charges.md) ·
[Architecture](docs/02_architecture.md) ·
[Measurement uncertainty](docs/03_modele_mesure_incertitude.md) ·
[Measurement system analysis](docs/04_validation_msa.md) ·
[Failure analysis (FMEA)](docs/05_amdec_poste.md) ·
[Tests](docs/06_tests_tracabilite.md) ·
[Industrial quality](docs/07_qualite_industrielle.md)

## Author

**Chahine Elleuch**, Instrumentation & Industrial Maintenance student at INSAT
(National Institute of Applied Science and Technology, Tunis).
Personal project. License: [MIT](LICENSE).
