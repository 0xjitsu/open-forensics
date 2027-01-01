# Let's play detective!

Scientists write papers with numbers from experiments. Sometimes a number looks strange, and it's worth a closer look. These games let you find strange numbers and see how papers change over time.

**A strange number is only a flag to check.** It doesn't prove that anyone did something wrong.

## Get ready

You need Python 3 and Git. Open a terminal and copy these commands:

```bash
git clone https://github.com/0xjitsu/open-forensics.git
cd open-forensics
python3 -m pip install -r requirements-lock.txt
```

The three games below work right after that. Each one takes just a few seconds.

## The three games

```text
1. Catch the faker                  2. Shake the bubble              3. Papers getting old
   faker  --> sneaky numbers           data   --> shake, shake          paper --> older
   detective --> tries to catch them   bubble --> sometimes flashes     retracted paper --> still mentioned
   both learn and go again
```

### 1. Catch the faker: the evolving-virus race

One team makes up fake numbers. We call that player a **forger**. The other team, the **detectives**, tries to spot the fakes. The forger changes a little every round, like a virus changing so it can hide. The detectives learn too. This race is called **coevolution**.

### 2. The bubble that flashes

In real life, sound can squeeze a tiny bubble underwater until it collapses and flashes with light. That's called **sonoluminescence**. Here we squeeze a set of numbers instead: we hide some numbers, round others, and wiggle the rest a tiny bit. If the result suddenly changes, the bubble "flashes". A flash means: take a closer look. No flash doesn't mean the data must be real.

### 3. Papers getting old and zombie citations

Scientists can repeat an experiment to see if they get the same answer. Some ideas hold up, and some don't. Sometimes a journal takes back a paper because it has a serious problem. That's a **retraction**. Other papers may keep mentioning it afterward. Mentioning another paper is called a **citation**, and these leftover mentions are **zombie citations**.

## Try this

**1. Watch the fakers and detectives race**

```bash
python3 -m v2.play race
```

You'll see five rounds. Each round shows how well the detectives told fake numbers from ordinary practice numbers, and which kind of faker was most common. With the default settings, the detective score goes from 0.85 in round 1 to 0.50 in round 5. A score of 1 is perfect, and 0.50 is no better than guessing. Add `--seed 7` to play a different race.

**2. Squeeze three bubbles**

```bash
python3 -m v2.play bubble
```

You'll see three bars. The ordinary example scores 0.13. A fragile fake scores 0.59, and an overly smooth fake scores 0.61. Bigger means a brighter flash. To try real penguin measurements, run `python3 -m v2.play bubble --csv data/v2/palmer_penguins.csv`. You can use your own CSV file too.

**3. Find the zombie citations**

```bash
python3 -m v2.play aging
```

You'll see that 37.0% of 2,624 repeated experiments worked again. Below that is a bar chart of citations to 90 retracted papers. 47.5% of their counted citations came after the year the papers were retracted. If you haven't downloaded the full public data, this game uses the results saved in the project and tells you so.

## Make your own forger or detective in 10 lines

Copy the starter file:

```bash
cp leaderboard/starter.py leaderboard/my_game.py
```

Here's the whole starter:

```python
# Starter: change either function, then score leaderboard.starter.
import numpy as np
from scipy.stats import skew

def detect(sample):
    return float(np.clip(1 - abs(skew(np.asarray(sample["values"], dtype=float).ravel())), 0, 1))

def forge(rng):
    values = np.round(rng.normal(50, 10, size=(60, 4)), 2)
    return {"values": values, "groups": [values[:30, 0], values[30:, 0]], "decimals": 2}
```

- `detect` is your detective. It gets a table of numbers and returns a score from 0 (looks ordinary) to 1 (take a closer look). The starter checks **skew**, which tells you if numbers lean more to one side. This detective gives a higher score when they are spread evenly.
- `forge` is your faker. It makes a practice table of 60 rows and 4 columns. `rng` is the random-number maker. Practice fakes are only for testing detectives; never use them as real research.
- Change the numbers or the rules, then score your game:

```bash
python3 -m v2.score_submission --mode detector --module leaderboard.my_game
python3 -m v2.score_submission --mode forger --module leaderboard.my_game
```

The unchanged starter scores 0.621 as a detective (higher is better) and 0.562 as a forger (higher means it hid better). Can you beat those?

## More to explore

- Check a paper: `./check 10.3389/fpsyg.2023.1106571` prints where its report was saved.
- Run the full experiment: `python3 scripts/download_v2_data.py && make reproduce`. The download is about 84 MB.
- Read [VALIDATION.md](VALIDATION.md) to learn how to share your entry.
- Building an agent? Start with [AGENTS.md](AGENTS.md).

---

## 4. Forest of Trust — Play the Reverse (Regrowth!)

Everything above looks at how science decays: fakes, shrinking effects, and retracted papers that keep getting cited like zombies. **Forest of Trust** flips the whole game upside down. Instead of watching a forest get cut down, your job is to **grow trustworthy science back**, tile by tile.

It is inspired by **Costa Rica**, which turned severe deforestation around using three simple rules working together:
1. **Don't cut old growth** (Forestry Law 7575, 1996) -> Protect findings that have been replicated again and again.
2. **Keep protected parks and corridors** (SINAC, ~26.6% of land) -> Open Data Commons where data, code, and preregistrations are shared openly.
3. **Tax damage to pay stewards** (3.5% fuel tax under Law 8114 -> FONAFIFO PSA) -> A small levy on paper mills and zombie citations funds replication credits.

### How to play (ELI5)

Every square on the **8x8 board (64 tiles)** is a **real scientific study** from FORRT FLORA, the Reproducibility Project: Psychology (RPP), OpenAlex retracted papers, or Retraction Watch paper mills.

- `O` **Old Growth**: replicated and sturdy. Protect it and loggers cannot touch it.
- `T` **Canopy**: a replicated finding. Counts toward your **Trust Cover %**.
- `s` **Sapling**: mixed evidence. Replicate it to grow canopy, or loggers will knock it down.
- `.` **Clearing**: failed or unchecked study. Replicate or connect it to an Open Data Commons.
- `X` **Logged / Zombie**: a real retracted or paper-mill paper. Quarantine it so its bad citations stop spreading.

You start at **21.9% Trust Cover** (14 healthy forest tiles out of 64). Your goal is to reach **59% or higher**.

### Three copy-paste commands

1. **Watch the forest regrow (ASCII map):**
```bash
python3 -m forest play --seed 42 --turns 15 --strategy psa_balanced
```

2. **Compare 4 strategies (doing nothing vs naive vs Costa Rica PSA):**
```bash
python3 -m forest simulate --seed 42 --turns 25
```

3. **Play headless as an agent or script (JSON):**
```bash
python3 -m forest play --json --seed 42 --turns 25
```

For turn-by-turn interactive agent play (send one JSON action per line on stdin, e.g. `{"action": "quarantine", "x": 3, "y": 1}`, `{"action": "open_commons", "x": 1, "y": 0}`, `{"action": "replicate", "x": 2, "y": 0}`, `{"action": "step"}`):
```bash
python3 -m forest play --interactive --json --seed 42
```
