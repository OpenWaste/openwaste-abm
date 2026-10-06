# OpenWaste research v2

This version replaces fixed sorting probabilities and timer-based agent conversion with explicit TPB traits and rule knowledge. It retains the existing one-day visit schedule, GIS, direct ipyleaflet map, and fixed-height simulation card. It is a mechanism prototype, not a calibrated campus prediction.

## Parameters and interpretation

`research_config.json` holds provisional distributions, intervention and influence rates, item masses/densities/frequencies, and illustrative material/destination carbon factors. Pass `research_config_file=` to `GeoSIR` to use a separate scenario configuration. The Concordia/Quebec survey distributions and detailed local audit profiles have **not** been supplied or fitted.

The seven user-specified knowledge weights are 23, 20, 22, 7, 10, 10 and 8 percent. Knowledge is their sum over known rules. These weights are not generation probabilities. Item-specific exceptions take precedence over general packaging knowledge. Clean paper accepts either recycling stream. Unknown rules can cause guesses or learned misconceptions.

Current equations, all provisional:

- Confidence = weighted knowledge / 100.
- Time control = min(1, minutes until scheduled departure / maximum wait).
- PBC = 0.55 × confidence + 0.45 × time control.
- Intention = 0.45 × attitude + 0.25 × stream norm + 0.30 × PBC.
- A single Bernoulli draw per item decides sorting effort. A knowledgeable but unmotivated person may use trash.
- Willingness to wait = maximum wait × intention × PBC, bounded by departure. Agents retain waste and can take a connected detour to an appropriate available station; after their deadline, trash is a fallback. They retain waste if no fitting trash bin exists. Carried waste at departure remains in the accounting.

Bin availability is an operational constraint on action and detours. PBC is a subjective proxy; it is not a validated measurement scale. The four colored person labels are derived summaries, not drivers of correctness. Legacy constructor arguments for sorter fractions, dropout, exposure and intention remain for compatibility but no longer determine decisions; configure continuous traits instead. Legacy four-stream waste profile and item-mass arguments are superseded by `item_profile` in the research configuration.

## Waste and movement

Default speed is a configurable 1.3 m/s (78 m per minute), an assumption awaiting local calibration. Route traversal shares a per-minute movement budget across arrival, detours, outings and departure. Stations are checked at short intervals along each edge, rather than only at minute endpoints. Geographic proximity remains a planar approximation without indoor walls or floor barriers.

Half the hourly waste budget is allocated to stochastic item selection during campus presence; the other half is allocated to coffee and meal outings. A pending background item waits for enough accumulated mass. Outings occur at one-third and two-thirds of the existing campus visit and generate bundles on arrival. Item masses are discrete, so small residual budgets remain ungenerated. The rate is a budget, not a promise of exact generated mass.

**Food and coffee locations are connected graph-node proxies**, since mapped venues are not currently provided. Outing duration, waste composition, masses, densities, generation timing and waiting thresholds are provisional. There is no new course-schedule analysis. Three-person travel groups share the existing visit schedule; outing destinations may subsequently differ. Additional random social ties are seeded independently of spatial distance.

## Education and observation

- Smart feedback has a 33% adoption probability for an unknown rule at a deposit attempt. Successful adoption corrects the intended stream and persists as knowledge. Agents may retain the item if the correct bin is unavailable. A failed trial is not retried every substep in the same station encounter.
- Screens have a 25% learning probability for motivated agents missing the current rule. One trial per station encounter prevents unlimited learning while stationary. The configured `screen_rules` list selects messages and order; `message_minutes` sets timing. Poster/video alternation is a modeled content state, not a media player. Each station also supports a custom `screen_rules` list through Python.
- Each station has an educator agent, activated by its ambassador toggle and a shared shift. Targeted hours default to 11:00–14:00; random shifts have the same 180-minute duration. Each active station represents one staffing slot. Provisional teaching probability is 60%; encounter-based norm reinforcement is 0.1.
- Local observers respond to disposal events and visible effort. Social ties double norm influence. Unknown rules can acquire a misconception from an observed stream; known rules resist this. A tied knowledgeable actor may share the correct rule, with a small attitude adjustment. Observers are not given ground-truth correctness. Observation uses other agents' positions when that minute's events are processed, an approximation at the one-minute resolution.
- Learning persists within the day. Multi-day persistence, forgetting, and longer-term attitude dynamics remain outside this version.

## Bins, cleaning and carbon

Stations support live compost, smart feedback, screen and ambassador toggles. Global controls take effect on reset. Full bins reject items; insufficient remaining volume also rejects an oversized item. No overflow or litter is silently created. Full-bin minutes count bins at their capacity, not every rejection from insufficient remaining space.

Cleaning agents reserve one bin at a time, prioritize fractional fill, account for graph travel and service time, and wait the configured minimum interval between completed services. Collected items move to a permanent ledger. Cleaners currently service throughout the simulated day; cleaners use station attachment nodes as location proxies.

Conservation checks:

```
generated mass = disposed mass + carried mass
disposed mass = current bin contents + collected mass
```

Carbon is an illustrative destination-factor calculation for disposed mass only. Correctly diverted materials use their configured treatment factor; contamination conservatively uses landfill. Avoided emissions compare that same disposed mass with landfill. Factors are placeholders without a validated life-cycle boundary, not published Quebec factors. Bin contamination does not automatically count as diversion; downstream batch rejection, transport and cleaning emissions are not modeled.

## Verification and experiments

```bash
.venv/bin/python -m unittest -q
.venv/bin/python run_research_scenarios.py --seeds 3 --population 20
solara run app.py --host 127.0.0.1 --port 8766 --production
```

The experiment runner saves six scenarios × three seeds × one day to `research_results/scenarios.csv`, checking mass conservation in every run. Same-seed repeats of the same scenario are reproducible. Interventions consume random draws, so equal seeds across different scenarios do not guarantee identical exogenous trajectories. These small experiments demonstrate mechanisms and do not establish intervention effectiveness or rank interventions reliably.

Tests cover knowledge weights, paper alternatives, packaging exceptions, waiting, unmotivated disposal, disabled/full bins, smart probability boundaries, screen eligibility and encounter limits, misinformation, route encounters, walking distance limits, reproducibility, equal ambassador duration, cleaning cadence, and waste conservation. The initial pre-v2 tests failed on obsolete station IDs; v2 uses controlled fixtures instead.

The local browser check verified dashboard rendering, map markers, global intervention reset, and stepping. Development hot reload raised a NumPy extension re-import error after edits; a clean start with `--production` avoids that reload path. Restart the server after code changes in this mode.

### Bounded campus acquaintances

Social ties now use a sampled target degree rather than an 8% probability for
all pairs. Provisional targets are 10–30 for students, staff and faculty, and
0–5 for visitors. These refer only to acquaintances among simulated campus
users, not a person's entire social network. There is no evidence here for
ranking the three regular roles, so they share a range. Visitor configuration
is reserved for future use; the current population generator still samples
only student/staff/faculty roles.

At each entrance, arrivals are ordered by time (ID breaks ties). Each person
has a 50% chance of connecting to each of the two preceding arrivals if within
10 minutes, subject to both people's target degrees. Remaining degree slots
are randomly paired over eight passes. Self-links and duplicate links are
rejected. Realized degrees can fall below targets, particularly in small
populations; targets are capped at population minus one. No degree can exceed
its target. Independent schedules and roles are preserved rather than copying
the first member's schedule to creation-order groups. Ties remain undirected
and fixed; disposal observation and learning rules are unchanged.

The ranges are modeling assumptions, not measured role-specific estimates.
Background: https://pmc.ncbi.nlm.nih.gov/articles/PMC3385686/ distinguishes
layers of personal relationships and broader acquaintances; its whole-network
sizes should not be treated as counts of contacts present in one campus model.
https://pmc.ncbi.nlm.nih.gov/articles/PMC7031228/ studies early contact
opportunities and university friendship formation; it motivates testing an
arrival preference, not the particular window or probability chosen here.

All settings are in research_config.json. Legacy social_edge_probability and
group_size are no longer used. Changing network generation also changes random
number consumption, so trajectories from earlier seeds are not directly
identical. Previous population benchmark files describe the old network.
