# Statistical Analysis 2: Panel Regression

## Setup
- Unit of observation: industry-year-role cell
- Sample: 255 observations from 6 core industries
- Years: 2003-2024
- Minimum N per cell: 50
- Weights: number of donations (WLS)

## Key Variables
- `scientist`: 1 if Scientists/Engineers, 0 if Executives
- `post2016`: 1 if year >= 2017
- `sci_x_post`: interaction (the DiD estimate: did the gap widen after 2016?)
- `year_c`: year centered at 2015
- `sci_x_year`: annual divergence rate
- `industry_lean`: avg executive %Rep (industry political orientation)
- `sci_x_post_x_lean`: triple interaction (did the gap grow more in R-leaning industries?)

## Regression Table

| Variable | M1: Baseline | M2: Industry FE | M3: Ind+Year FE | M4: Trend | M5: Triple |
|---|---|---|---|---|---|
| `scientist` | -0.2324*** (0.0549) | -0.1987*** (0.0314) | -0.1864*** (0.0291) | -0.1702*** (0.0218) | -0.5584*** (0.1238) |
| `post2016` | -0.0472 (0.0368) | -0.0399 (0.0205) | -- | -- | -0.1598 (0.1919) |
| `sci_x_post` | -0.0243 (0.0606) | -0.0163 (0.0335) | -0.0191 (0.0312) | -- | +0.0287 (0.1343) |
| `year_c` | -- | -- | -- | -0.0029 (0.0021) | -- |
| `sci_x_year` | -- | -- | -- | -0.0092* (0.0036) | -- |
| `sci_x_lean` | -- | -- | -- | -- | +0.7370** (0.2444) |
| `sci_x_post_x_lean` | -- | -- | -- | -- | -0.0949 (0.2651) |
| N | 255 | 255 | 255 | 255 | 255 |
| R-squared | 0.336 | 0.803 | 0.851 | 0.811 | 0.514 |
| Industry FE | No | Yes | Yes | Yes | Yes |
| Year FE | No | No | Yes | No | Yes |

*Significance: \*p<0.05, \*\*p<0.01, \*\*\*p<0.001*

## Key Results

1. **Headline (Model 3)**: After controlling for industry and year fixed effects, the scientist-executive gap widened by **-1.9%** after 2016 (p = 0.5415).

2. **Baseline gap**: Scientists are **-18.6%** more Democratic than executives in the pre-2016 period (p = 0.0000).

3. **Annual divergence (Model 4)**: The gap widens by **-0.92% per year** (p = 0.0112).

4. **Triple interaction (Model 5)**: The post-2016 gap widening is not significantly different by industry lean (coef = -0.0949, p = 0.7207).

