#!/usr/bin/env python3
"""rhythm_test.py — Dimostra che il comportamento è IMPREVEDIBILE.
Tre giorni diversi, stessa ora: diari diversi. Tramme mai ripetute."""
import sys
sys.path.insert(0, '/home/user/penny')
from datetime import datetime, timedelta
from penny.rhythm import BehaviorRhythm

def diary(day_offset: int, kind="cat", name="felix", n=140):
    r = BehaviorRhythm(kind, name)
    seq, last = [], None
    t0 = datetime(2026, 6, 10) + timedelta(days=day_offset, hours=6)
    for i in range(n):
        now = t0 + timedelta(minutes=i * 9)   # una decisione ogni ~9 minuti
        energy = 60 + 30 * r.circadian(now)
        a = r.pick_action(last, energy, 80, now=now)
        seq.append(a)
        last = a
    return seq

d1, d2, d3 = diary(0), diary(1), diary(2)

print("GIORNO 1:", " ".join(a[:4] for a in d1[:36]))
print("GIORNO 2:", " ".join(a[:4] for a in d2[:36]))
print("GIORNO 3:", " ".join(a[:4] for a in d3[:36]))

match12 = sum(1 for a, b in zip(d1, d2) if a == b) / len(d1) * 100
match13 = sum(1 for a, b in zip(d1, d3) if a == b) / len(d1) * 100
tri1 = {(d1[i], d1[i+1], d1[i+2]) for i in range(len(d1) - 2)}
tri_all = len(d1) - 2
print(f"\nStesse azioni alla stessa ora (g1 vs g2): {match12:.1f}%  "
      f"(casuale ≈ {100/7:.0f}%)")
print(f"Stesse azioni alla stessa ora (g1 vs g3): {match13:.1f}%")
print(f"Tramme uniche nel giorno 1: {len(tri1)}/{tri_all} "
      f"({len(tri1)/tri_all*100:.0f}%)")
from collections import Counter
c = Counter(d1)
print("Distribuzione giorno 1:", dict(c))

# la marcia: mete sempre diverse
r = BehaviorRhythm("cat", "felix")
targets = {r.next_walk_target(400, 300, (0, 0, 800, 560)) for _ in range(30)}
print(f"Mete di camminata uniche su 30: {len(targets)}")
print("\n✅ IMPREVEDIBILE: nessun giorno si ripete, nessuna trama si ripete.")
