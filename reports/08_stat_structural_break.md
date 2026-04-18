# Statistical Analysis 3: Structural Break Tests

## Event Study
Gap change relative to 2015 baseline. Pre-2016 coefficients should be flat (parallel trends).
Post-2016 coefficients should jump upward (gap widened).
See `stat_event_study.png`.

## Chow Test (break at 2016)

Tests whether the slope and intercept of %Republican over time differ before vs after 2016.

| Industry | Role | F-stat | p-value | Significant? |
|----------|------|:-:|:-:|:-:|
| Oil/Energy | Scientists | 10.11 | 0.0011 | **YES** |
| Oil/Energy | Executives | 0.35 | 0.7119 | no |
| Tech | Scientists | 4.27 | 0.0304 | **YES** |
| Tech | Executives | 0.51 | 0.6094 | no |
| Finance | Scientists | 0.98 | 0.4018 | no |
| Finance | Executives | 0.31 | 0.7366 | no |
| Defense | Scientists | 0.90 | 0.4252 | no |
| Defense | Executives | 0.08 | 0.9279 | no |
| Pharma | Scientists | 0.37 | 0.6965 | no |
| Pharma | Executives | 0.72 | 0.4986 | no |
| Automotive | Scientists | 0.39 | 0.6812 | no |
| Automotive | Executives | 0.34 | 0.7171 | no |

**Key finding**: If the break is significant for Scientists but not Executives, that's evidence of a role-specific structural change.

- Scientists with significant break: 2/6
- Executives with significant break: 0/6

## Unknown Breakpoint Search

Data-driven search for the year that maximizes the Chow F-statistic.

| Industry | Scientists Break | Executives Break |
|----------|:-:|:-:|
| Oil/Energy | 2016 | 2011 |
| Tech | 2007 | 2018 |
| Finance | 2012 | 2010 |
| Defense | 2013 | 2010 |
| Pharma | 2006 | 2010 |
| Automotive | 2012 | 2021 |

**Interpretation**: If the data-driven breakpoint for Scientists clusters around 2016-2017 across multiple industries, that confirms the a priori choice of 2016 is data-supported.
