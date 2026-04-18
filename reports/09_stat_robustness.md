# Statistical Analysis 4: Robustness Checks

## Average Donation Size

If executives donate much larger amounts, the dollar-weighted %Republican could be driven by a few large donations rather than broad support.

| Industry | Scientists Avg $ | Executives Avg $ | Ratio (Exe/Sci) |
|----------|:-:|:-:|:-:|
| Oil/Energy | $20 | $40 | 2.0x |
| Tech | $79 | $106 | 1.3x |
| Finance | $45 | $56 | 1.3x |
| Defense | $15 | $20 | 1.3x |
| Pharma | $32 | $15 | 0.5x |
| Automotive | $6 | $17 | 2.9x |

**Interpretation**: If the ratio is large (>3x), the dollar-weighted metric overweights executive preferences. A count-based replication would help.

## Extensive Margin (Donation Counts)

The post-2016 explosion in donation counts is a major data feature. Online platforms (ActBlue, WinRed) dramatically lowered the barrier to donating, especially for small-dollar Democratic donors.

| Industry | Year | Sci N | Exe N | Sci/Exe Ratio |
|----------|------|:-:|:-:|:-:|
| Oil/Energy | 2012 | 1,092 | 1,269 | 0.9x |
| Oil/Energy | 2016 | 8,416 | 10,990 | 0.8x |
| Oil/Energy | 2020 | 17,639 | 14,371 | 1.2x |
| Oil/Energy | 2024 | 10,821 | 15,606 | 0.7x |
| Tech | 2012 | 3,852 | 3,193 | 1.2x |
| Tech | 2016 | 32,176 | 14,438 | 2.2x |
| Tech | 2020 | 147,011 | 33,445 | 4.4x |
| Tech | 2024 | 54,024 | 25,863 | 2.1x |
| Finance | 2012 | 234 | 4,362 | 0.1x |
| Finance | 2016 | 1,426 | 29,776 | 0.0x |
| Finance | 2020 | 6,961 | 34,843 | 0.2x |
| Finance | 2024 | 3,258 | 24,483 | 0.1x |
| Defense | 2012 | 2,106 | 1,377 | 1.5x |
| Defense | 2016 | 36,919 | 20,930 | 1.8x |
| Defense | 2020 | 86,324 | 40,653 | 2.1x |
| Defense | 2024 | 51,146 | 42,141 | 1.2x |
| Pharma | 2012 | 608 | 2,750 | 0.2x |
| Pharma | 2016 | 4,508 | 28,239 | 0.2x |
| Pharma | 2020 | 17,508 | 40,261 | 0.4x |
| Pharma | 2024 | 8,095 | 33,799 | 0.2x |
| Automotive | 2012 | 177 | 1,198 | 0.1x |
| Automotive | 2016 | 7,960 | 5,647 | 1.4x |
| Automotive | 2020 | 15,963 | 7,251 | 2.2x |
| Automotive | 2024 | 14,547 | 16,019 | 0.9x |

## Figures
- `stat_avg_donation_size.png` - Average donation size over time
- `stat_donation_count.png` - Number of donations over time (log scale)
