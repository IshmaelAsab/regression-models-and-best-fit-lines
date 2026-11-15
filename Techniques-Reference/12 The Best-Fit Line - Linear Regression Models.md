# 12 The Best-Fit Line - Linear Regression Models

This note maps each SQL pattern in `Code Pattern - 12.sql` to the chapter narrative in `12 The Best-Fit Line_ Linear Regression Models.mhtml`.

Notes:
- `Code Pattern 6` appears to contain a copy/paste error in the source SQL file. The `GROUP BY` line is not valid SQL Server syntax, so I note the intended correction below.

- `Code Pattern 7`, `Code Pattern 8`, and `Code Pattern 10` repeat the same grouped extraction query. In the chapter flow, the same dataset is reused for different Excel tasks around weighted regression and charting.

## Chapter-level concepts carried over from the source

- Linear regression in this chapter is presented as a practical modeling and exploration tool for numeric input/output pairs, not as a proof-heavy statistical treatment.
- The source repeatedly uses Excel trend lines, `LINEST()`, direct formulas, and Solver to make the point that the same regression idea can be explored visually, algebraically, and numerically.
- Moving averages are useful for exposing structure that is hidden by noise, but they are only meaningful when the data is sorted by the X-axis. This matters directly for the Minnesota zip-code example.
- `R2` measures how tightly the data fits a line; it does not prove that a relationship exists, nor does it guarantee that a linear model is the right functional form.
- Weighted linear regression becomes essential when each plotted point represents a group of very different sizes, such as the monthly-fee bubble chart where tiny groups should not count as much as large customer cohorts.
- Multiple regression in SQL is possible for small cases, but the chapter treats it as a proof of concept. Once more predictors are added, coefficient scaling, multicollinearity, and formula complexity make external statistical tooling the better choice.
- The chapter also stresses interpretation discipline: use fitted lines mainly for interpolation within the observed data range, and standardize predictors before comparing coefficient magnitudes across variables.




# Code Pattern 1

## Research question
- How do subscriber starts vary by calendar day in 2004?
- What daily series should be exported to Excel so a 7-day moving average can reveal the underlying start trend?

## What the author wanted or commentary

- This pattern provides the raw daily counts behind Figure 12-6, where the chapter uses a 7-day moving average to smooth weekday/weekend noise.
- The author wanted to show that jagged daily behavior can hide a broader trend and that a moving average is often more useful than raw daily counts.
- In SQL Server, `WHERE YEAR(StartDate) = 2004` is easy to read but not ideal for indexing. A more sargable version is:

```sql
WHERE StartDate >= '20040101' AND StartDate < '20050101'
```

- If you want the moving average directly in SQL Server, aggregate daily starts first in a CTE and then use a window function such as `AVG(numstarts) OVER (ORDER BY StartDate ROWS BETWEEN 3 PRECEDING AND 3 FOLLOWING)`.



### Code block 1
Extracts the daily start counts for subscribers who started in calendar year 2004.

```sql
SELECT StartDate, COUNT(*)
FROM Subscribers
WHERE YEAR(StartDate) = 2004
GROUP BY StartDate
ORDER BY StartDate
```

## Analytical Technique that can be implemented with results from Code Pattern 1

- 7-day, 14-day, or 28-day moving-average trend analysis.
- Day-of-week seasonality analysis.
- Poisson or negative-binomial regression for daily start counts.
- Change-point detection to identify campaign launches or operational shocks.
- Time-series decomposition in Excel or Python to separate trend and weekly seasonality.




# Code Pattern 2

## Research question
- Is there a relationship between the proportion of adults with college education and the proportion of households on public assistance in Minnesota zip codes?
- What raw X/Y data should feed the scatter plot and moving-average exploration?

## What the author wanted or commentary

- This is the raw extract used for the Minnesota ZipCensus example behind Figures 12-7 and 12-8.
- The chapter's point is that the scatter plot does not show an obvious straight-line relationship, but a moving average can still reveal a pattern.
- The author intentionally orders by `zcta5`, which is fine for a scatter plot but problematic for a moving average. The chapter explicitly warns that moving averages are meaningful only when the data is sorted by the X-value.
- In SQL Server, if your goal is the moving-average chart rather than the raw scatter plot, order the data by `pctbachelorsormore` instead of `zcta5` before exporting to Excel.

## The Code

### Code block 1
Pulls the raw Minnesota zip-code pairs used to compare college education and public assistance.

```sql
SELECT zcta5, pctbachelorsormore, pctnumhhpubassist
FROM ZipCensus
WHERE stab = 'MN' AND pctbachelorsormore IS NOT NULL AND
      pctnumhhpubassist IS NOT NULL
ORDER BY zcta5
```

## Analytical Technique that can be implemented with results from Code Pattern 2

- Scatter plots with trend lines.
- LOWESS or LOESS smoothing to capture nonlinear structure.
- Spearman rank correlation if the relationship is monotonic but not linear.
- Quantile binning by education share to compare median assistance rates.
- Cluster analysis to identify different socioeconomic zip-code groupings.




# Code Pattern 3

## Research question
- Is the relationship between college education and public assistance in Minnesota approximately linear?
- What are the slope, intercept, and `R2` for that best-fit line?

## What the author wanted or commentary

- This is the SQL implementation of ordinary least squares for the Minnesota example.
- The chapter's takeaway is that the moving average suggests a pattern, but the very low `R2` indicates the pattern is not well captured by a straight line.
- The query computes the regression by hand using sufficient statistics (`Sx`, `Sy`, `Sxx`, `Sxy`, `Syy`) because SQL Server does not provide a built-in linear regression function.
- This pattern is useful when you want a compact regression summary inside SQL Server, but it becomes cumbersome as soon as you add more predictors.

## The Code

### Code block 1
Calculates slope, intercept, and `R2` for the Minnesota education/public-assistance example.

```sql
SELECT (1.0*n*Sxy - Sx*Sy)/(n*Sxx - Sx*Sx) as beta1,
       (1.0*Sy - Sx*(1.0*n*Sxy - Sx*Sy)/(n*Sxx - Sx*Sx))/n as beta0,
       POWER(1.0*n*Sxy - Sx*Sy, 2)/((n*Sxx-Sx*Sx)*(n*Syy-Sy*Sy)) as r2,
       s.*
FROM (SELECT COUNT(*) as n, SUM(x) as Sx, SUM(y) as Sy,
             SUM(x*x) as Sxx, SUM(x*y) as Sxy, SUM(y*y) as Syy
      FROM (SELECT pctbachelorsormore as x, pctnumhhpubassist as y
            FROM ZipCensus
            WHERE stab = 'MN'
           ) z
     ) s
```

## Analytical Technique that can be implemented with results from Code Pattern 3

- Residual analysis to check whether the linear form is misspecified.
- Piecewise or spline regression if the relationship bends.
- Robust regression to reduce the impact of outlier zip codes.
- Nonparametric smoothing for a better functional form.
- Hypothesis testing on the slope and correlation strength.




# Code Pattern 4

## Research question
- How are product group, full price, and sales frequency related?
- Which price points and product groups dominate observed order-line volume?

## What the author wanted or commentary

- This pattern builds the price-frequency dataset used for the pricing frequency chart in Figure 12-11.
- The author wanted a first-pass visual investigation before narrowing the elasticity question to one comparable product slice.
- The chapter notes that counting order lines is reasonable here, but counting units sold would also be a defensible alternative.
- In SQL Server, if the table is very large, `COUNT_BIG(*)` may be safer than `COUNT(*)` for large aggregations.
- Since the chapter uses log scales in Excel, zero-priced items are excluded with `p.FullPrice > 0`.

## The Code

### Code block 1
Builds a pricing-frequency table by product group and full price.

```sql
SELECT  p.GroupName, p.FullPrice, COUNT(*) as cnt
FROM OrderLines ol JOIN Products p ON ol.ProductId = p.ProductId
WHERE p.FullPrice > 0
GROUP BY p.GroupName, p.FullPrice
ORDER BY cnt DESC
```

## Analytical Technique that can be implemented with results from Code Pattern 4

- Log-log demand visualization by product group.
- Price-frequency histograms or hexbin plots.
- Group-level elasticity comparisons.
- Outlier detection for suspicious price points or misclassified products.
- Clustering of products by price band and observed order frequency.




# Code Pattern 5

## Research question
- For books whose full price is `$20`, what are the monthly average realized prices and monthly sales volumes?
- Is there an approximate linear relationship between monthly average selling price and monthly units sold for that slice of books?

## What the author wanted or commentary

- The first query creates the monthly summary behind Figure 12-12.
- The second query applies the best-fit-line formulas in SQL Server to that monthly summary.
- The chapter uses this example to make price elasticity tangible: lower realized prices often coincide with higher demand, but the relationship is weak and noisy.
- `COUNT(DISTINCT ol.ProductId)` is useful if you also want to know product breadth in each month, but it is not used in the regression itself.
- In real production data, price is not the only driver. Promotions, inventory constraints, merchandising, and seasonality can all distort a pure price-volume regression.

## The Code

### Code block 1
Summarizes monthly sales behavior for books whose list price is `$20`.

```sql
SELECT YEAR(OrderDate) as year, MONTH(OrderDate) as mon,
       COUNT(DISTINCT ol.ProductId) as numprods,
       AVG(ol.UnitPrice) as avgprice, SUM(ol.NumUnits) as numunits
FROM Orders o JOIN
     OrderLines ol
     ON o.OrderId = ol.OrderId JOIN
     Products p
     ON ol.productid = p.productid
WHERE p.GroupName = 'BOOK' and p.FullPrice = 20
GROUP BY YEAR(OrderDate), MONTH(OrderDate)
ORDER BY year, mon
```

### Code block 2
Calculates the slope, intercept, and `R2` for monthly average price versus monthly units sold.

```sql
SELECT (1.0*n*Sxy - Sx*Sy)/(n*Sxx - Sx*Sx) as beta1,
       (1.0*Sy - Sx*(1.0*n*Sxy - Sx*Sy)/(n*Sxx - Sx*Sx))/n as beta0,
       POWER(1.0*n*Sxy - Sx*Sy, 2)/((n*Sxx-Sx*Sx)*(n*Syy-Sy*Sy)) as R2
FROM (SELECT COUNT(*) as n, SUM(x) as Sx, SUM(y) as Sy,
             SUM(x*x) as Sxx, SUM(x*y) as Sxy, SUM(y*y) as Syy
      FROM (SELECT YEAR(orderdate) as year, MONTH(orderdate) as mon,
                   AVG(UnitPrice) as x, 1.0*SUM(ol.NumUnits) as y
            FROM Orders o JOIN
                 OrderLines ol
                 ON o.OrderId = ol.OrderId JOIN
                 Products p
                 ON ol.ProductId = p.ProductId
            WHERE p.GroupName = 'BOOK' and p.FullPrice = 20
            GROUP BY YEAR(OrderDate), MONTH(OrderDate)
           ) ym
     ) s
```

## Analytical Technique that can be implemented with results from Code Pattern 5

- Log-log elasticity modeling for percent-change interpretation.
- Time-series regression with month or season dummies.
- Promotion-effect modeling if campaign flags are available.
- Inventory-constrained demand modeling.
- Residual-based identification of unusual months worth business review.




# Code Pattern 6

## Research question
- When monthly book observations are ranked by model-predicted demand, how do actual and expected sales compare across deciles?
- Does the price-elasticity model produce a useful scoring/ranking, even if the linear fit is weak?

## What the author wanted or commentary

- This pattern is the SQL analog of the chapter's average value chart discussion for Figure 12-13.
- The idea is not to improve the model but to evaluate it. The months are scored with the best-fit line, grouped into deciles, and then compared on actual versus expected sales.
- This is useful because a low `R2` sometimes still hides a directional ranking signal, while a decile chart shows where the model systematically over- or under-predicts.
- The source SQL file has a malformed `GROUP BY` line. For SQL Server, the intended grouping is almost certainly just `GROUP BY exp_decile`.
- `PARTITION BY NULL` is legal in some engines but unnecessary in SQL Server. `NTILE(10) OVER (ORDER BY x*beta1+beta0 DESC)` is cleaner.

## The Code

### Code block 1
Scores each monthly observation using the fitted line, bins the observations into expected-value deciles, and compares actual versus expected demand by decile.

```sql
WITH ym AS (
      SELECT YEAR(orderdate) as year, MONTH(orderdate) as mon,
             AVG(UnitPrice) as x, 1.0*SUM(ol.NumUnits) as y
      FROM Orders o JOIN
           OrderLines ol
           ON o.OrderId = ol.OrderId JOIN
           Products p
           ON ol.ProductId = p.ProductId
      WHERE p.GroupName = 'BOOK' and p.FullPrice = 20
      GROUP BY YEAR(OrderDate), MONTH(OrderDate)
     ),
     model AS (
      SELECT (1.0*n*Sxy - Sx*Sy)/(n*Sxx - Sx*Sx) as beta1,
             (1.0*Sy - Sx*(1.0*n*Sxy - Sx*Sy)/(n*Sxx - Sx*Sx))/n as beta0,
             POWER(1.0*n*Sxy - Sx*Sy, 2)/((n*Sxx-Sx*Sx)*(n*Syy-Sy*Sy)) as R2
      FROM (SELECT COUNT(*) as n, SUM(x) as Sx, SUM(y) as Sy,
                   SUM(x*x) as Sxx, SUM(x*y) as Sxy, SUM(y*y) as Syy
            FROM ym
           ) s
     )
SELECT exp_decile, COUNT(*) as nummonths, AVG(x) as avg_x, AVG(y) as avg_y, AVG(exp_val) as expected_val
FROM (SELECT ym.*,
             x*beta1+beta0 as exp_val,
             NTILE(10) OVER (ORDER BY x*beta1+beta0 DESC) as exp_decile
      FROM ym CROSS JOIN model
     ) scored
GROUP BY exp_decile
ORDER BY exp_decile
```

## Analytical Technique that can be implemented with results from Code Pattern 6

- Decile or ventile lift charts.
- Calibration plots for expected versus actual numeric outcomes.
- Bias analysis by score band.
- Nonlinear model comparison against the linear baseline.
- Out-of-sample validation using train/test or rolling monthly holdouts.





# Code Pattern 7

## Research question
- Is there a relationship between the initial monthly fee and the proportion of customers who stop during the first year?
- What grouped data is needed for the bubble chart where bubble size represents the number of subscribers?

## What the author wanted or commentary

- This query provides the grouped data behind Figure 12-14.
- The chapter uses the bubble chart to show why an ordinary best-fit line can be misleading when groups are very different sizes.
- The `StopType IS NOT NULL` condition makes the stop-rate definition explicit and is safer if active customers still exist in the source table.
- This is a raw grouped extract, not yet a weighted regression.

## The Code

### Code block 1
Aggregates subscriber cohorts by starting monthly fee and computes the first-year stop rate and group size.

```sql
SELECT MonthlyFee,
       AVG(CASE WHEN tenure < 365 AND StopType IS NOT NULL THEN 1.0
                ELSE 0 END) as stoprate,
       COUNT(*) as numsubs
FROM Subscribers
WHERE StartDate BETWEEN '2004-01-01' and '2005-12-31'
GROUP BY MonthlyFee
ORDER BY MonthlyFee
```

## Analytical Technique that can be implemented with results from Code Pattern 7

- Bubble charts with confidence bands.
- Wilson or Agresti-Coull intervals for stop-rate uncertainty by fee band.
- Logistic regression at the subscriber level.
- Survival analysis using time-to-stop rather than a first-year flag.
- Support-threshold filtering for unstable tiny groups.





# Code Pattern 8

## Research question
- Using the same monthly-fee grouped dataset, how should the analyst prepare the weighted-regression example and the supporting Excel tables?
- How can the stop-rate table be reused for filtering or for weighted calculations without changing the base extract?

## What the author wanted or commentary

- The SQL text is identical to Code Pattern 7, and that matches the chapter flow: the same grouped data is reused for Table 12-5 and for the weighted-regression setup.
- In other words, the pattern is less about new logic and more about reusing the grouped dataset for the next analytical step.
- In SQL Server, this is a good candidate for a temp table or CTE so the grouped result is materialized once and reused.
- If you intend to compare many variations, storing this grouped extract in a staging table will avoid recomputing it repeatedly.

## The Code

### Code block 1
Reuses the same grouped stop-rate dataset for downstream weighted-regression work.

```sql
SELECT MonthlyFee,
       AVG(CASE WHEN tenure < 365 AND StopType IS NOT NULL THEN 1.0
                ELSE 0 END) as stoprate,
       COUNT(*) as numsubs
FROM Subscribers
WHERE StartDate BETWEEN '2004-01-01' and '2005-12-31'
GROUP BY MonthlyFee
ORDER BY MonthlyFee
```

## Analytical Technique that can be implemented with results from Code Pattern 8

- Sensitivity testing with minimum-group-size thresholds.
- Weighted least squares.
- Bayesian or empirical-Bayes smoothing of noisy stop rates.
- Bootstrap confidence intervals for fee-band stop rates.
- Chart overlays showing how filtering changes the apparent relationship.




# Code Pattern 9

## Research question
- When monthly-fee groups are weighted by the number of subscribers in each group, what is the best-fit relationship between monthly fee and first-year stop rate?
- How much does weighting change the slope and `R2` compared with the unweighted view?

## What the author wanted or commentary

- This is the SQL implementation of weighted linear regression from the weighted-regression section.
- The key idea is that each grouped point contributes proportionally to its customer count rather than counting every monthly-fee bucket equally.
- This is much more faithful to the business question because tiny groups should not have the same influence as fee points with hundreds of thousands of customers.
- Note an important consistency issue: this pattern uses `tenure < 364` and omits `StopType IS NOT NULL`, while Patterns 7, 8, and 10 use `tenure < 365 AND StopType IS NOT NULL`. Align the stop definition before comparing outputs across patterns.

## The Code

### Code block 1
Calculates a weighted best-fit line where each monthly-fee group is weighted by its subscriber count.

```sql
SELECT (1.0*n*Sxy - Sx*Sy)/(n*Sxx - Sx*Sx) as beta1,
       (1.0*Sy - Sx*(1.0*n*Sxy - Sx*Sy)/(n*Sxx - Sx*Sx))/n as beta0,
       (POWER(1.0*n*Sxy - Sx*Sy, 2)/((n*Sxx-Sx*Sx)*(n*Syy-Sy*Sy))
       )as Rsquare
FROM (SELECT SUM(cnt) as n, SUM(x*cnt) as Sx, SUM(y*cnt) as Sy,
             SUM(x*x*cnt) as Sxx, SUM(x*y*cnt) as Sxy, SUM(y*y*cnt) as Syy
      FROM (SELECT MonthlyFee as x,
                   AVG(CASE WHEN tenure < 364 THEN 1.0 ELSE 0 END) as y,
                   COUNT(*) as cnt
            FROM Subscribers
            WHERE StartDate BETWEEN '2004-01-01' AND '2005-12-31'
            GROUP BY MonthlyFee
           ) xy
     ) s
```

## Analytical Technique that can be implemented with results from Code Pattern 9

- Weighted least squares diagnostics.
- Scenario analysis for fee increases and expected stop-rate lift.
- Calibration against observed weighted averages.
- Subgroup weighted regressions by acquisition source, geography, or cohort.
- Comparison with individual-level logistic or survival models.




# Code Pattern 10

## Research question
- What grouped monthly-fee table should be reused when plotting the weighted best-fit line back onto the chart?
- How do we keep the charting dataset separate from the regression arithmetic itself?

## What the author wanted or commentary

- This is the same grouped dataset as Patterns 7 and 8, reused again for the weighted-best-fit-line chart discussion.
- In the chapter, the analyst calculates expected values from the weighted model and then overlays that line on top of the bubble chart. Reusing the grouped base table makes that easy.
- Because the query is identical, the main SQL Server improvement is organizational: compute once, reuse many times.
- If you are automating this workflow, create a temp table with `MonthlyFee`, `stoprate`, and `numsubs`, then add expected values from the weighted model in a second step.

## The Code

### Code block 1
Provides the base grouped dataset used for charting and for overlaying model-based expected stop rates.

```sql
SELECT MonthlyFee,
       AVG(CASE WHEN tenure < 365 AND StopType IS NOT NULL THEN 1.0
                ELSE 0 END) as stoprate,
       COUNT(*) as numsubs
FROM Subscribers
WHERE StartDate BETWEEN '2004-01-01' and '2005-12-31'
GROUP BY MonthlyFee
ORDER BY MonthlyFee
```

## Analytical Technique that can be implemented with results from Code Pattern 10

- Bubble chart with weighted fitted line overlay.
- Expected-versus-actual charting for fee bands.
- Dashboard scorecards for fee changes and churn risk.
- Residual plots by monthly-fee bucket.
- What-if simulation using fitted values from Pattern 9.




# Code Pattern 11

## Research question
- How is order penetration by zip code related to household median income, public assistance, and college education?
- What modeling table should be created before investigating each predictor separately or building a multiple regression?

## What the author wanted or commentary

- This pattern creates the zip-level modeling table used for the multiple-regression part of the chapter.
- The dependent variable is `pen`, defined as `numorders / tothhs`, which is a penetration-style measure.
- The chapter explicitly restricts the data to zip codes with at least 1,000 households and at least one order.
- That means the analysis is conditional on observed order activity. If you want all zip codes, including zero-order markets, use a left join and `COALESCE(numorders, 0)`.
- The `1.0` multiplier correctly forces floating-point division in SQL Server.

## The Code

### Code block 1
Builds the penetration modeling table with one target variable and three candidate predictors.

```sql
SELECT o.zipcode, numorders * 1.0/tothhs as pen,
       medianhhinc, pctnumhhpubassist, pctbachelorsormore
FROM ZipCensus zc JOIN
     (SELECT ZipCode, COUNT(*) as numorders
      FROM Orders o
      GROUP BY ZipCode
     ) o
     ON zc.zcta5 = o.ZipCode
WHERE tothhs >= 1000
```

## Analytical Technique that can be implemented with results from Code Pattern 11

- One-variable regressions for each predictor.
- Standardized-coefficient comparison.
- Correlation matrix and multicollinearity checks.
- Geographic mapping of residuals or penetration hot spots.
- Clustering zip codes into market archetypes.




# Code Pattern 12

## Research question
- Can product penetration be modeled in SQL using two input variables, `MedianHHInc` and `PctBachelorsOrMore`?
- Does a two-variable model improve explanatory power over the one-variable regressions?

## What the author wanted or commentary

- This pattern demonstrates multiple regression in SQL by explicitly solving the matrix algebra for two predictors.
- The chapter treats this more as a proof of concept than as a recommended production method. It works, but it is complicated and error-prone.
- The chapter also notes that the coefficient on `MedianHHInc` looks like zero largely because the variable is not standardized. Standardizing predictors before regression makes coefficient magnitudes much easier to interpret.
- In SQL Server, this query is a good candidate for validation against Excel, R, Python, or a statistics package because even a small copy error changes the result.
- If you want to go beyond two predictors, SQL Server is not the right place to hand-code the algebra. Move the modeling step to a statistics tool.

## The Code

### Code block 1
Calculates a two-variable multiple regression for zip-code penetration using median household income and education share.

```sql
WITH xy as (
      SELECT o.ZipCode, numorders * 1.0/tothhs as y,
             cast(medianhhinc as float) as x1, pctbachelorsormore as x2
      FROM ZipCensus zc JOIN
           (SELECT ZipCode, COUNT(*) as numorders
            FROM Orders o
            GROUP BY ZipCode
           ) o
           ON zc.zcta5 = o.ZipCode
      WHERE tothhs >= 1000
     )
SELECT beta0, beta1, beta2,
       (1-(Syy-2*(beta1*Sx1y+beta2*Sx2y+beta0*Sy) +
        beta1*beta1*Sx1x1+beta2*beta2*Sx2x2+beta0*beta0*n +
        2*(beta1*beta2*Sx1x2+beta1*beta0*Sx1+beta2*beta0*Sx2))/
       (Syy-Sy*Sy/n)) as rsquare
FROM (SELECT (a11*Sy+a12*Sx1y+a13*Sx2y)/det as beta0,
             (a21*Sy+a22*Sx1y+a23*Sx2y)/det as beta1,
             (a31*Sy+a32*Sx1y+a33*Sx2y)/det as beta2, s.*
      FROM (SELECT (n*(Sx1x1*Sx2x2-Sx1x2*Sx1x2) -
                    Sx1*(Sx1*Sx2x2-Sx1x2*Sx2) +
                    Sx2*(Sx1*Sx1x2-Sx1x1*Sx2)) as det,
                   (Sx1x1*Sx2x2-Sx1x2*Sx1x2) as a11,
                   (Sx2*Sx1x2-Sx1*Sx2x2) as a12,
                   (Sx1*Sx1x2-Sx2*Sx1x1) as a13,
                   (Sx1x2*Sx2-Sx1*Sx2x2) as a21,
                   (n*Sx2x2-Sx2*Sx2) as a22, (Sx2*Sx1-n*Sx1x2) as a23,
                   (Sx1*Sx1x2-Sx1x1*Sx2) as a31,
                   (Sx1*Sx2-n*Sx1x2) as a32,
                   (n*Sx1x1-Sx1*Sx1) as a33,
                   s.*
            FROM (SELECT COUNT(*) as n, SUM(x1) as Sx1, SUM(x2) as Sx2,
                         SUM(y) as Sy, SUM(x1*x1) as Sx1x1,
                         SUM(x1*x2) as Sx1x2, SUM(x2*x2) as Sx2x2,
                         SUM(x1*y) as Sx1y, SUM(x2*y) as Sx2y,
                         SUM(y*y) as Syy
                  FROM xy
                 ) s
            ) s
      ) s
```

## Analytical Technique that can be implemented with results from Code Pattern 12

- Standardized multiple regression.
- Forward selection or stepwise variable screening.
- Variance inflation factor analysis for multicollinearity.
- Principal-components regression if predictors are correlated.
- Ridge or lasso regression outside SQL Server for more stable coefficients.
