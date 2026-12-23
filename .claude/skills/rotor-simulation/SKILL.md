---
name: rotor-simulation
description: Use when a TRDSP check needs a simulated rotor signal with an exactly known answer (run-up or coast-down through a critical speed, 1X amplitude and phase, Campbell diagram, critical speeds, unbalance), or before using ROSS (ross-rotordynamics) run_crack, run_rubbing or run_misalignment signals as a reference for a diagnosis rule.
---

# Rotor simulation with ROSS

ROSS is a finite element rotor model that is independent of our code, so its healthy-rotor answers can check our
order and phase results. Measured, published signals still come first (`.claude/napkin.md`); this is for what no open
recording offers, such as a run-up with an exactly known phase. Its fault models are not a reference: see below.

## Install

About 1 GB and Python >= 3.13: use a separate environment, never a dependency in `pyproject.toml`.

```bash
python3.13 -m venv /path/outside/the/repo/ross_env
/path/outside/the/repo/ross_env/bin/pip install ross-rotordynamics==3.2.0
/path/outside/the/repo/ross_env/bin/python -c "import ross, pathlib; print(pathlib.Path(ross.__file__).parent / 'agent_skills/ross')"
```

The last line prints the folder of the recipes that ship with ROSS (Apache-2.0) and always match the installed version.
Read `gotchas.md` there first, then only the recipe you need: `building_rotors.md`, `critical_speed.md`,
`campbell_diagram.md`, `unbalance_response.md`, `time_response.md`, `faults.md`.

## Example: a run-up with a known 1X amplitude

Run in the ROSS environment (about 30 s):

```python
import numpy as np
import ross as rs

rotor = rs.rotor_example_with_damping()  # critical speeds near 29 and 30 Hz
NODE, UNBALANCE, PROBE = 12, 5e-4, 14  # disk node, kg m, measured node
t = np.arange(0, 60, 2e-4)  # s
hz = 5 + t  # 1 Hz/s
omega = 2 * np.pi * hz  # ROSS wants rad/s
force = rotor.unbalance_force_over_time([NODE], [UNBALANCE], [0.0], omega, t)
run = rotor.run_time_response(omega, force.T, t, method="newmark", model_reduction={"num_modes": 12})
dof = rotor.number_dof * PROBE  # +0 is x, +1 is y
grid = 2 * np.pi * np.arange(8, 62, 0.5)
steady = rotor.run_unbalance_response(NODE, UNBALANCE, 0.0, grid).forced_resp[dof]  # complex, m
np.savez("runup.npz", t=t, rpm=60 * hz, x=run.yout[:, dof], ref_rpm=60 * grid / (2 * np.pi), ref=np.abs(steady))
```

Then in our environment, from the repository root:

```python
import numpy as np
import rotating_machinery_core as rm

d = np.load("runup.npz")
m = rm.compute_rpm_order_map(d["x"], d["t"], d["rpm"], amplitude_mode="peak", samples_per_rev=64)
trace = rm.extract_order_traces(m["order"], m["rpm"], m["map"], [1.0], method="peak_in_band", amplitude_mode="peak")[1.0]
rpm = trace["rpm"]
error = trace["amplitude"] / np.interp(rpm, d["ref_rpm"], d["ref"]) - 1
valid = (rpm > 540) & (rpm < 3600) & (np.abs(rpm / 1764 - 1) > 0.15)  # the steady answer does not hold at resonance
print(f"largest 1X error {100 * np.abs(error[valid]).max():.2f} %")  # 0.89 with ROSS 3.2.0
```

The same run-up at 3 Hz/s gives 5.2 % at 650 rpm. That is our map, not ROSS: 16 revolutions per segment span too much
speed there, and an exact 1X signal gives the same error. Ramp slowly, or lower `revs_per_segment`.

## Fault models: what was measured (ROSS 3.2.0; `ross/faults` is identical at commit 94f7a1e)

| Call | Result | Use |
|---|---|---|
| `run_crack`, "Mayes" / "Gasch" | The same open crack (40 % depth) adds 57 % / 51 % static sag with a 30 mm element, 0.18 % with 10 mm, 0.00 % with 3.3 mm. The answer comes from the mesh, not from the crack | Not for amplitudes, thresholds or crack depth |
| `run_crack`, "Flex Open" | A 10 % or 20 % crack makes the shaft stiffer (sag -8 % / -7 %) with a 30 mm element | No |
| `run_crack`, "Flex Breathing" | The stiffness is the same for both signs of the bending moment: the crack never closes | No |
| `run_rubbing` | Friction does not follow the contact point: purely radial at whirl angles 0, 90, 180 and 270 degrees, opposite tangential sign at 30 and 210. With Coulomb friction at the contact point the same case (0.05 mm gap, friction 0.3, 1200 rpm) grows to 1.76 mm (1.75 mm at half the step); ROSS stays at 0.058 mm | No |
| `run_misalignment` | Parallel gives 2X, angular gives 3X: these orders are written into the force formula | Only to check that a displayed 2X or 3X is read correctly |

A rule tuned on these signals learns the model's error. Take crack, rub and misalignment evidence from measured sets.
Repeat these checks before trusting a newer ROSS: same crack on two meshes, and the friction force at whirl angle
`phi` and `phi + 180` degrees (it must turn with the contact point).

## Rules for a simulated reference

- Write the pass criterion before looking at the result.
- The expected value comes from ROSS, a formula or a paper, never from a run of the code under test.
- Cover a range of speeds, not one point. Halve the time step once and show that the answer stays.
- Do not copy the 1 ms step of `faults.md`: at its 500 rad/s that is 13 samples per revolution. The runs above used 500.
- Name the ROSS version next to every number, and call the signal simulated in the test and in the report.
