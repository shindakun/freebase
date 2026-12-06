# Benchmark runs

One row per profile per run. Rebuilt by `bench/run.py` from the JSON records in this folder.

| Run | Task | Model | Profile | Outcome | Score | API calls | Tool calls | Tokens in | Cached | Tokens out | Peak context | Resets | Minutes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 20261206-111444 | bugfix | haiku | default | done | 15/15 | 5 | 5 | 244,834 | 219,282 | 3,154 | 52,155 | 0 | 0.33 |
| 20261206-111444 | bugfix | haiku | freebase | done | 15/15 | 3 | 2 | 20,061 | 13,870 | 1,845 | 8,571 | 0 | 0.21 |
| 20261206-111537 | bugfix | opus | default | done | 15/15 | 3 | 3 | 135,908 | 114,199 | 1,282 | 48,191 | 0 | 0.29 |
| 20261206-111537 | bugfix | opus | freebase | done | 15/15 | 3 | 2 | 21,315 | 16,490 | 1,105 | 8,303 | 0 | 0.24 |
| 20261206-111539 | feature | opus | default | done | 19/19 | 6 | 6 | 295,826 | 269,311 | 7,342 | 52,991 | 0 | 1.4 |
| 20261206-111539 | feature | opus | freebase | done | 19/19 | 5 | 4 | 45,640 | 37,872 | 4,695 | 11,242 | 0 | 0.77 |
| 20261206-111541 | logs | opus | default | done | 4/4 | 7 | 6 | 342,621 | 316,438 | 4,239 | 52,657 | 0 | 0.76 |
| 20261206-111541 | logs | opus | freebase | done | 4/4 | 4 | 3 | 33,739 | 26,305 | 2,339 | 10,910 | 0 | 0.42 |
| 20261206-111750 | bugfix | opus | default | done | 15/15 | 3 | 3 | 135,897 | 114,202 | 1,294 | 48,177 | 0 | 0.26 |
| 20261206-111750 | bugfix | opus | freebase | done | 15/15 | 3 | 2 | 21,274 | 17,791 | 1,066 | 8,262 | 0 | 0.23 |
| 20261206-111752 | feature | opus | default | blocked | 19/19 | 4 | 4 | 188,910 | 163,865 | 5,309 | 51,525 | 0 | 0.84 |
| 20261206-111752 | feature | opus | freebase | done | 19/19 | 6 | 5 | 58,779 | 50,181 | 5,279 | 12,070 | 0 | 0.9 |
| 20261206-111754 | logs | opus | default | done | 4/4 | 6 | 5 | 287,962 | 262,637 | 3,651 | 51,801 | 0 | 0.74 |
| 20261206-111754 | logs | opus | freebase | done | 4/4 | 5 | 4 | 45,855 | 37,690 | 2,750 | 11,639 | 0 | 0.52 |
| 20261206-112755 | longspec | opus | default | done | 300/300 | 9 | 8 | 509,203 | 467,874 | 5,994 | 67,799 | 0 | 0.99 |
| 20261206-112755 | longspec | opus | freebase | done | 300/300 | 8 | 7 | 120,107 | 97,507 | 5,825 | 26,068 | 0 | 0.98 |
| 20261206-113414 | repairs | opus | default | done | 40/40 | 11 | 10 | 636,825 | 590,408 | 6,143 | 72,883 | 0 | 1.15 |
| 20261206-113414 | repairs | opus | freebase | done | 40/40 | 9 | 8 | 141,808 | 118,777 | 6,770 | 26,497 | 0 | 1.4 |
