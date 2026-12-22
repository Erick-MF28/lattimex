# Authorship and provenance

*Translation of [AUTHORSHIP.md](../../AUTHORSHIP.md); the Spanish version prevails.*

**Work:** LATTIMEX — routing engine with 3D load placement, local server and map builder.
**Rights holder:** Erick Alan Martínez Fuentes, individual, Querétaro, Mexico. "LATTIMEX" is the trade name under which he operates.
**License of this distribution:** MIT (see [LICENSE](../../LICENSE)).

## Origin

Independent development: the engine is the product of the rights holder's own line of research,
with no institutional affiliation and no assignment of rights, employment or institutional contract
affecting the code. Version 1.0.0 of this repository contained the same engine that ran in production in the
LATTIMEX Planner (1.6.0); version 1.1.0 brings engine 1.7.0, version 1.2.0 engine 1.8.0, and the current
version 1.3.0 engine 1.9.0, described below.

## Third-party code incorporated

The implementation of the engine is original, with one identified exception: the Mulberry32
pseudorandom generator by Tommy Ettinger, adapted in `native/pack3d.cpp` and
`lattimex/engine/loading3d.py`. The author published the original under
[CC0-1.0](https://creativecommons.org/publicdomain/zero/1.0/), dedicated to the public domain.
Source: [original Mulberry32 publication](https://gist.github.com/tommyettinger/46a874533244883189143505d203312c).
See [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).

Textual comparison of the code, reviewed on 30/09/2026 (references and audit file kept
privately):

| Comparison | Identical lines (≥30 characters) | 12-token fragments in common |
|---|---|---|
| Native engine sources vs HGS-CVRP (MIT, 19 files) | 0 | 2, generic (`std::vector<std::pair<double,`) |
| Native engine sources vs FILO2 (GPL-3.0, 56 files) | 0 | 11, generic (`std::shuffle(removed.begin(), removed.end())`) |
| C++ packer and Python pipeline modules vs Krebs' SolutionValidator (GPL-3.0, 84 files, including Java) | 0 | 0 |

The comparison normalizes whitespace and discards comments. Token fragments are compared within each
file. These results provide evidence of provenance; they are not an exhaustive proof of authorship
and cannot by themselves detect every translation or adaptation.

No distinctive HGS-CVRP identifier (`Individual`, `CircleSector`, `SwapStarElement`,
`penaltyCapacity`, …) appears in the core, nor identifiers or comments that refer to other engines by
name. The published ideas that the engine implements are cited in
[ACADEMIC_NOTES.md](ACADEMIC_NOTES.md).

## Versions and fingerprints

### Version 2.1.0

Engine `lattimex-engine-2.1.0`. New or modified native sources (SHA-256, LF line endings):

| File | SHA-256 |
|---|---|
| `native/reinsert3d.cpp` (new) | `2a2a73d00b9fe0d259cb84233803a5dc36b21dfd244030fdaf25cfcf3428b93b` |
| `native/p3l.cpp` | `73be341348dfe7d9c681c4e9ef97f597e861b92b418a32d53e32b0975e7ad033` |
| `native/h4.cpp` | `407248c6573efad8a5a22edad5127580eb1b95b56aca8128a3bec9bb13c817d6` |

Textual comparison of these three files and of the modules `adaptativo`, `cierre`, `jornada_local`, `reinsert3d`,
`plan_fisico`, `r3l` and `fleet_runtime`, with the method described above, reviewed on 2026-12-22: 0 identical lines
with FILO2 and with the HGS implementations consulted. The 12-token fragments in common are generic
(`std::vector<std::pair<double,`). The comparison with the Krebs validator was not repeated for this version.

### Version 1.3.0

Engine `lattimex-engine-1.9.0`, corrected-clock SENDA5. LF source `native/senda5_core.cpp`:
SHA-256 `c362341b15b70dddb0323331a8dc0cd94c2db5396aa53edbf214a10500a0277e`. The five historical native sources are preserved.
Derived from the November 15 measured candidate, with fixed parameters and the clock extended
to the parallel portfolio. [Results and limits](SENDA5.md). Earlier similarity tables apply only
to the files and dates they identify.

zig 0.16.0/libc++ fingerprint: `ca85b20a6a075bff` (4 routes, 8,857 m, 3,000 iterations; Windows/Python 3.11.9).
g++/libstdc++ fingerprint: pending this version's CI; the 1.2.0 fingerprint is not reused.

### Version 1.2.0

| Item | Value |
|---|---|
| Repository version | 1.2.0 |
| Engine version | lattimex-engine-1.8.0 |
| SHA-256 of `native/senda3_core.cpp` (LF line endings) | `2bdf9c1a19160a7acaff03ef1edb11a726c370377865993c463c596cf888b515` |
| `native/senda2_core.cpp`, `native/p3l.cpp`, `native/senda_core.cpp` and `native/pack3d.cpp` | unchanged (hashes below) |
| Deterministic fingerprint with zig/libc++ (`python -m lattimex probe`) | `f96302436914b57d` (4 routes, 8,857 m, 3,000 iterations) |
| Deterministic fingerprint with g++/libstdc++ (Linux, MinGW) | `fb7317df831e8588` (4 routes, 8,857 m, 3,000 iterations; published by the CI) |

Textual comparison of what 1.2.0 adds (`senda3_core.cpp` in what it adds to `senda2_core.cpp`, and the
changes to `cvrp.py`), with the same methodology, reviewed in November 2026: 0 identical lines with
HGS-CVRP, FILO2, Krebs's SolutionValidator and the code of Tamke et al.; 0 shared 12-token fragments with
HGS-CVRP, Krebs and Tamke, and 6 generic ones with FILO2 (`std::sort(removed.begin(), removed.end(), [&`).
The SENDA3 loop is an original implementation of the method published by Christiaens and Vanden Berghe
(2020). Acceptance uses published formulas: annealing with exponential cooling and the temperature in
multiples of the mean arc of the solution, the same scale as FILO (Accorsi and Vigo, 2021). The ideas
coincide and are cited in [ACADEMIC_NOTES.md](ACADEMIC_NOTES.md); no code from FILO2 (GPL-3.0) or from
other implementations is incorporated.

### Version 1.1.0

| Item | Value |
|---|---|
| Repository version | 1.1.0 |
| Engine version | lattimex-engine-1.7.0 |
| SHA-256 of `native/senda2_core.cpp` (LF line endings) | `b2a5a730ea429e98112a07fc46737f7dfd19a01c5c48229c65f18edbd8090ad8` |
| SHA-256 of `native/p3l.cpp` (LF line endings) | `afb81b4cd9ddf3d145a58941267840ee649f11392079b535acdd012df48050ba` |
| `native/senda_core.cpp` and `native/pack3d.cpp` | unchanged from 1.0.0 (fingerprints below) |
| Deterministic fingerprint with zig/libc++ (`python -m lattimex probe`) | `1102c21c0192b381` (4 routes, 8 857 m, 3 000 iterations) |
| Deterministic fingerprint with g++/libstdc++ (Linux, MinGW) | `78f0de0f9d88d82b` (4 routes, 8 857 m, 3 000 iterations; published by the CI) |

Textual comparison of the files new in 1.1.0 (`senda2_core.cpp` in what it adds to `senda_core.cpp`,
`p3l.cpp`, `p3l_packer.py`, `r3l.py`, `exact_fleet_repair.py`, `cvrp.py`), with the same methodology,
reviewed in October 2026: 0 identical lines with HGS-CVRP, FILO2, Krebs's SolutionValidator (C++ and
Java) and the code of Tamke et al. (MIT); 0 shared 12-token fragments with Krebs's validator and only
generic fragments (`std::vector<std::pair<double,`) with the others. P3L implements the public semantics
of Gendreau et al. (2006) for the unloading order; Krebs's validator was used only as an external judge,
without incorporating its code.

### Version 1.0.0

| Item | Value |
|---|---|
| Repository version | 1.0.0 |
| Engine version | lattimex-engine-1.6.0 (in production since 4/09/2026) |
| SHA-256 of `native/senda_core.cpp` (LF line endings) | `d63db4bc643628e196e24219a483ee99ef420d0596e1c927f1cdf9892e77fa01` |
| SHA-256 of `native/pack3d.cpp` (LF line endings) | `915f13dd6fbb1d1c3b1c8bb3b3f759b6b302070ff27c83d5cb87dd5443c56b6c` |
| Deterministic fingerprint with zig/libc++ (`python -m lattimex probe`) | `6457b2dd44660773` (4 routes, 9 151 m, 3 000 iterations) |
| Deterministic fingerprint with g++/libstdc++ (Linux, MinGW) | `285bf1758e5dd6a1` (4 routes, 8 857 m, 3 000 iterations) |

The fingerprint does not depend on optimization (`-O0`, `-O2` and `-O3` give the same one) or on the
hash of the binary file, but it does depend on the C++ standard library: `std::shuffle` and the random
distributions are implemented differently in libc++ (zig) and libstdc++ (g++), so the same seed follows
another trajectory. Both are valid solutions and each build is deterministic. The production engine is
built with g++ on Linux; the Windows installer, with zig. The SHA-256
manifest of the files in this copy is kept in the private audit file and is not distributed in this
repository.
