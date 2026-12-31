"""A whole run on paper (DESIGN.md, "The run's schedule"): ten floors and the
CEO, many times over, to compare rules before building them. Not a
simulation of the game: sums, on what scripted fights measured.

    python docs/prototypes/run_model.py

Measured (GAME.md, "The heavy weapons", "Weapon levels"): health lost to six
ordinary enemies and to a boss, how much that varies (a boss beat the
scripted player 4-8% of the time), kills' speed at each level. Guessed: what
a trap, the CRT and the other weapons' levels add, how enemies grow, how
much worse than the script a person is (`skill`: 2 = loses twice the health).
"""

import random
from collections.abc import Sequence
from dataclasses import dataclass, replace

FLOORS = 10
ORDINARY, BOSS = 290.0, 600.0  # floor 1's enemies' health, for one player
SPREAD = 0.65  # of a fight's losses (lognormal): fits the script's defeats
CARRY = 1000.0  # damage: a full load of nails, or of floppies
RUNS = 1500


@dataclass(frozen=True)
class Kind:
    health: float
    per_enemy: float  # health lost for each point of ordinary enemies' health
    per_boss: float  # and of a boss's
    boss_need: float  # ammo for a boss, times its health
    levels: tuple[float, float, float]  # its heavy weapon's killing speed


CARETAKER = Kind(150, 0.055, 0.098, 1.5, (1.0, 1.12, 1.24))
IT_GUY = Kind(80, 0.051, 0.068, 2.0, (1.0, 1.16, 1.43))
NEWB = Kind(100, 0.053, 0.083, 1.75, (1.0, 1.14, 1.33))  # between the two: not measured


@dataclass(frozen=True)
class Rules:
    growth: float = 2.0  # floor 10's enemies' health, times floor 1's
    skill: float = 2.0
    heal: tuple[float, float] = (100.0, 60.0)  # health there for each, floors 1 and 10
    life_every: int = 1  # bosses for one more life (0: none)
    life_each: bool = False  # ...for each player, not one for the team
    level_3_cost: int = 1
    ammo: tuple[float, float] = (1.5, 1.1)  # there, to what's needed: floors 1 and 10


def power(kind: Kind, floor: int, rules: Rules) -> float:
    """Killing speed on `floor`, times floor 1's: tokens go on the heavy
    weapon first, then the rest."""
    tokens = floor - 1
    heavy = 2 if tokens >= 1 + rules.level_3_cost else min(tokens, 1)
    spare = tokens - (1 + rules.level_3_cost if heavy == 2 else heavy)
    trap = 1.15 if floor >= 3 else 1.0
    crt = 1.15 if floor >= 5 else 1.0
    return kind.levels[heavy] * trap * crt * (1 + 0.03 * spare)


def grown(floor: int, first: float, last: float) -> float:
    return first + (last - first) * (min(floor, FLOORS) - 1) / (FLOORS - 1)


@dataclass
class Result:
    won: float
    reached: list[float]  # each floor, 1 to 11
    lives: float  # left, of the runs won
    deaths: float  # a player, a run
    dry: list[float]  # each floor: how often someone runs out of ammo


def play(team: Sequence[Kind], rules: Rules, seed: int = 1) -> Result:
    rng = random.Random(seed)
    won, left, died = 0, 0, 0
    reached, dry = [0] * (FLOORS + 1), [0] * (FLOORS + 1)
    for _ in range(RUNS):
        lives = 3 + len(team) - 1
        health = [k.health for k in team]
        ammo = [250.0] * len(team)
        for floor in range(1, FLOORS + 2):
            reached[floor - 1] += 1
            scale = grown(floor, 1.0, rules.growth)
            last = floor > FLOORS
            ordinary = 0.0 if last else ORDINARY * scale
            boss = BOSS * scale * (2 if last else 1)  # the CEO: two bosses' worth
            for i, k in enumerate(team):
                if last:
                    health[i], ammo[i] = k.health, CARRY
                pool = grown(floor, *rules.heal)
                strong = power(k, floor, rules)
                parts = [ordinary / 3 * k.per_enemy] * 3 + [boss * k.per_boss]
                for mean in parts:
                    drunk = min(pool, k.health - health[i])  # topped up before each fight
                    pool, health[i] = pool - drunk, health[i] + drunk
                    lost = (
                        mean * rules.skill / strong * rng.lognormvariate(-(SPREAD**2) / 2, SPREAD)
                    )
                    while lost >= health[i]:  # it keeps its wounds while you're away
                        lost, health[i] = lost - health[i], k.health
                        ammo[i] *= 0.75
                        lives, died = lives - 1, died + 1
                    health[i] -= lost
                need = ordinary + boss * k.boss_need
                supply = 0.0 if last else need * grown(floor, *rules.ammo)
                # Worse aim as well, less than in proportion; the need's measured with misses.
                used = need * rules.skill**0.4 * rng.lognormvariate(-0.02, 0.2)
                if used > ammo[i] + supply and not last:
                    dry[floor - 1] += 1
                ammo[i] = min(CARRY, max(0.0, ammo[i] + supply - used))
            if lives <= 0:
                break
            if not last and rules.life_every and floor % rules.life_every == 0:
                lives += len(team) if rules.life_each else 1
        else:
            won, left = won + 1, left + lives
    return Result(
        won / RUNS,
        [r / RUNS for r in reached],
        left / max(1, won),
        died / RUNS / len(team),
        [d / max(1, r) / len(team) for d, r in zip(dry, reached, strict=True)],
    )


TEAMS = {
    "alone": [NEWB],
    "two": [CARETAKER, IT_GUY],
    "four": [CARETAKER, IT_GUY] * 2,
}


def row(name: str, rules: Rules) -> None:
    cells = [play(team, rules) for team in TEAMS.values()]
    print(f"{name:34}" + "".join(f"{c.won:7.0%} ({c.lives:4.1f}, {c.deaths:4.1f})" for c in cells))


def main() -> None:
    base = Rules()
    print("won (lives left, deaths a player)" + "".join(f"{n:>20}" for n in TEAMS))
    for skill in (1.0, 1.5, 2.0, 3.0):
        row(f"skill {skill}", replace(base, skill=skill))
    for growth in (1.0, 1.5, 2.0, 3.0):
        row(f"enemies x{growth} by floor 10", replace(base, growth=growth))
    for every, each in ((1, False), (2, False), (0, False), (1, True), (2, True)):
        row(f"life every {every}, each={each}", replace(base, life_every=every, life_each=each))
    for heal in ((220.0, 220.0), (150.0, 100.0), (100.0, 100.0), (50.0, 50.0)):
        row(f"health there {heal[0]:.0f} to {heal[1]:.0f}", replace(base, heal=heal))
    for cost in (1, 2):
        row(f"level 3 costs {cost}", replace(base, level_3_cost=cost))
    print("\nkilling speed by floor (level 3 costing 1, 2):")
    for name, kind in (("caretaker", CARETAKER), ("it guy", IT_GUY), ("newb", NEWB)):
        for cost in (1, 2):
            speeds = [power(kind, f, Rules(level_3_cost=cost)) for f in range(1, 12)]
            print(f"  {name:10}{cost} " + " ".join(f"{s:4.2f}" for s in speeds))
    print("\nout of ammo, by floor (alone; the worse of aim, the more):")
    for ammo in ((1.5, 1.1), (1.5, 1.3), (1.5, 1.5), (1.7, 1.5)):
        for skill in (1.0, 2.0):
            r = play([NEWB], replace(base, ammo=ammo, skill=skill))
            print(f"  {ammo} skill {skill}: " + " ".join(f"{x:4.0%}" for x in r.dry[:-1]))
    print("\nreached each floor; out of ammo on it (skill 2):")
    for name, team in TEAMS.items():
        r = play(team, base)
        print(f"  {name:6}" + " ".join(f"{x:4.0%}" for x in r.reached))
        print("        " + " ".join(f"{x:4.0%}" for x in r.dry[:-1]))


if __name__ == "__main__":
    main()
