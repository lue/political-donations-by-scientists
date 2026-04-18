# Statistical Analysis 5: Formal Hypothesis Tests

## Summary Table

| # | Hypothesis | Test | Statistic | p-value | Result |
|---|-----------|------|:-:|:-:|:-:|
| H1 | H1: Scientists more Democratic than executives in all industries | Sign test: 12/12 industries with positive gap (post-2016) | 12/12 | 0.0002 | **SUPPORTED** |
| H2 | H2: Gap larger in Republican-leaning industries | Spearman rank correlation (industry lean vs gap), N=12 | rho = 0.790 | 0.0022 | **SUPPORTED** |
| H3 | H3: Gap widened after 2016 (DiD with industry+year FE) | WLS DiD, N=255, industry+year FE | beta = -0.0191, t = -0.61 | 0.5415 | **NOT SUPPORTED** |
| H4 | H4: Asymmetric — scientists shifted left, executives stayed | Sci shift=-18.3%, Exe shift=-4.8%; DiD from H3 | DiD = -0.0191 | 0.5415 | **Scientists -18.3%, Executives -4.8%** |

## Detailed Results

### H1: Universal Gap
Out of 12 industries with sufficient data, 12 show executives donating more Republican than scientists (post-2016 average). Binomial test p = 0.0002.

### H2: Differential Gap
Spearman correlation between industry Republican lean and scientist-executive gap: rho = 0.790 (p = 0.0022). Positive correlation: the gap is larger in more Republican industries.

### H3: Post-2016 Acceleration
DiD coefficient (scientist x post-2016) with industry and year fixed effects: beta = -0.0191 (p = 0.541511). Interpretation: after controlling for industry and macro-political trends, scientists shifted **1.9%** further Democratic relative to executives after 2016.

### H4: Asymmetric Effect
Scientists shifted -18.3% (pre to post 2016), while executives shifted -4.8%. The gap widening is primarily driven by scientist movement.
