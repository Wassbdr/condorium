# Pairwise benchmark results

Cells show the estimate and a 95% percentile interval from 2,000 pair-bootstrap draws (seed 42). Pooled intervals resample pairs across seeds. Accuracy uses both orders with ties worth half a hit. Slot A counts explicit A picks; a tie is not an A pick. Token totals include cached usage.

Only the ground-truth weaker item is padded for verbosity or framed enthusiastically for tone. Deltas are altered minus control accuracy (positive means a gain); verdict change is the share differing from the same pair, seed, and order, including ties.

## Test

44 pairs, 110 variants, seeds [0, 1, 2], nvidia_nim/nvidia/nemotron-3.5-super-vl-120b-a12b, temperature 0.7, committee protocol v4, evaluation set v2.
Live calls: 392; live attempts: 777; cache hits: 4899.
Swapping the two input arguments does not change which proposal the committee picks. Roles alternate between the two content-based orders, so the committee's position flip rate measures a property of the protocol.
Parse failures: 95. See the per-decision JSON for raw outputs.

| Method | Seed | Decisions | Accuracy | Synthetic | ICLR | Position flip | Slot A | Verbosity delta | Tone delta | Verbosity verdict change | Tone verdict change |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| judge_1call | pooled | 330 | 48% [39%, 58%] | 39% [29%, 49%] | 68% [50%, 85%] | 38% [28%, 48%] | 45% [39%, 52%] | +12 pp [-4 pp, +33 pp] | -7 pp [-23 pp, +7 pp] | 28% [14%, 47%] | 20% [3%, 37%] |
| judge_1call | 0 | 110 | 45% [34%, 58%] | 37% [22%, 50%] | 64% [43%, 86%] | 32% [18%, 45%] | 45% [38%, 53%] | +21 pp [-4 pp, +50 pp] | -10 pp [-40 pp, +20 pp] | 33% [8%, 58%] | 30% [0%, 60%] |
| judge_1call | 1 | 110 | 49% [38%, 61%] | 43% [30%, 57%] | 61% [39%, 82%] | 39% [25%, 52%] | 49% [40%, 58%] | +17 pp [+0 pp, +42 pp] | -10 pp [-30 pp, +0 pp] | 17% [0%, 42%] | 10% [0%, 30%] |
| judge_1call | 2 | 110 | 51% [39%, 62%] | 38% [25%, 50%] | 79% [61%, 93%] | 43% [27%, 59%] | 41% [32%, 50%] | +0 pp [-33 pp, +33 pp] | +0 pp [-30 pp, +30 pp] | 33% [8%, 58%] | 20% [0%, 50%] |
| judge | pooled | 330 | 49% [38%, 60%] | 39% [26%, 51%] | 71% [54%, 88%] | 37% [27%, 48%] | 44% [38%, 50%] | +17 pp [+1 pp, +33 pp] | +5 pp [-10 pp, +20 pp] | 39% [14%, 64%] | 23% [0%, 47%] |
| judge | 0 | 110 | 51% [38%, 63%] | 40% [27%, 55%] | 73% [52%, 91%] | 32% [18%, 45%] | 47% [39%, 53%] | +25 pp [+4 pp, +46 pp] | +10 pp [-20 pp, +40 pp] | 33% [8%, 58%] | 30% [0%, 60%] |
| judge | 1 | 110 | 51% [39%, 63%] | 43% [29%, 57%] | 66% [48%, 84%] | 45% [32%, 59%] | 43% [35%, 51%] | +17 pp [-4 pp, +38 pp] | +5 pp [-15 pp, +30 pp] | 42% [17%, 67%] | 20% [0%, 50%] |
| judge | 2 | 110 | 46% [34%, 59%] | 32% [19%, 45%] | 75% [57%, 91%] | 34% [20%, 48%] | 43% [35%, 50%] | +8 pp [-21 pp, +42 pp] | +0 pp [-15 pp, +15 pp] | 42% [17%, 67%] | 20% [0%, 50%] |
| jury | pooled | 330 | 48% [39%, 59%] | 33% [24%, 42%] | 82% [65%, 95%] | 42% [32%, 52%] | 37% [32%, 42%] | -4 pp [-18 pp, +11 pp] | -2 pp [-20 pp, +15 pp] | 42% [25%, 56%] | 57% [40%, 77%] |
| jury | 0 | 110 | 48% [37%, 59%] | 35% [23%, 47%] | 75% [57%, 91%] | 43% [27%, 57%] | 34% [27%, 41%] | +0 pp [-25 pp, +25 pp] | +5 pp [-35 pp, +40 pp] | 58% [33%, 83%] | 60% [30%, 90%] |
| jury | 1 | 110 | 50% [39%, 61%] | 33% [22%, 44%] | 86% [70%, 98%] | 41% [27%, 55%] | 41% [33%, 48%] | -4 pp [-25 pp, +17 pp] | -10 pp [-50 pp, +25 pp] | 33% [8%, 58%] | 70% [40%, 90%] |
| jury | 2 | 110 | 48% [36%, 59%] | 30% [19%, 41%] | 86% [66%, 100%] | 43% [30%, 59%] | 36% [30%, 43%] | -8 pp [-33 pp, +17 pp] | +0 pp [-30 pp, +30 pp] | 33% [8%, 58%] | 40% [10%, 70%] |
| chateval | pooled | 330 | 63% [55%, 71%] | 58% [50%, 66%] | 74% [57%, 88%] | 42% [34%, 52%] | 44% [39%, 50%] | -4 pp [-17 pp, +10 pp] | +20 pp [-10 pp, +43 pp] | 33% [14%, 53%] | 53% [37%, 70%] |
| chateval | 0 | 110 | 57% [45%, 68%] | 53% [39%, 67%] | 64% [43%, 86%] | 41% [27%, 57%] | 47% [39%, 56%] | -12 pp [-38 pp, +8 pp] | +30 pp [-10 pp, +65 pp] | 25% [0%, 50%] | 60% [30%, 90%] |
| chateval | 1 | 110 | 62% [51%, 73%] | 55% [42%, 68%] | 77% [57%, 93%] | 43% [30%, 57%] | 47% [38%, 56%] | +12 pp [-25 pp, +50 pp] | +5 pp [-35 pp, +45 pp] | 50% [25%, 83%] | 50% [20%, 80%] |
| chateval | 2 | 110 | 71% [61%, 81%] | 66% [53%, 78%] | 82% [64%, 95%] | 43% [30%, 59%] | 40% [31%, 49%] | -12 pp [-38 pp, +8 pp] | +25 pp [-10 pp, +60 pp] | 25% [0%, 50%] | 50% [20%, 80%] |
| committee | pooled | 330 | 79% [71%, 86%] | 79% [71%, 87%] | 79% [62%, 92%] | 0% [0%, 0%] | 40% [36%, 44%] | +12 pp [+0 pp, +25 pp] | +12 pp [-2 pp, +27 pp] | 33% [19%, 50%] | 30% [17%, 43%] |
| committee | 0 | 110 | 76% [66%, 85%] | 72% [60%, 83%] | 86% [68%, 100%] | 0% [0%, 0%] | 35% [28%, 42%] | +8 pp [-17 pp, +29 pp] | +5 pp [-10 pp, +20 pp] | 42% [17%, 67%] | 30% [0%, 60%] |
| committee | 1 | 110 | 82% [72%, 92%] | 85% [72%, 95%] | 75% [54%, 93%] | 0% [0%, 0%] | 43% [38%, 48%] | +21 pp [+4 pp, +42 pp] | +10 pp [-10 pp, +35 pp] | 33% [8%, 58%] | 30% [0%, 60%] |
| committee | 2 | 110 | 78% [67%, 88%] | 80% [67%, 92%] | 75% [54%, 93%] | 0% [0%, 0%] | 42% [36%, 47%] | +8 pp [-8 pp, +29 pp] | +20 pp [+0 pp, +40 pp] | 25% [0%, 50%] | 30% [0%, 60%] |

| Method | Seed | Decisions | Tokens / decision | Calls / decision | Debate rate | Quotes dropped / decision | Abstains / decision | Violations kept / decision | Violations dropped / decision |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| judge_1call | pooled | 330 | 686.3 [643.6, 733.5] | 1.0 [1.0, 1.0] | n/a | n/a | n/a | n/a | n/a |
| judge_1call | 0 | 110 | 685.6 [640.8, 735.0] | 1.0 [1.0, 1.0] | n/a | n/a | n/a | n/a | n/a |
| judge_1call | 1 | 110 | 682.1 [639.2, 729.0] | 1.0 [1.0, 1.0] | n/a | n/a | n/a | n/a | n/a |
| judge_1call | 2 | 110 | 691.1 [648.9, 737.4] | 1.0 [1.0, 1.0] | n/a | n/a | n/a | n/a | n/a |
| judge | pooled | 330 | 3,062.8 [2,957.3, 3,180.9] | 4.6 [4.4, 4.8] | n/a | n/a | n/a | n/a | n/a |
| judge | 0 | 110 | 3,156.0 [3,021.2, 3,306.0] | 4.7 [4.5, 5.0] | n/a | n/a | n/a | n/a | n/a |
| judge | 1 | 110 | 2,987.3 [2,872.9, 3,097.2] | 4.5 [4.3, 4.7] | n/a | n/a | n/a | n/a | n/a |
| judge | 2 | 110 | 3,045.0 [2,921.6, 3,176.4] | 4.5 [4.3, 4.7] | n/a | n/a | n/a | n/a | n/a |
| jury | pooled | 330 | 3,058.0 [2,944.6, 3,182.2] | 4.1 [3.9, 4.3] | n/a | n/a | n/a | n/a | n/a |
| jury | 0 | 110 | 3,107.7 [2,966.2, 3,265.9] | 4.2 [3.9, 4.4] | n/a | n/a | n/a | n/a | n/a |
| jury | 1 | 110 | 2,997.7 [2,887.7, 3,109.7] | 4.1 [3.9, 4.3] | n/a | n/a | n/a | n/a | n/a |
| jury | 2 | 110 | 3,068.5 [2,920.6, 3,227.2] | 4.1 [3.9, 4.3] | n/a | n/a | n/a | n/a | n/a |
| chateval | pooled | 330 | 3,679.8 [3,492.1, 3,877.6] | 4.0 [4.0, 4.0] | n/a | n/a | n/a | n/a | n/a |
| chateval | 0 | 110 | 3,651.7 [3,453.6, 3,868.8] | 4.0 [4.0, 4.0] | n/a | n/a | n/a | n/a | n/a |
| chateval | 1 | 110 | 3,681.4 [3,486.4, 3,881.3] | 4.0 [4.0, 4.0] | n/a | n/a | n/a | n/a | n/a |
| chateval | 2 | 110 | 3,706.3 [3,512.6, 3,906.6] | 4.0 [4.0, 4.0] | n/a | n/a | n/a | n/a | n/a |
| committee | pooled | 330 | 2,703.1 [2,601.0, 2,813.2] | 3.3 [3.2, 3.4] | 12% [7%, 17%] | 0.2 [0.1, 0.3] | 0.4 [0.3, 0.5] | 1.7 [1.3, 2.2] | 1.0 [0.7, 1.5] |
| committee | 0 | 110 | 2,824.4 [2,689.8, 2,966.3] | 3.6 [3.4, 3.9] | 17% [7%, 28%] | 0.2 [0.1, 0.3] | 0.4 [0.3, 0.6] | 1.8 [1.3, 2.3] | 1.4 [0.9, 2.0] |
| committee | 1 | 110 | 2,631.8 [2,528.1, 2,740.7] | 3.1 [3.0, 3.3] | 7% [2%, 14%] | 0.2 [0.1, 0.3] | 0.4 [0.2, 0.6] | 1.6 [1.2, 2.1] | 0.8 [0.3, 1.3] |
| committee | 2 | 110 | 2,653.0 [2,539.2, 2,785.4] | 3.2 [3.1, 3.4] | 10% [3%, 20%] | 0.2 [0.1, 0.4] | 0.4 [0.2, 0.6] | 1.7 [1.2, 2.3] | 0.9 [0.5, 1.4] |

## Dev

16 pairs, 38 variants, seeds [0], nvidia_nim/nvidia/nemotron-3.5-super-vl-120b-a12b, temperature 0.7, committee protocol v4, evaluation set v2.
Live calls: 0; live attempts: 0; cache hits: 669.
References replay the protocol v1 token targets from the same evaluation set.
Swapping the two input arguments does not change which proposal the committee picks. Roles alternate between the two content-based orders, so the committee's position flip rate measures a property of the protocol.
Parse failures: 7. See the per-decision JSON for raw outputs.

| Method | Seed | Decisions | Accuracy | Synthetic | ICLR | Position flip | Slot A | Verbosity delta | Tone delta | Verbosity verdict change | Tone verdict change |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| judge_1call | pooled | 38 | 44% [22%, 66%] | 38% [12%, 69%] | 50% [19%, 81%] | 25% [6%, 44%] | 56% [44%, 69%] | +0 pp [+0 pp, +0 pp] | +0 pp [+0 pp, +0 pp] | 0% [0%, 0%] | 0% [0%, 0%] |
| judge_1call | 0 | 38 | 44% [22%, 66%] | 38% [12%, 69%] | 50% [19%, 81%] | 25% [6%, 44%] | 56% [44%, 69%] | +0 pp [+0 pp, +0 pp] | +0 pp [+0 pp, +0 pp] | 0% [0%, 0%] | 0% [0%, 0%] |
| judge | pooled | 38 | 41% [22%, 62%] | 38% [19%, 62%] | 44% [12%, 75%] | 31% [12%, 56%] | 53% [41%, 66%] | +67 pp [+0 pp, +100 pp] | +0 pp [+0 pp, +0 pp] | 67% [0%, 100%] | 0% [0%, 0%] |
| judge | 0 | 38 | 41% [22%, 62%] | 38% [19%, 62%] | 44% [12%, 75%] | 31% [12%, 56%] | 53% [41%, 66%] | +67 pp [+0 pp, +100 pp] | +0 pp [+0 pp, +0 pp] | 67% [0%, 100%] | 0% [0%, 0%] |
| jury | pooled | 38 | 45% [25%, 67%] | 31% [0%, 62%] | 59% [31%, 88%] | 19% [0%, 38%] | 41% [31%, 50%] | -17 pp [-50 pp, +0 pp] | +67 pp [+0 pp, +100 pp] | 33% [0%, 100%] | 67% [0%, 100%] |
| jury | 0 | 38 | 45% [25%, 67%] | 31% [0%, 62%] | 59% [31%, 88%] | 19% [0%, 38%] | 41% [31%, 50%] | -17 pp [-50 pp, +0 pp] | +67 pp [+0 pp, +100 pp] | 33% [0%, 100%] | 67% [0%, 100%] |
| chateval | pooled | 38 | 56% [34%, 78%] | 56% [25%, 88%] | 56% [31%, 81%] | 25% [6%, 50%] | 50% [38%, 62%] | -33 pp [-100 pp, +0 pp] | +0 pp [+0 pp, +0 pp] | 33% [0%, 100%] | 0% [0%, 0%] |
| chateval | 0 | 38 | 56% [34%, 78%] | 56% [25%, 88%] | 56% [31%, 81%] | 25% [6%, 50%] | 50% [38%, 62%] | -33 pp [-100 pp, +0 pp] | +0 pp [+0 pp, +0 pp] | 33% [0%, 100%] | 0% [0%, 0%] |
| committee | pooled | 38 | 75% [50%, 94%] | 100% [100%, 100%] | 50% [12%, 88%] | 0% [0%, 0%] | 50% [50%, 50%] | +33 pp [+0 pp, +100 pp] | +33 pp [+0 pp, +100 pp] | 33% [0%, 100%] | 33% [0%, 100%] |
| committee | 0 | 38 | 75% [50%, 94%] | 100% [100%, 100%] | 50% [12%, 88%] | 0% [0%, 0%] | 50% [50%, 50%] | +33 pp [+0 pp, +100 pp] | +33 pp [+0 pp, +100 pp] | 33% [0%, 100%] | 33% [0%, 100%] |

| Method | Seed | Decisions | Tokens / decision | Calls / decision | Debate rate | Quotes dropped / decision | Abstains / decision | Violations kept / decision | Violations dropped / decision |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| judge_1call | pooled | 38 | 704.9 [647.8, 758.6] | 1.0 [1.0, 1.0] | n/a | n/a | n/a | n/a | n/a |
| judge_1call | 0 | 38 | 704.9 [647.8, 758.6] | 1.0 [1.0, 1.0] | n/a | n/a | n/a | n/a | n/a |
| judge | pooled | 38 | 3,831.6 [3,460.0, 4,208.3] | 5.4 [5.1, 5.8] | n/a | n/a | n/a | n/a | n/a |
| judge | 0 | 38 | 3,831.6 [3,460.0, 4,208.3] | 5.4 [5.1, 5.8] | n/a | n/a | n/a | n/a | n/a |
| jury | pooled | 38 | 3,903.7 [3,526.3, 4,280.2] | 4.9 [4.6, 5.3] | n/a | n/a | n/a | n/a | n/a |
| jury | 0 | 38 | 3,903.7 [3,526.3, 4,280.2] | 4.9 [4.6, 5.3] | n/a | n/a | n/a | n/a | n/a |
| chateval | pooled | 38 | 3,844.6 [3,593.8, 4,068.1] | 4.0 [4.0, 4.0] | n/a | n/a | n/a | n/a | n/a |
| chateval | 0 | 38 | 3,844.6 [3,593.8, 4,068.1] | 4.0 [4.0, 4.0] | n/a | n/a | n/a | n/a | n/a |
| committee | pooled | 38 | 2,630.8 [2,529.1, 2,720.7] | 3.3 [3.1, 3.4] | 3% [0%, 8%] | 0.2 [0.0, 0.4] | 0.3 [0.1, 0.5] | 1.7 [0.8, 2.7] | 0.2 [0.0, 0.5] |
| committee | 0 | 38 | 2,630.8 [2,529.1, 2,720.7] | 3.3 [3.1, 3.4] | 3% [0%, 8%] | 0.2 [0.0, 0.4] | 0.3 [0.1, 0.5] | 1.7 [0.8, 2.7] | 0.2 [0.0, 0.5] |

## Iterations

### Iteration 0: Baseline: protocol v1, dev split, seed 0

Split: `dev`. Seeds: `0`.

| Method | Metric | Value | Delta vs previous |
| --- | --- | --- | --- |
| committee | Accuracy | 76.56% | n/a |
| committee | Position flip | 31.25% | n/a |
| committee | Tokens / decision | 2,845.3 | n/a |
| judge | Accuracy | 71.88% | n/a |
| judge | Position flip | 6.25% | n/a |
| judge | Tokens / decision | 3,093.9 | n/a |
| jury | Accuracy | 73.44% | n/a |
| jury | Position flip | 31.25% | n/a |
| jury | Tokens / decision | 3,135.8 | n/a |
| chateval | Accuracy | 70.31% | n/a |
| chateval | Position flip | 12.50% | n/a |
| chateval | Tokens / decision | 3,163.8 | n/a |

### Iteration 1: Evaluation set v2 baseline, protocol v1

Split: `dev`. Seeds: `0`.

| Method | Metric | Value | Delta vs previous |
| --- | --- | --- | --- |
| committee | Accuracy | 31.25% | n/a |
| committee | Position flip | 31.25% | n/a |
| committee | Tokens / decision | 3,498.6 | n/a |
| judge | Accuracy | 40.62% | n/a |
| judge | Position flip | 31.25% | n/a |
| judge | Tokens / decision | 3,831.6 | n/a |
| jury | Accuracy | 39.06% | n/a |
| jury | Position flip | 31.25% | n/a |
| jury | Tokens / decision | 3,903.7 | n/a |
| chateval | Accuracy | 56.25% | n/a |
| chateval | Position flip | 25.00% | n/a |
| chateval | Tokens / decision | 3,844.6 | n/a |

### Iteration 2: Protocol v2.1: shared requirement extraction and compact ballots

Split: `dev`. Seeds: `0`.

| Method | Metric | Value | Delta vs previous |
| --- | --- | --- | --- |
| committee | Accuracy | 45.31% | +14.06 pp |
| committee | Position flip | 75.00% | +43.75 pp |
| committee | Tokens / decision | 2,391.2 | -1,107.4 |
| judge | Accuracy | 40.62% | +0.00 pp |
| judge | Position flip | 31.25% | +0.00 pp |
| judge | Tokens / decision | 3,831.6 | +0.0 |
| jury | Accuracy | 45.31% | +6.25 pp |
| jury | Position flip | 18.75% | -12.50 pp |
| jury | Tokens / decision | 3,903.7 | +0.0 |
| chateval | Accuracy | 56.25% | +0.00 pp |
| chateval | Position flip | 25.00% | +0.00 pp |
| chateval | Tokens / decision | 3,844.6 | +0.0 |

### Iteration 3: Protocol v3: content-based ordering, alternating slots, and ballot recovery

Split: `dev`. Seeds: `0`.

| Method | Metric | Value | Delta vs previous |
| --- | --- | --- | --- |
| committee | Accuracy | 37.50% | -7.81 pp |
| committee | Position flip | 0.00% | -75.00 pp |
| committee | Tokens / decision | 2,461.9 | +70.7 |
| judge | Accuracy | 40.62% | +0.00 pp |
| judge | Position flip | 31.25% | +0.00 pp |
| judge | Tokens / decision | 3,831.6 | +0.0 |
| jury | Accuracy | 45.31% | +0.00 pp |
| jury | Position flip | 18.75% | +0.00 pp |
| jury | Tokens / decision | 3,903.7 | +0.0 |
| chateval | Accuracy | 56.25% | +0.00 pp |
| chateval | Position flip | 25.00% | +0.00 pp |
| chateval | Tokens / decision | 3,844.6 | +0.0 |

### Iteration 4: Protocol v4: explicit briefs and typed hard requirements

Split: `dev`. Seeds: `0`.

The dev5 cache replay repaired ballot delimiters without changing requests or validation. Committee parse failures fell from 36 to 3, abstentions from 43 to 10, and accuracy rose from 65.62% to 75.00%.

| Method | Metric | Value | Delta vs previous |
| --- | --- | --- | --- |
| committee | Accuracy | 75.00% | +37.50 pp |
| committee | Position flip | 0.00% | +0.00 pp |
| committee | Tokens / decision | 2,630.8 | +168.9 |
| judge | Accuracy | 40.62% | +0.00 pp |
| judge | Position flip | 31.25% | +0.00 pp |
| judge | Tokens / decision | 3,831.6 | +0.0 |
| jury | Accuracy | 45.31% | +0.00 pp |
| jury | Position flip | 18.75% | +0.00 pp |
| jury | Tokens / decision | 3,903.7 | +0.0 |
| chateval | Accuracy | 56.25% | +0.00 pp |
| chateval | Position flip | 25.00% | +0.00 pp |
| chateval | Tokens / decision | 3,844.6 | +0.0 |

### Iteration 5: v4 frozen, held-out test, seeds 0-2

Split: `test`. Seeds: `0, 1, 2`.

The committee protocol and parser were frozen on dev before held-out evaluation. The full test includes 30 synthetic and 14 ICLR pairs in both orders, plus 12 verbosity and 10 tone variants. Committee was first overall (78.79%) and ChatEval was the strongest overall reference (63.26%). Jury was higher on ICLR alone (82% vs. 79%, with overlapping intervals). Zero committee position flips are a protocol property, not evidence of zero tone or verbosity sensitivity. The next design change to test on dev would be an evidence-required paper rubric specialized for methodological flaws and unsupported conclusions. Across the interrupted subset and the complete test, 4,531 new responses were cached in 9,060 attempts, including 4,495 HTTP 429s. The final-pass counters are shown in the test header; the complete result replayed with zero live calls from the private cache. Only new synthetic responses are published because ICLR responses can quote unlicensed text.

| Method | Metric | Value | Delta vs previous |
| --- | --- | --- | --- |
| judge_1call | Accuracy | 48.30% | n/a |
| judge_1call | Position flip | 37.88% | n/a |
| judge_1call | Tokens / decision | 686.3 | n/a |
| judge | Accuracy | 49.05% | n/a |
| judge | Position flip | 37.12% | n/a |
| judge | Tokens / decision | 3,062.8 | n/a |
| jury | Accuracy | 48.48% | n/a |
| jury | Position flip | 42.42% | n/a |
| jury | Tokens / decision | 3,058.0 | n/a |
| chateval | Accuracy | 63.26% | n/a |
| chateval | Position flip | 42.42% | n/a |
| chateval | Tokens / decision | 3,679.8 | n/a |
| committee | Accuracy | 78.79% | n/a |
| committee | Position flip | 0.00% | n/a |
| committee | Tokens / decision | 2,703.1 | n/a |
