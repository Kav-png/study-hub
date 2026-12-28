#!/usr/bin/env python3
"""Deterministic builder for the GARP 2027 FRM Part I study cockpit (curriculum.json + study_notes.json).

Zero external dependencies, zero emojis. Run directly or via SubjectRegistry rebuild.
"""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
DATA_DIR = HERE / "data"
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from book1_notes import BOOK1_CHAPTER_NOTES

BENCHPREP_BASE_URL = "https://garplearning.benchprep.com/app/frm27"
BENCHPREP_PLAN_URL = f"{BENCHPREP_BASE_URL}#study-plan/structured"

DOMAINS: list[dict[str, Any]] = [
    {
        "id": "domain-frm",
        "code": "frm",
        "title": "Foundations of Risk Management",
        "weight_label": "20%",
        "weight": 20,
        "weight_min": 20,
        "weight_max": 20,
        "icon": "shield",
        "lp_id": "lp-01",
        "lp_title": "Book 1: Foundations of Risk Management",
    },
    {
        "id": "domain-qa",
        "code": "qa",
        "title": "Quantitative Analysis",
        "weight_label": "20%",
        "weight": 20,
        "weight_min": 20,
        "weight_max": 20,
        "icon": "activity",
        "lp_id": "lp-02",
        "lp_title": "Book 2: Quantitative Analysis",
    },
    {
        "id": "domain-fmp",
        "code": "fmp",
        "title": "Financial Markets and Products",
        "weight_label": "30%",
        "weight": 30,
        "weight_min": 30,
        "weight_max": 30,
        "icon": "layers",
        "lp_id": "lp-03",
        "lp_title": "Book 3: Financial Markets and Products",
    },
    {
        "id": "domain-vrm",
        "code": "vrm",
        "title": "Valuation and Risk Models",
        "weight_label": "30%",
        "weight": 30,
        "weight_min": 30,
        "weight_max": 30,
        "icon": "trending-up",
        "lp_id": "lp-04",
        "lp_title": "Book 4: Valuation and Risk Models",
    },
]

OBJECTIVES_META: list[dict[str, Any]] = [
    {"id": "obj-frm-gov-capm", "domain_id": "domain-frm", "title": "Building Blocks, Governance, Credit Transfer, CAPM & APT"},
    {"id": "obj-frm-erm-crises", "domain_id": "domain-frm", "title": "Data Aggregation, ERM, Financial Disasters, 2007-2009 Crisis & Code of Conduct"},
    {"id": "obj-qa-prob", "domain_id": "domain-qa", "title": "Probability, Random Variables & Sample Moments"},
    {"id": "obj-qa-reg", "domain_id": "domain-qa", "title": "Hypothesis Testing & Linear Regression Diagnostics"},
    {"id": "obj-qa-ts-ml", "domain_id": "domain-qa", "title": "Time Series, Volatility, Simulation & Machine Learning"},
    {"id": "obj-fmp-inst", "domain_id": "domain-fmp", "title": "Financial Institutions, Funds, Derivatives & Clearing"},
    {"id": "obj-fmp-fwd", "domain_id": "domain-fmp", "title": "Futures Hedging, FX Parity & Forward/Commodity Pricing"},
    {"id": "obj-fmp-opt", "domain_id": "domain-fmp", "title": "Options Markets, Put-Call Parity, Strategies & Exotics"},
    {"id": "obj-fmp-fi-swaps", "domain_id": "domain-fmp", "title": "Interest Rates, Corporate Bonds, MBS, Rate Futures & Swaps"},
    {"id": "obj-vrm-var", "domain_id": "domain-vrm", "title": "Financial Risk Measures, VaR & Volatility Models"},
    {"id": "obj-vrm-credit-op", "domain_id": "domain-vrm", "title": "Credit Ratings, Country Risk, Credit Capital, Op Risk & Stress Testing"},
    {"id": "obj-vrm-val", "domain_id": "domain-vrm", "title": "Fixed-Income Valuation, Duration/KR01, Binomial Trees, BSM & Greeks"},
]

# BenchPrep GARP Learning (frm27#study-plan/structured) estimated time & overview links
BENCHPREP_CHAPTER_META: dict[str, dict[str, str]] = {
    "FRM-1": {"estimated_time": "30-60 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4108163/chapter-1-learning-objectives"},
    "FRM-2": {"estimated_time": "30-60 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4108283/chapter-2-learning-objectives"},
    "FRM-3": {"estimated_time": "30-60 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4108383/chapter-3-learning-objectives"},
    "FRM-4": {"estimated_time": "15-30 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4108483/chapter-4-learning-objectives"},
    "FRM-5": {"estimated_time": "15-30 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4108543/chapter-5-learning-objectives"},
    "FRM-6": {"estimated_time": "< 15 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4108613/chapter-6-learning-objectives"},
    "FRM-7": {"estimated_time": "15-30 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4108663/chapter-7-learning-objectives"},
    "FRM-8": {"estimated_time": "30-60 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4108763/chapter-8-learning-objectives"},
    "FRM-9": {"estimated_time": "30-60 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4108863/chapter-9-learning-objectives"},
    "FRM-10": {"estimated_time": "15-30 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4108983/chapter-10-learning-objectives"},
    "FRM-11": {"estimated_time": "< 15 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4109093/chapter-11-learning-objectives"},
    "QA-1": {"estimated_time": "15-30 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4109143/chapter-1-learning-objectives-1"},
    "QA-2": {"estimated_time": "15-30 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4109213/chapter-2-learning-objectives-1"},
    "QA-3": {"estimated_time": "30-60 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4109313/chapter-3-learning-objectives-1"},
    "QA-4": {"estimated_time": "30-60 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4109373/chapter-4-learning-objectives-1"},
    "QA-5": {"estimated_time": "30-60 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4109463/chapter-5-learning-objectives-1"},
    "QA-6": {"estimated_time": "30-60 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4109563/chapter-6-learning-objectives-1"},
    "QA-7": {"estimated_time": "30-60 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4109623/chapter-7-learning-objectives-1"},
    "QA-8": {"estimated_time": "30-60 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4109733/chapter-8-learning-objectives-1"},
    "QA-9": {"estimated_time": "30-60 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4109823/chapter-9-learning-objectives-1"},
    "QA-10": {"estimated_time": "30-60 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4109923/chapter-10-learning-objectives-1"},
    "QA-11": {"estimated_time": "30-60 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4110073/chapter-11-learning-objectives-1"},
    "QA-12": {"estimated_time": "15-30 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4110183/chapter-12-learning-objectives"},
    "QA-13": {"estimated_time": "30-60 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4110263/chapter-13-learning-objectives"},
    "QA-14": {"estimated_time": "30-60 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4110343/chapter-14-learning-objectives"},
    "QA-15": {"estimated_time": "30-60 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4110463/chapter-15-learning-objectives"},
    "FMP-1": {"estimated_time": "30-60 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4110583/chapter-1-learning-objectives-2"},
    "FMP-2": {"estimated_time": "30-60 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4110673/chapter-2-learning-objectives-2"},
    "FMP-3": {"estimated_time": "30-60 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4110783/chapter-3-learning-objectives-2"},
    "FMP-4": {"estimated_time": "15-30 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4110863/chapter-4-learning-objectives-2"},
    "FMP-5": {"estimated_time": "30-60 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4110953/chapter-5-learning-objectives-2"},
    "FMP-6": {"estimated_time": "15-30 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4111023/chapter-6-learning-objectives-2"},
    "FMP-7": {"estimated_time": "15-30 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4111113/chapter-7-learning-objectives-2"},
    "FMP-8": {"estimated_time": "30-60 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4111243/chapter-8-learning-objectives-2"},
    "FMP-9": {"estimated_time": "15-30 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4111343/chapter-9-learning-objectives-2"},
    "FMP-10": {"estimated_time": "15-30 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4111443/chapter-10-learning-objectives-2"},
    "FMP-11": {"estimated_time": "15-30 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4111553/chapter-11-learning-objectives-2"},
    "FMP-12": {"estimated_time": "15-30 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4111643/chapter-12-learning-objectives-1"},
    "FMP-13": {"estimated_time": "15-30 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4111743/chapter-13-learning-objectives-1"},
    "FMP-14": {"estimated_time": "15-30 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4111813/chapter-14-learning-objectives-1"},
    "FMP-15": {"estimated_time": "15-30 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4111883/chapter-15-learning-objectives-1"},
    "FMP-16": {"estimated_time": "30-60 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4111953/chapter-16-learning-objectives"},
    "FMP-17": {"estimated_time": "30-60 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4112093/chapter-17-learning-objectives"},
    "FMP-18": {"estimated_time": "30-60 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4112213/chapter-18-learning-objectives"},
    "FMP-19": {"estimated_time": "15-30 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4112303/chapter-19-learning-objectives"},
    "FMP-20": {"estimated_time": "30-60 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4112383/chapter-20-learning-objectives"},
    "VRM-1": {"estimated_time": "15-30 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4112483/chapter-1-learning-objectives-3"},
    "VRM-2": {"estimated_time": "15-30 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4112573/chapter-2-learning-objectives-3"},
    "VRM-3": {"estimated_time": "15-30 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4112723/chapter-3-learning-objectives-3"},
    "VRM-4": {"estimated_time": "30-60 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4112833/chapter-4-learning-objectives-3"},
    "VRM-5": {"estimated_time": "15-30 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4112973/chapter-5-learning-objectives-3"},
    "VRM-6": {"estimated_time": "30-60 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4113063/chapter-6-learning-objectives-3"},
    "VRM-7": {"estimated_time": "30-60 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4113183/chapter-7-learning-objectives-3"},
    "VRM-8": {"estimated_time": "30-60 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4113283/chapter-8-learning-objectives-3"},
    "VRM-9": {"estimated_time": "15-30 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4113403/chapter-9-learning-objectives-3"},
    "VRM-10": {"estimated_time": "15-30 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4113513/chapter-10-learning-objectives-3"},
    "VRM-11": {"estimated_time": "15-30 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4113633/chapter-11-learning-objectives-3"},
    "VRM-12": {"estimated_time": "15-30 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4113723/chapter-12-learning-objectives-2"},
    "VRM-13": {"estimated_time": "15-30 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4113833/chapter-13-learning-objectives-2"},
    "VRM-14": {"estimated_time": "30-60 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4113943/chapter-14-learning-objectives-2"},
    "VRM-15": {"estimated_time": "30-60 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4114043/chapter-15-learning-objectives-2"},
    "VRM-16": {"estimated_time": "30-60 min", "url": f"{BENCHPREP_BASE_URL}#read/study_task/4114173/chapter-16-learning-objectives-1"},
}

# Each chapter tuple/dict preserves verbatim 2027 GARP Learning Objectives
CHAPTERS: list[dict[str, Any]] = [
    # --- BOOK 2: QUANTITATIVE ANALYSIS (QA-1..QA-15) ---
    {
        "code": "QA-1", "domain_id": "domain-qa", "obj_id": "obj-qa-prob", "icon": "compass",
        "title": "Fundamentals of Probability", "week": "Week 1", "style": "quant", "study_days": 1,
        "calc": "Use memory registers (STO/RCL) for multi-branch Bayes' rule denominators.",
        "focus": "Distinguish unconditional independence vs conditional independence and keep Bayes' theorem priors straight.",
        "trap": "Assuming mutually exclusive events are independent (mutually exclusive nonzero events are strongly dependent).",
        "los": [
            "Describe an event and an event space.",
            "Describe independent events and mutually exclusive events.",
            "Explain the difference between independent events and conditionally independent events.",
            "Calculate the probability of an event for a discrete probability function.",
            "Define, describe, and calculate a conditional probability.",
            "Differentiate between conditional and unconditional probabilities.",
            "Explain and apply Bayes' rule.",
        ],
    },
    {
        "code": "QA-2", "domain_id": "domain-qa", "obj_id": "obj-qa-prob", "icon": "activity",
        "title": "Random Variables", "week": "Week 1", "style": "quant", "study_days": 1,
        "calc": "Practice computing E[X] and Var(X) = E[X^2] - (E[X])^2 cleanly without rounding early.",
        "focus": "Track how linear transformations Y = aX + b shift mean, variance, skewness, kurtosis, median, and IQR.",
        "trap": "Forgetting that multiplying X by negative a flips the sign of skewness while leaving kurtosis unchanged.",
        "los": [
            "Describe and differentiate a probability mass function from a cumulative distribution function and explain the relationship between these two.",
            "Describe and apply the concept of a mathematical expectation of a random variable.",
            "Describe the four common population moments.",
            "Explain the differences between a probability mass function and a probability density function.",
            "Describe the quantile function and quantile-based estimators.",
            "Explain the effect of a linear transformation of a random variable on the mean, variance, standard deviation, skewness, kurtosis, median, and interquartile range.",
        ],
    },
    {
        "code": "QA-3", "domain_id": "domain-qa", "obj_id": "obj-qa-prob", "icon": "activity",
        "title": "Common Univariate Random Variables", "week": "Week 1", "style": "quant", "study_days": 1,
        "calc": "Memorize key normal z-scores (1.645, 1.96, 2.326, 2.576) and practice e^x / LN on TI BA II Plus Pro.",
        "focus": "Match each distribution to its risk-management use case (Poisson defaults, lognormal prices, t fat tails) and mixture distributions.",
        "trap": "Confusing normal vs lognormal return inputs when converting continuously compounded returns to price ratios.",
        "los": [
            "Illustrate the key properties and applications of the following distributions: Bernoulli distribution, binomial distribution, Poisson distribution, uniform distribution, normal distribution, lognormal distribution, Chi-squared distribution, Student's t distribution, F distribution, exponential distribution, and the Beta distribution.",
            "Construct mixture distributions, and explain the creation and characteristics of mixture distributions.",
        ],
    },
    {
        "code": "QA-4", "domain_id": "domain-qa", "obj_id": "obj-qa-prob", "icon": "activity",
        "title": "Multivariate Random Variables", "week": "Week 1", "style": "quant", "study_days": 1,
        "calc": "Store weights and covariances in STO 1..3 when computing portfolio variance w1^2 s1^2 + w2^2 s2^2 + 2 w1 w2 Cov.",
        "focus": "Extract marginal/conditional probabilities from a joint matrix and see why zero correlation does not imply independence.",
        "trap": "Assuming Cov(X,Y)=0 implies independence (it only rules out linear dependence), or forgetting the 2*w1*w2*Cov term.",
        "los": [
            "Explain how a probability matrix can be used to express a probability mass function.",
            "Calculate the marginal and conditional distributions of a discrete bivariate random variable.",
            "Explain how the expectation of a function is calculated for a bivariate discrete random variable.",
            "Define covariance and explain what it measures.",
            "Explain the relationship between the covariance and correlation of two random variables, and how these are related to the independence of the two variables.",
            "Explain and illustrate the effects of applying linear transformations on the covariance and correlation between two random variables.",
            "Calculate the variance of a weighted sum of two random variables.",
            "Calculate the conditional expectation of a component of a bivariate random variable.",
            "Describe the features of an independent and identically distributed (iid) sequence of random variables.",
            "Explain and illustrate how the iid property simplifies the calculation of the mean and variance of a sum of iid random variables.",
        ],
    },
    {
        "code": "QA-5", "domain_id": "domain-qa", "obj_id": "obj-qa-prob", "icon": "activity",
        "title": "Sample Moments", "week": "Week 1", "style": "quant", "study_days": 1,
        "calc": "Use 2nd DATA + 2nd STAT (1-V / LIN) on TI BA II Plus Pro to verify sample mean, s (n-1), and correlation.",
        "focus": "Distinguish unbiasedness, consistency, and BLUE, and connect LLN/CLT to sample-mean convergence.",
        "trap": "Dividing sample variance by n instead of n-1, or confusing population standard deviation with standard error (s / sqrt(n)).",
        "los": [
            "Estimate the mean, variance, and standard deviation using sample data.",
            "Explain the difference between a population moment and a sample moment.",
            "Differentiate between an estimator and an estimate.",
            "Describe the bias of an estimator and explain what the bias measures.",
            "Explain what is meant by the statement that the mean estimator is BLUE.",
            "Describe the consistency of an estimator and explain the usefulness of this concept.",
            "Explain how the Law of Large Numbers (LLN) and Central Limit Theorem (CLT) apply to the sample mean.",
            "Estimate and interpret the skewness and kurtosis of a random variable.",
            "Estimate quantiles, including the median, using sample data.",
            "Estimate the mean of two variables and apply the CLT.",
            "Estimate the covariance and correlation between two random variables.",
            "Explain how coskewness and cokurtosis are related to skewness and kurtosis.",
        ],
    },
    {
        "code": "QA-6", "domain_id": "domain-qa", "obj_id": "obj-qa-reg", "icon": "target",
        "title": "Hypothesis Testing", "week": "Week 2", "style": "quant", "study_days": 1,
        "calc": "Compute t-statistics and difference-of-means standard errors with pooled vs unpooled variance cleanly.",
        "focus": "Link significance level (Type I), power (1 - Type II), confidence intervals, and one- vs two-tailed critical values.",
        "trap": "Mixing up p-value interpretation (it is NOT the probability that H0 is true) and failing to adjust alpha for one-sided vs two-sided tests.",
        "los": [
            "Construct an appropriate null hypothesis and alternative hypothesis and differentiate between the two.",
            "Differentiate between a one-sided and a two-sided test and identify when to use each test.",
            "Explain the difference between Type I and Type II errors and how these relate to the size and power of a test.",
            "Explain how a hypothesis test and a confidence interval are related.",
            "Explain what the p-value of a hypothesis test measures, and calculate the p-value from a test statistic.",
            "Construct and apply confidence intervals for one-sided and two-sided hypothesis tests and interpret the results of hypothesis tests with a specific confidence level.",
            "Identify the steps to test a hypothesis about the difference between two population means.",
            "Explain the problem of multiple testing and how it can lead to biased results.",
        ],
    },
    {
        "code": "QA-7", "domain_id": "domain-qa", "obj_id": "obj-qa-reg", "icon": "trending-up",
        "title": "Linear Regression", "week": "Week 2", "style": "quant", "study_days": 1,
        "calc": "Practice recovering correlation r = sign(b1) * sqrt(R^2) and computing t = (b1 - b0) / SE(b1).",
        "focus": "Verify what makes a model linear in parameters vs variables, and read OLS slope/intercept t-stats and CIs.",
        "trap": "Dropping the sign of the slope when extracting correlation from R^2, or thinking nonlinear X terms violate linear regression.",
        "los": [
            "Describe the models which can be estimated using linear regression and differentiate them from those which cannot.",
            "Interpret the results of an ordinary least squares (OLS) regression with a single explanatory variable.",
            "Describe the key assumptions of OLS parameter estimation.",
            "Describe the properties of OLS estimators and their sampling distributions.",
            "Construct, apply, and interpret hypothesis tests and confidence intervals for a single regression coefficient in a regression.",
            "Explain the steps needed to perform a hypothesis test in a linear regression.",
            "Describe the relationship among a t-statistic, its p-value, and a confidence interval.",
            "Estimate the correlation coefficient from the R^2 measure obtained in linear regressions with a single explanatory variable.",
        ],
    },
    {
        "code": "QA-8", "domain_id": "domain-qa", "obj_id": "obj-qa-reg", "icon": "trending-up",
        "title": "Regression with Multiple Explanatory Variables", "week": "Week 2", "style": "quant", "study_days": 1,
        "calc": "Compute R^2 = ESS / TSS = 1 - RSS / TSS and F-stat from ANOVA components.",
        "focus": "Contrast single vs partial regression coefficients, R^2 vs adjusted R^2, and joint F-tests vs individual t-tests.",
        "trap": "Assuming adding any regressor always increases adjusted R^2 (adjusted R^2 rises only if the added variable's |t| > 1).",
        "los": [
            "Differentiate between the relative assumptions of single and multiple regression.",
            "Interpret regression coefficients in a multiple regression.",
            "Interpret goodness-of-fit measures for single and multiple regressions, including R^2 and adjusted-R^2.",
            "Construct, apply, and interpret joint hypothesis tests and confidence intervals for multiple coefficients in a regression.",
            "Calculate the regression R^2 using the three components of the decomposed variation of the dependent variable data: the explained sum of squares, the total sum of squares, and the residual sum of squares.",
        ],
    },
    {
        "code": "QA-9", "domain_id": "domain-qa", "obj_id": "obj-qa-reg", "icon": "alert-triangle",
        "title": "Regression Diagnostics", "week": "Week 2", "style": "mixed", "study_days": 1,
        "calc": "Know White test / Breusch-Pagan degrees of freedom and VIF = 1 / (1 - R_j^2) thresholds.",
        "focus": "Compare omitted-variable bias vs irrelevant-variable variance inflation, and heteroskedasticity vs multicollinearity impacts on OLS.",
        "trap": "Thinking heteroskedasticity or multicollinearity biases OLS coefficients (neither biases OLS; both affect standard errors/inference).",
        "los": [
            "Explain how to test whether a regression is affected by heteroskedasticity.",
            "Describe approaches to using heteroskedastic data.",
            "Explain the concept of multicollinearity and differentiate between multicollinearity and perfect collinearity.",
            "Describe and illustrate the consequences of excluding a relevant explanatory variable from a model, and contrast those with the consequences of including an irrelevant regressor.",
            "Explain two model selection procedures and how these relate to the bias-variance trade-off.",
            "Describe the various methods of visualizing residuals and their relative strengths.",
            "Describe and apply methods for identifying outliers and their impact.",
            "Determine the conditions under which OLS is the best linear unbiased estimator.",
        ],
    },
    {
        "code": "QA-10", "domain_id": "domain-qa", "obj_id": "obj-qa-ts-ml", "icon": "activity",
        "title": "Stationary Time Series", "week": "Week 2", "style": "quant", "study_days": 2,
        "calc": "Compute AR(1) mean mu = c/(1-phi), lag-k autocorrelations phi^k, and multi-step forecasts.",
        "focus": "Contrast ACF vs PACF signatures for AR(p), MA(q), and ARMA(p,q), and check covariance stationarity via characteristic roots.",
        "trap": "Inverting the lag-polynomial root condition: stationarity requires roots of the characteristic polynomial to lie OUTSIDE the unit circle.",
        "los": [
            "Describe the requirements for a series to be covariance stationary.",
            "Define the autocovariance function and the autocorrelation function.",
            "Define white noise, and describe independent white noise and normal (Gaussian) white noise.",
            "Define and describe the properties of autoregressive (AR) processes, and calculate the time series for an AR process using specified parameters.",
            "Define and describe the properties of moving average (MA) processes, and calculate the time series for an MA process using specified parameters.",
            "Explain how a lag operator works, calculate the lag polynomial of a time series process, and apply characteristic equations to assess stationarity.",
            "Explain mean reversion and calculate a mean-reverting level.",
            "Define and describe the properties of autoregressive moving average (ARMA) processes.",
            "Describe the application of AR, MA, and ARMA processes, and apply model selection criteria to identify the best-fitting time series model.",
            "Describe sample autocorrelation and partial autocorrelation.",
            "Describe, calculate, and interpret the Box-Pierce Q statistic and the Ljung-Box Q statistic.",
            "Explain how forecasts are generated from ARMA models.",
            "Describe the role of mean reversion in long-horizon forecasts.",
            "Explain how seasonality is modeled in a covariance-stationary ARMA process.",
        ],
    },
    {
        "code": "QA-11", "domain_id": "domain-qa", "obj_id": "obj-qa-ts-ml", "icon": "trending-up",
        "title": "Non-Stationary Time Series", "week": "Week 3", "style": "quant", "study_days": 1,
        "calc": "Calculate trend + seasonal dummy h-step forecasts and forecast confidence intervals.",
        "focus": "Distinguish trend-stationary vs difference-stationary (random walk / unit root) and know Dickey-Fuller testing.",
        "trap": "Applying standard t-tables to Dickey-Fuller unit root tests (DF uses non-standard critical values, larger in magnitude).",
        "los": [
            "Describe linear and nonlinear time trends.",
            "Explain how regression analysis can be used to model seasonality.",
            "Describe a random walk and a unit root.",
            "Explain the challenges of modeling time series containing unit roots.",
            "Describe how to test if a time series contains a unit root.",
            "Explain how to construct an h-step-ahead point forecast for a time series with seasonality.",
            "Calculate the estimated trend value and construct an interval forecast for a time series.",
        ],
    },
    {
        "code": "QA-12", "domain_id": "domain-qa", "obj_id": "obj-qa-ts-ml", "icon": "activity",
        "title": "Measuring Returns, Volatility, and Correlation", "week": "Week 3", "style": "quant", "study_days": 1,
        "calc": "Convert simple R to continuous r = ln(1+R) and compute Jarque-Bera JB = (n/6)[S^2 + (K-3)^2 / 4].",
        "focus": "Compare Pearson, Spearman rank, and Kendall tau correlation measures plus power-law tail behavior.",
        "trap": "Using total kurtosis K instead of excess kurtosis (K-3) in the Jarque-Bera test statistic.",
        "los": [
            "Calculate, differentiate, and convert between simple and continuously compounded returns.",
            "Define and differentiate between volatility, variance rate, and implied volatility.",
            "Describe how the first two moments may be insufficient to describe non-normal distributions.",
            "Calculate the Jarque-Bera test statistic and explain how it is used to determine whether returns are normally distributed.",
            "Describe the power law and its use for non-normal distributions.",
            "Define correlation and covariance and differentiate between correlation and dependence.",
            "Describe properties of correlations between normally distributed variables when using a one-factor model.",
            "Describe, compare, and apply the different measures of correlation used to assess dependence.",
        ],
    },
    {
        "code": "QA-13", "domain_id": "domain-qa", "obj_id": "obj-qa-ts-ml", "icon": "shuffle",
        "title": "Simulation and Bootstrapping", "week": "Week 3", "style": "mixed", "study_days": 1,
        "calc": "Know standard error convergence rate 1 / sqrt(N): quadrupling paths halves sampling error.",
        "focus": "Compare variance reduction techniques (antithetic vs control variates) and identify when bootstrapping fails.",
        "trap": "Applying standard i.i.d. bootstrap to strongly autocorrelated time series (breaks serial dependence unless block bootstrap is used).",
        "los": [
            "Describe the basic steps to conduct a Monte Carlo simulation and illustrate how this simulation method is used to approximate moments or other quantities.",
            "Describe ways to reduce Monte Carlo sampling error.",
            "Explain and illustrate the use of antithetic and control variates in reducing Monte Carlo sampling error.",
            "Describe the bootstrapping method and its advantage over Monte Carlo simulation.",
            "Describe pseudo-random number generation.",
            "Describe situations where the bootstrapping method is ineffective.",
            "Describe the disadvantages of the simulation approach to financial problem solving.",
        ],
    },
    {
        "code": "QA-14", "domain_id": "domain-qa", "obj_id": "obj-qa-ts-ml", "icon": "cpu",
        "title": "Machine-Learning Methods", "week": "Week 3", "style": "mixed", "study_days": 1,
        "calc": "Practice min-max vs z-score standardization and simple Q-learning / K-means distance updates.",
        "focus": "Contrast ML vs econometrics, train/validation/test splits, overfitting remedies, PCA, K-means, and RL.",
        "trap": "Tuning hyperparameters on the test set instead of the validation set (causes data leakage and optimistic test bias).",
        "los": [
            "Discuss the philosophical and practical differences between machine-learning techniques and classical econometrics.",
            "Compare and apply the two methods utilized for rescaling variables in data preparation.",
            "Explain the differences among the training, validation, and test data sub-samples, and how each is used.",
            "Examine the differences between and consequences of underfitting and overfitting, and describe potential remedies for each.",
            "Explain how principal components analysis is used to reduce the dimensionality of a set of features.",
            "Describe and apply the K-means algorithm, including the use of distance measures and inertia, to separate a sample into clusters.",
            "Explain the mechanics behind natural language processing and how it is used.",
            "Differentiate among unsupervised, supervised, and reinforcement learning models.",
            "Explain how reinforcement learning operates, and calculate Q-values utilized in the decision-making process.",
        ],
    },
    {
        "code": "QA-15", "domain_id": "domain-qa", "obj_id": "obj-qa-ts-ml", "icon": "cpu",
        "title": "Machine Learning and Prediction", "week": "Week 3", "style": "mixed", "study_days": 1,
        "calc": "Compute precision, recall, F1, and accuracy from a confusion matrix on the calculator.",
        "focus": "Contrast Ridge (L2 shrinks coefficients) vs LASSO (L1 zeroes features), random forests vs boosting, and SVM/KNN/neural nets.",
        "trap": "Swapping Ridge and LASSO penalties or forgetting to drop 1 dummy column in one-hot encoding for linear regression.",
        "los": [
            "Explain the role of linear regression and logistic regression in prediction.",
            "Evaluate the predictive performance of logistic regression models.",
            "Describe and apply methods used to encode categorical variables.",
            "Discuss why regularization is useful, and compare the ridge regression and LASSO approaches.",
            "Illustrate how a decision tree is constructed and interpreted.",
            "Describe how ensembles of learners are built.",
            "Explain the intuition and processes behind the K nearest neighbors and support vector machine methods for classification.",
            "Explain how neural networks are constructed and how their weights are determined.",
            "Compare the logistic regression and neural network classification approaches using a confusion matrix.",
        ],
    },

    # --- BOOK 3: FINANCIAL MARKETS AND PRODUCTS (FMP-1..FMP-20) ---
    {
        "code": "FMP-1", "domain_id": "domain-fmp", "obj_id": "obj-fmp-inst", "icon": "server",
        "title": "Banks", "week": "Week 4", "style": "qualitative", "study_days": 1,
        "calc": "Build a quick comparison table: banking book vs trading book, economic vs regulatory capital, IB underwriting methods.",
        "focus": "Connect deposit insurance to moral hazard, Chinese walls to IB conflicts, and originate-to-distribute to credit screening decay.",
        "trap": "Confusing best-efforts (bank takes no underwriting price risk) with firm-commitment underwriting (bank buys and resells).",
        "los": [
            "Identify the major risks faced by banks and explain how these risks can arise.",
            "Compare the characteristics and applications of economic capital and regulatory capital.",
            "Summarize the Basel committee regulations for regulatory capital and their motivations.",
            "Explain how deposit insurance gives rise to a moral hazard problem.",
            "Describe investment banking financing arrangements, including private placement, public offering, best efforts, firm commitment, and Dutch auction approaches.",
            "Describe the potential conflicts of interest among commercial banking, securities services, and investment banking divisions of a bank, and recommend solutions to these conflict of interest problems.",
            "Describe the distinctions between the banking book and the trading book of a bank.",
            "Explain the originate-to-distribute banking model and discuss its benefits and drawbacks.",
        ],
    },
    {
        "code": "FMP-2", "domain_id": "domain-fmp", "obj_id": "obj-fmp-inst", "icon": "shield",
        "title": "Insurance Companies and Pension Plans", "week": "Week 4", "style": "mixed", "study_days": 1,
        "calc": "Compute P&C loss ratio, expense ratio, combined ratio, and operating ratio (combined ratio - investment income).",
        "focus": "Contrast mortality risk vs longevity risk (and how annuities vs life policies hedge each other) plus DB vs DC pensions.",
        "trap": "Forgetting that a combined ratio > 100% can still yield a profitable operating ratio < 100% once investment income is subtracted.",
        "los": [
            "Describe the key features of the various categories of insurance companies and identify the risks facing insurance companies.",
            "Describe the use of mortality tables and calculate the premium payments for a policy holder.",
            "Differentiate between mortality risk and longevity risk and describe how to hedge these risks.",
            "Describe defined benefit plans and defined contribution plans and explain the differences between them.",
            "Compare the various types of life insurance policies.",
            "Calculate and interpret loss ratio, expense ratio, combined ratio, and operating ratio for a property-casualty insurance company.",
            "Describe moral hazard and adverse selection risks facing insurance companies, provide examples of each, and describe how to overcome these risks.",
            "Evaluate the capital requirements for life insurance and property-casualty insurance companies.",
            "Compare the guaranty system and the regulatory requirements for insurance companies with those for banks.",
        ],
    },
    {
        "code": "FMP-3", "domain_id": "domain-fmp", "obj_id": "obj-fmp-inst", "icon": "folder-tree",
        "title": "Fund Management", "week": "Week 4", "style": "mixed", "study_days": 1,
        "calc": "Calculate hedge fund net investor return under 2-and-20, hurdle rate, high-water mark, and clawback.",
        "focus": "Compare open-end vs closed-end vs ETFs, late trading vs market timing, and hedge fund measurement biases.",
        "trap": "Applying the incentive fee before deducting management fee/hurdle rate when the problem specifies net-of-fee or hard hurdle.",
        "los": [
            "Differentiate among open-end mutual funds, closed-end mutual funds, and exchange-traded funds (ETFs).",
            "Identify and describe potential undesirable trading behaviors at mutual funds.",
            "Explain the concept of net asset value (NAV) of an open-end mutual fund and how it relates to share price.",
            "Explain the key differences between hedge funds and mutual funds.",
            "Calculate the return on a hedge fund investment and explain the incentive fee structure of a hedge fund, including the terms hurdle rate, high-water mark, and clawback.",
            "Describe various hedge fund strategies including long-short equity, dedicated short, distressed securities, merger arbitrage, convertible arbitrage, fixed income arbitrage, emerging markets, global macro, and managed futures, and identify the risks faced by hedge funds.",
            "Describe characteristics of mutual fund and hedge fund performance and explain the effect of measurement biases on performance measurement.",
        ],
    },
    {
        "code": "FMP-4", "domain_id": "domain-fmp", "obj_id": "obj-fmp-inst", "icon": "git-branch",
        "title": "Introduction to Derivatives", "week": "Week 4", "style": "quant", "study_days": 1,
        "calc": "Compute option & forward payoffs and net profit (remembering to subtract/add option premium!).",
        "focus": "Contrast linear vs non-linear payoffs, exchange vs OTC, and hedgers vs speculators vs arbitrageurs.",
        "trap": "Mixing up payoff at expiration with profit (which includes the initial option premium and any time value/interest).",
        "los": [
            "Define derivatives, describe the features and uses of derivatives, and compare linear and non-linear derivatives.",
            "Describe the specifics of exchange-traded and over-the-counter markets, and evaluate the advantages and disadvantages of each.",
            "Differentiate between options, forwards, and futures contracts.",
            "Identify and calculate option and forward contract payoffs.",
            "Differentiate among the broad categories of traders: hedgers, speculators, and arbitrageurs.",
            "Calculate and compare the payoffs from hedging strategies involving forward contracts and options.",
            "Calculate and compare the payoffs from speculative strategies involving futures and options.",
            "Describe arbitrageurs' strategy and calculate an arbitrage payoff.",
            "Describe some of the risks that can arise from the use of derivatives.",
        ],
    },
    {
        "code": "FMP-5", "domain_id": "domain-fmp", "obj_id": "obj-fmp-inst", "icon": "workflow",
        "title": "Exchanges and OTC Markets", "week": "Week 4", "style": "mixed", "study_days": 1,
        "calc": "Calculate initial vs maintenance margin calls and stock margin equity threshold prices.",
        "focus": "Understand how bilateral netting, collateralization, variation margin, and SPVs mitigate counterparty risk.",
        "trap": "Adding only enough cash to bring equity back to maintenance margin instead of INITIAL margin on a futures variation margin call.",
        "los": [
            "Describe how exchanges can be used to alleviate counterparty risk.",
            "Explain the developments in clearing that reduce risk.",
            "Define netting and describe a netting process.",
            "Describe the implementation of a margining process, and calculate initial and variation margin requirements.",
            "Describe the process of buying stock on margin without using CCP and calculate margin requirements.",
            "Compare exchange-traded and OTC markets and describe their uses.",
            "Identify risks associated with OTC markets and explain how these risks can be mitigated.",
            "Describe the role of collateralization in the OTC market and compare it to the margining system.",
            "Explain the use of special purpose vehicles (SPVs) in the OTC derivatives market.",
        ],
    },
    {
        "code": "FMP-6", "domain_id": "domain-fmp", "obj_id": "obj-fmp-inst", "icon": "shield",
        "title": "Central Clearing", "week": "Week 5", "style": "qualitative", "study_days": 1,
        "calc": "Map bilateral vs CCP clearing pros/cons (multilateral netting, default waterfall, systemic concentration).",
        "focus": "Contrast multilateral netting benefits against procyclicality, moral hazard, and concentrated CCP failure risk.",
        "trap": "Assuming central clearing eliminates counterparty risk (it concentrates and mutualizes it inside the CCP).",
        "los": [
            "Describe characteristics and mechanics of a central counterparty (CCP).",
            "Describe the role of CCPs and distinguish between bilateral and centralized clearing.",
            "Describe advantages and disadvantages of central clearing of OTC derivatives.",
            "Explain regulatory initiatives for the OTC derivatives market and their impact on central clearing.",
            "Compare margin requirements in centrally cleared and bilateral markets and explain how margin can mitigate risk.",
            "Compare netting in bilateral markets vs centrally cleared markets.",
            "Assess the impact of central clearing on the broader financial markets.",
            "Identify and explain the types of risks faced by CCPs.",
            "Identify and distinguish between the risks to clearing members and to non-members.",
        ],
    },
    {
        "code": "FMP-7", "domain_id": "domain-fmp", "obj_id": "obj-fmp-fwd", "icon": "trending-up",
        "title": "Futures Markets", "week": "Week 5", "style": "qualitative", "study_days": 1,
        "calc": "Compare order types (market, limit, stop-loss, stop-limit, market-if-touched) and open interest updates.",
        "focus": "Understand spot-futures convergence at maturity, delivery mechanics, daily mark-to-market, and hedge accounting.",
        "trap": "Thinking every trade increases open interest (open interest rises only when BOTH buyer and seller open new contracts).",
        "los": [
            "Define and describe the key features and specifications of a futures contract, including the underlying asset, the contract price and size, trading volume, open interest, delivery, and limits.",
            "Explain the convergence of futures and spot prices.",
            "Describe the role of an exchange in futures transactions.",
            "Describe the mechanics of the delivery process and contrast it with cash settlement.",
            "Describe and compare different trading order types.",
            "Describe the application of marking to market and hedge accounting for futures.",
            "Compare and contrast forward and futures contracts.",
        ],
    },
    {
        "code": "FMP-8", "domain_id": "domain-fmp", "obj_id": "obj-fmp-fwd", "icon": "shield",
        "title": "Using Futures for Hedging", "week": "Week 5", "style": "quant", "study_days": 2,
        "calc": "Compute minimum-variance hedge ratio h* = rho * (s_S / s_F), tailed N*, and beta-adjustment contracts.",
        "focus": "Track basis = Spot - Futures (short hedge benefits when basis strengthens), cross-hedging, and stack-and-roll risks.",
        "trap": "Forgetting to divide by contract multiplier or reverse contract sign when reducing vs increasing equity portfolio beta.",
        "los": [
            "Define and differentiate between short and long hedges and identify their appropriate uses.",
            "Describe the arguments for and against hedging and the potential impact of hedging on firm profitability.",
            "Define and calculate the basis, discuss various sources of basis risk, and explain how basis risks arise when hedging with futures.",
            "Define cross hedging, calculate the hedge ratio and interpret hedge effectiveness.",
            "Calculate the profit and loss on a short or a long hedge.",
            "Calculate the optimal number of futures contracts needed to hedge an exposure and explain and calculate the 'tailing the hedge' adjustment.",
            "Explain how to use stock index futures contracts to change a stock portfolio's beta.",
            "Explain how to create a long-term hedge using a stack-and-roll strategy and describe some of the risks that arise from this strategy.",
        ],
    },
    {
        "code": "FMP-9", "domain_id": "domain-fmp", "obj_id": "obj-fmp-fwd", "icon": "compass",
        "title": "Foreign Exchange Markets", "week": "Week 5", "style": "quant", "study_days": 2,
        "calc": "Keep quote convention straight (Base/Quote or Quote per Base) before applying covered IRP F = S*(1+r_quote)/(1+r_base).",
        "focus": "Distinguish transaction/translation/economic risk, covered vs uncovered IRP, and PPP inflation differentials.",
        "trap": "Inverting the interest-rate ratio in covered interest rate parity when the exchange rate is quoted as DC/FC vs FC/DC.",
        "los": [
            "Explain and describe the mechanics of spot quotes, forward quotes, and futures quotes in the foreign exchange markets; distinguish between bid and ask exchange rates.",
            "Calculate a bid-ask spread and explain why the bid-ask spread for spot quotes may be different from the bid-ask spread for forward quotes.",
            "Compare outright (forward) and swap transactions.",
            "Define, compare, and contrast transaction risk, translation risk, and economic risk.",
            "Describe examples of transaction, translation, and economic risks and explain how to hedge these risks.",
            "Describe the rationale for multi-currency hedging using options.",
            "Identify and explain the factors that determine exchange rates.",
            "Calculate and explain the effect of an appreciation/depreciation of one currency relative to another.",
            "Explain the purchasing power parity theorem and use this theorem to calculate the appreciation or depreciation of a foreign currency.",
            "Describe the relationship between nominal and real interest rates.",
            "Describe how a non-arbitrage assumption in the foreign exchange markets leads to the interest rate parity theorem and use this theorem to calculate forward foreign exchange rates.",
            "Differentiate between covered and uncovered interest rate parity conditions.",
        ],
    },
    {
        "code": "FMP-10", "domain_id": "domain-fmp", "obj_id": "obj-fmp-fwd", "icon": "trending-up",
        "title": "Pricing Financial Forwards and Futures", "week": "Week 6", "style": "quant", "study_days": 2,
        "calc": "Calculate F0 = (S0 - I)e^(rT) or S0 e^((r-q)T) and contract value f = (F0 - K)e^(-rT).",
        "focus": "Never confuse forward price (delivery price making initial value zero) with forward contract value (which fluctuates after initiation).",
        "trap": "Using spot price S0 instead of subtracting PV of discrete dividends I before compounding at r.",
        "los": [
            "Define and describe financial assets.",
            "Define short-selling and calculate the net profit of a short sale of a dividend-paying stock.",
            "Describe the differences between forward and futures contracts and explain the relationship between forward and spot prices.",
            "Calculate the forward price given the underlying asset's spot price and describe an arbitrage argument between spot and forward prices.",
            "Differentiate between the forward price and the value of a forward contract.",
            "Calculate the value of a forward contract on a financial asset that does or does not provide income or yield.",
            "Explain the relationship between forward and futures prices.",
            "Calculate the value of a stock index futures contract and explain the concept of index arbitrage.",
        ],
    },
    {
        "code": "FMP-11", "domain_id": "domain-fmp", "obj_id": "obj-fmp-fwd", "icon": "layers",
        "title": "Commodity Forwards and Futures", "week": "Week 6", "style": "quant", "study_days": 2,
        "calc": "Solve F0 = (S0 + U)e^(rT) or S0 e^((r + u - y)T) and lease rate l = r - y + u.",
        "focus": "Connect storage costs and convenience yields to contango vs normal backwardation and no-arbitrage bounds.",
        "trap": "Confusing 'contango' (futures > spot) with 'normal backwardation' (futures < expected future spot price).",
        "los": [
            "Explain the key differences between commodities and financial assets.",
            "Define and apply commodity concepts such as storage costs, carry markets, lease rate, and convenience yield.",
            "Identify factors that impact prices on agricultural commodities, metals, energy, and weather derivatives.",
            "Explain the formula for pricing commodity forwards.",
            "Describe an arbitrage transaction in commodity forwards and calculate the potential arbitrage profit.",
            "Define the lease rate and explain how it determines the no-arbitrage values for commodity forwards and futures.",
            "Describe the cost of carry model and determine the impact of storage costs and convenience yields on commodity forward prices and no-arbitrage bounds.",
            "Calculate the forward price of a commodity with storage costs.",
            "Explain how to create a synthetic commodity position and use it to explain the relationship between the forward price and the expected future spot price.",
            "Explain the impact of systematic and nonsystematic risk on current futures prices and expected future spot prices.",
            "Define and interpret normal backwardation and contango.",
        ],
    },
    {
        "code": "FMP-12", "domain_id": "domain-fmp", "obj_id": "obj-fmp-opt", "icon": "trending-up",
        "title": "Options Markets", "week": "Week 6", "style": "mixed", "study_days": 1,
        "calc": "Practice stock-split adjustments (strike K / ratio, contract shares * ratio) and option writer margin formulas.",
        "focus": "Distinguish warrants/convertibles (dilutive) vs exchange-traded options, and cash vs stock-dividend adjustments.",
        "trap": "Thinking ordinary small cash dividends adjust exchange-traded option strikes (only stock splits and special dividends adjust strikes).",
        "los": [
            "Describe the various types and uses of options, define moneyness.",
            "Explain the payoff function and calculate the profit and loss from an options position.",
            "Explain how dividends and stock splits can impact the terms of a stock option.",
            "Describe the application of commissions, margin requirements, and exercise procedures to exchange-traded options, and explain the trading characteristics of these options.",
            "Define and describe warrants, convertible bonds, and employee stock options.",
        ],
    },
    {
        "code": "FMP-13", "domain_id": "domain-fmp", "obj_id": "obj-fmp-opt", "icon": "target",
        "title": "Properties of Options", "week": "Week 6", "style": "quant", "study_days": 1,
        "calc": "Drill put-call parity c + K e^(-rT) = p + S0 - D and American parity bounds S0 - K <= C - P <= S0 - K e^(-rT).",
        "focus": "Know all 6 option price drivers and exactly when early exercise is optimal (never for non-dividend American calls; yes for deep ITM puts).",
        "trap": "Stating an American call on a non-dividend stock should be exercised early (it is always worth more alive than dead).",
        "los": [
            "Identify the six factors that affect an option's price.",
            "Identify and calculate upper and lower bounds for option prices on non-dividend and dividend paying stocks.",
            "Explain put-call parity and apply it to the valuation of European and American stock options, with and without dividends, and express it in terms of forward prices.",
            "Explain and assess potential rationales for using the early exercise features of American call and put options.",
        ],
    },
    {
        "code": "FMP-14", "domain_id": "domain-fmp", "obj_id": "obj-fmp-opt", "icon": "git-branch",
        "title": "Trading Strategies", "week": "Week 7", "style": "quant", "study_days": 1,
        "calc": "Compute max profit, max loss, and breakeven for bull/bear spreads, butterfly, straddle, strangle, and PPNs.",
        "focus": "Recognize covered call = short put payoff, protective put = long call + bond, and how PPNs pair a zero-coupon bond with a call.",
        "trap": "Misidentifying bull vs bear spread direction when constructed using puts (buying lower strike + selling higher strike is a BEAR put spread).",
        "los": [
            "Explain the motivation to initiate a covered call or a protective put strategy.",
            "Describe principal protected notes (PPNs) and explain necessary conditions to create them.",
            "Describe the use and calculate the payoffs of various spread strategies.",
            "Describe the use and explain the payoff functions of combination strategies.",
        ],
    },
    {
        "code": "FMP-15", "domain_id": "domain-fmp", "obj_id": "obj-fmp-opt", "icon": "sparkles",
        "title": "Exotic Options", "week": "Week 7", "style": "mixed", "study_days": 1,
        "calc": "Memorize payoff triggers for barrier (in/out), binary (cash/asset-or-nothing), Asian, lookback, chooser, and gap options.",
        "focus": "Distinguish variance swaps (linear in variance, convex in volatility) from volatility swaps, plus static option replication.",
        "trap": "In a gap option, confusing the trigger strike K2 (decides exercise) with the payoff strike K1 (determines payoff size).",
        "los": [
            "Define and contrast exotic derivatives and plain vanilla derivatives.",
            "Describe some of the reasons that drive the development of exotic derivative products.",
            "Explain how any derivative can be converted into a zero-cost product.",
            "Describe how standard American options can be transformed into nonstandard American options.",
            "Identify and describe the characteristics and payoff structures of the following exotic options: gap, forward start, compound, chooser, barrier, binary, lookback, Asian, exchange, and basket options.",
            "Describe and contrast volatility swaps and variance swaps.",
            "Explain the basic premise of static option replication and how it can be applied to hedging exotic options.",
        ],
    },
    {
        "code": "FMP-16", "domain_id": "domain-fmp", "obj_id": "obj-fmp-fi-swaps", "icon": "trending-up",
        "title": "Properties of Interest Rates", "week": "Week 7", "style": "quant", "study_days": 2,
        "calc": "Drill TI BA II Plus Pro TVM/BOND keys, compounding conversions, bootstrapping spots, forward rates, and FRA valuation.",
        "focus": "Connect spot-rate bootstrapping, forward-rate expectations/liquidity preference/market segmentation theories, and duration + convexity price estimates.",
        "trap": "Subtracting instead of adding +0.5 * Convexity * (dy)^2 on a rate drop (convexity adjustment is always positive for option-free bonds).",
        "los": [
            "Describe Treasury rates, Secured Overnight Financing Rate (SOFR), and repo rates, and explain what is meant by the 'risk-free' rate.",
            "Calculate the value of an investment using different compounding frequencies.",
            "Calculate value of a bond based on coupon and yield.",
            "Calculate the theoretical price of a bond using spot rates.",
            "Calculate the Macaulay duration, modified duration, and dollar duration of a bond.",
            "Evaluate the limitations of duration and explain how convexity addresses some of them.",
            "Calculate the change in a bond's price given its duration, its convexity, and a change in interest rates.",
            "Calculate forward interest rates using a set of spot rates.",
            "Calculate the value of the cash flows using a forward rate agreement (FRA).",
            "Calculate zero-coupon rates using the bootstrap method.",
            "Compare and contrast the major theories of the term structure of interest rates.",
        ],
    },
    {
        "code": "FMP-17", "domain_id": "domain-fmp", "obj_id": "obj-fmp-fi-swaps", "icon": "file-text",
        "title": "Corporate Bonds", "week": "Week 7", "style": "mixed", "study_days": 1,
        "calc": "Compute expected bond return = promised yield - (PD * LGD) and distinguish issue vs dollar default rates.",
        "focus": "Contrast credit default vs credit spread risk, call/sinking-fund/tender retirement mechanics, and high-yield features (PIK, step-up).",
        "trap": "Equating a corporate bond's promised YTM with its expected return (promised YTM ignores expected default loss).",
        "los": [
            "Describe features of bond trading and explain the behavior of bond yield.",
            "Describe a bond indenture and explain the role of the corporate trustee in a bond indenture.",
            "Define high-yield bonds and describe types of high-yield bond issuers and some of the payment features unique to high-yield bonds.",
            "Differentiate between credit default risk and credit spread risk.",
            "Describe event risk and explain what may cause it to manifest in corporate bonds.",
            "Describe different characteristics of bonds such as issuer, maturity, interest rate, and collateral.",
            "Describe the mechanisms by which corporate bonds can be retired before maturity.",
            "Define recovery rate and default rate, and differentiate between an issue default rate and a dollar default rate.",
            "Evaluate the expected return from a bond investment and identify the components of the bond's expected return.",
        ],
    },
    {
        "code": "FMP-18", "domain_id": "domain-fmp", "obj_id": "obj-fmp-fi-swaps", "icon": "layers",
        "title": "Mortgages and Mortgage-Backed Securities", "week": "Week 8", "style": "quant", "study_days": 2,
        "calc": "Use TI BA II Plus Pro TVM + AMORT for fixed-rate mortgage P&I split; compute WAC, WAM, SMM = 1 - (1 - CPR)^(1/12).",
        "focus": "Understand prepayment contraction/extension risk, IOs (benefit when rates rise!) vs POs, TBAs, dollar rolls, and OAS.",
        "trap": "Applying SMM to the starting pool balance before subtracting scheduled principal (SMM applies to balance AFTER scheduled principal).",
        "los": [
            "Describe the various types of residential mortgage products.",
            "Calculate a fixed-rate mortgage payment and its principal and interest components.",
            "Summarize the securitization process of mortgage-backed securities (MBS), particularly the formation of mortgage pools, including specific pools and to-be-announced (TBAs).",
            "Calculate the weighted average coupon, weighted average maturity, single monthly mortality rate (SMM), and conditional prepayment rate (CPR) for a mortgage pool.",
            "Describe the process of trading pass-through agency MBS.",
            "Explain the mechanics of different types of agency MBS products, including collateralized mortgage obligations (CMOs), interest-only securities (IOs), and principal-only securities (POs).",
            "Describe a dollar roll transaction and how to value a dollar roll.",
            "Describe the mortgage prepayment option and factors that affect it; explain prepayment modeling and its four components: refinancing, turnover, defaults, and curtailments.",
            "Describe the steps in valuing an MBS using Monte Carlo simulation.",
            "Define Option Adjusted Spread (OAS) and explain its uses and challenges.",
        ],
    },
    {
        "code": "FMP-19", "domain_id": "domain-fmp", "obj_id": "obj-fmp-fi-swaps", "icon": "trending-up",
        "title": "Interest Rate Futures", "week": "Week 8", "style": "quant", "study_days": 2,
        "calc": "Use TI BA II Plus Pro BOND worksheet for accrued interest & dirty price; drill T-bill discount-to-price and CTD delivery cost.",
        "focus": "Distinguish day-count conventions (ACT/ACT, 30/360, ACT/360), CTD bond drivers (high yield -> high duration CTD), and duration-based hedging.",
        "trap": "Using clean price instead of dirty price (Quoted*CF + AI) when computing cheapest-to-deliver cost or T-bond futures parity.",
        "los": [
            "Identify the most commonly used day count conventions, describe the markets that each one is typically used in, and apply each to an interest calculation.",
            "Calculate the conversion of a discount rate to a price for a U.S. Treasury bill.",
            "Differentiate between the clean and dirty price for a U.S. Treasury bond; calculate the accrued interest and dirty price on a U.S. Treasury bond.",
            "Explain and calculate a U.S. Treasury bond futures contract conversion factor.",
            "Calculate the cost of delivering a bond into a Treasury bond futures contract.",
            "Describe the impact of the level and shape of the yield curve on the cheapest-to-deliver Treasury bond decision.",
            "Calculate the theoretical futures price for a Treasury bond futures contract.",
            "Calculate the duration-based hedge ratio and create a duration-based hedging strategy using interest rate futures.",
            "Explain the limitations of using a duration-based hedging strategy.",
        ],
    },
    {
        "code": "FMP-20", "domain_id": "domain-fmp", "obj_id": "obj-fmp-fi-swaps", "icon": "shuffle",
        "title": "Swaps", "week": "Week 8", "style": "quant", "study_days": 2,
        "calc": "Value IRS as B_fixed - B_float (remembering floating bond equals par on reset dates!) and as a sequence of FRAs.",
        "focus": "Compare comparative advantage flaws (credit/repricing risk) and value currency swaps via two bonds or forward FX rates.",
        "trap": "Valuing the floating leg of an IRS by discounting all future coupons instead of just the next known payment + par discounted to next reset.",
        "los": [
            "Explain the mechanics of a plain vanilla interest rate swap and calculate its cash flows.",
            "Explain how a plain vanilla interest rate swap can be used to transform an asset or a liability and calculate the resulting cash flows.",
            "Explain the role of financial intermediaries in the swaps market.",
            "Describe the role of confirmation in a swap transaction.",
            "Describe the comparative advantage argument for the existence of interest rate swaps and evaluate some of the criticisms of this argument.",
            "Explain how the discount rates in a plain vanilla interest rate swap are calculated.",
            "Calculate the value of a plain vanilla interest rate swap based on two simultaneous bond positions.",
            "Calculate the value of a plain vanilla interest rate swap from a sequence of FRAs.",
            "Explain how a currency swap can be used to transform an asset or a liability and calculate the resulting cash flows.",
            "Calculate the value of a currency swap based on two simultaneous bond positions.",
            "Calculate the value of a currency swap based on a sequence of forward exchange rates.",
            "Identify and describe other types of swaps, including commodity, volatility, credit default, and exotic swaps.",
            "Describe the credit risk exposure in a swap position.",
        ],
    },

    # --- BOOK 4: VALUATION AND RISK MODELS (VRM-1..VRM-16) ---
    {
        "code": "VRM-1", "domain_id": "domain-vrm", "obj_id": "obj-vrm-var", "icon": "alert-triangle",
        "title": "Measures of Financial Risk", "week": "Week 9", "style": "quant", "study_days": 1,
        "calc": "Compute discrete Expected Shortfall (conditional tail average) and check the 4 coherent risk axioms.",
        "focus": "Know why VaR fails subadditivity (unlike ES, which IS coherent) and list VaR's limitations across regimes.",
        "trap": "Claiming VaR fails monotonicity or homogeneity—VaR satisfies 3 of 4 axioms and fails ONLY subadditivity.",
        "los": [
            "Describe the mean-variance framework and the efficient frontier.",
            "Compare the normal distribution with the typical distribution of returns of risky financial assets such as equities.",
            "Define the VaR measure of risk, describe assumptions about return distributions and holding periods, and explain the limitations of VaR.",
            "Explain and calculate ES and compare and contrast VaR and ES.",
            "Define the properties of a coherent risk measure and explain the meaning of each property.",
            "Explain why VaR is not a coherent risk measure.",
        ],
    },
    {
        "code": "VRM-2", "domain_id": "domain-vrm", "obj_id": "obj-vrm-var", "icon": "activity",
        "title": "Calculating and Applying VaR", "week": "Week 9", "style": "quant", "study_days": 1,
        "calc": "Drill 1-tail normal VaR (1.645 / 2.326), sqrt(T) time scaling, historical simulation rank, and delta-normal option VaR.",
        "focus": "Compare Historical Simulation, Delta-Normal (linear vs quadratic), and Monte Carlo VaR strengths, correlation breakdown, and worst-case analysis.",
        "trap": "Using 2-tail 1.96 instead of 1-tail 1.645 for 95% VaR, or forgetting that delta-normal misses option gamma convexity.",
        "los": [
            "Explain and provide examples of linear and non-linear portfolios.",
            "Describe and explain the historical simulation approach for calculating VaR and ES.",
            "Describe the delta-normal approach and calculate VaR for non-linear derivatives using delta-normal approach.",
            "Describe and calculate VaR for linear derivatives.",
            "Describe the limitations of the delta-normal method.",
            "Explain the Monte Carlo simulation method for calculating VaR and ES and identify its strengths and weaknesses.",
            "Describe the implications of correlation breakdown for a VaR or ES analysis.",
            "Describe worst-case scenario analysis and compare it to VaR.",
        ],
    },
    {
        "code": "VRM-3", "domain_id": "domain-vrm", "obj_id": "obj-vrm-var", "icon": "activity",
        "title": "Measuring and Monitoring Volatility", "week": "Week 9", "style": "quant", "study_days": 2,
        "calc": "Compute EWMA variance, GARCH(1,1) omega + alpha*u^2 + beta*sigma^2, long-run V_L = omega/(1-alpha-beta), and correlation updates.",
        "focus": "Understand fat tails via conditional normal mixtures/regime switching, GARCH mean-reversion term structure, and implied vol bias.",
        "trap": "Taking the square root of variance rate BEFORE updating EWMA/GARCH (always update VARIANCE, then take sqrt for volatility).",
        "los": [
            "Explain how asset return distributions tend to deviate from the normal distribution.",
            "Explain reasons for fat tails in a return distribution and describe their implications.",
            "Differentiate between conditional and unconditional distributions and describe regime switching.",
            "Compare and contrast different approaches for estimating conditional volatility.",
            "Apply the exponentially weighted moving average (EWMA) approach to estimate volatility, and describe alternative approaches to weighting historical return data.",
            "Apply the GARCH (1,1) model to estimate volatility.",
            "Explain and apply approaches to estimate long horizon volatility/VaR and describe the process of mean reversion according to a GARCH (1,1) model.",
            "Evaluate implied volatility as a predictor of future volatility and its shortcomings.",
            "Explain and apply the process for updating correlation estimates.",
        ],
    },
    {
        "code": "VRM-4", "domain_id": "domain-vrm", "obj_id": "obj-vrm-credit-op", "icon": "shield",
        "title": "External and Internal Credit Ratings", "week": "Week 9", "style": "quant", "study_days": 1,
        "calc": "Calculate unconditional PD = 1 - exp(-lambda * t), hazard-rate conditional PD, EL = PD*LGD*EAD, and multi-period transition matrices.",
        "focus": "Compare through-the-cycle (stable, procyclical lag) vs point-in-time ratings and agency conflicts/historical failures.",
        "trap": "Confusing cumulative unconditional default probability with conditional forward default probability given survival to year t.",
        "los": [
            "Describe external rating scales, the rating process, and the link between ratings and default.",
            "Define conditional and unconditional default probabilities and explain the distinction between the two.",
            "Define hazard rate and calculate the unconditional default probability of a credit asset using hazard rate.",
            "Define recovery rate and calculate the expected loss from a loan.",
            "Explain and compare the through-the-cycle and point-in-time ratings approaches.",
            "Describe alternative methods to credit ratings produced by rating agencies.",
            "Compare external and internal ratings approaches.",
            "Describe, calculate, and interpret a rating transition matrix and explain its uses.",
            "Describe the relationships between changes in credit ratings and changes in stock prices, bond prices, and credit default swap spreads.",
            "Explain historical failures and potential challenges to the use of credit ratings in making investment decisions.",
        ],
    },
    {
        "code": "VRM-5", "domain_id": "domain-vrm", "obj_id": "obj-vrm-credit-op", "icon": "compass",
        "title": "Country Risk: Determinants, Measures, and Implications", "week": "Week 10", "style": "qualitative", "study_days": 1,
        "calc": "Build a clean contrast table: foreign-currency vs local-currency sovereign default, sovereign spreads vs CDS vs ratings.",
        "focus": "Identify why local-currency defaults still occur (political/inflation cost) and compare market-implied spreads vs lagging ratings.",
        "trap": "Assuming sovereigns can never default on local-currency debt (printing money triggers hyperinflation/political default).",
        "los": [
            "Explain how a country's economic growth rates, political risk, legal risk, and economic structure relate to its risk exposure.",
            "Evaluate composite measures of risk that incorporate multiple components of country risk.",
            "Compare instances of sovereign default in both foreign currency debt and local currency debt and explain common causes of sovereign defaults.",
            "Describe the consequences of sovereign default.",
            "Describe factors that influence the level of sovereign default risk; explain and assess how rating agencies measure sovereign default risks.",
            "Describe the characteristics of sovereign credit spreads and sovereign credit default swaps (CDS) and compare the use of sovereign spreads to credit ratings.",
        ],
    },
    {
        "code": "VRM-6", "domain_id": "domain-vrm", "obj_id": "obj-vrm-credit-op", "icon": "lock",
        "title": "Measuring Credit Risk", "week": "Week 10", "style": "quant", "study_days": 2,
        "calc": "Compute binomial UL = sqrt(p(1-p)) * LGD * EAD, Vasicek worst-case default rate (WCDR), and Euler marginal risk contributions.",
        "focus": "Contrast Vasicek (single-factor Gaussian copula) vs CreditMetrics (migration + correlation) and explain why derivative credit capital is harder.",
        "trap": "Using Expected Loss instead of Unexpected Loss (VaR - EL) when sizing bank economic capital (reserves cover EL; capital covers UL).",
        "los": [
            "Explain the distinctions between economic capital and regulatory capital and describe how economic capital is derived.",
            "Describe the degree of dependence typically observed among the loan defaults in a bank's loan portfolio, and explain the implications for the portfolio's default rate.",
            "Define and calculate expected loss (EL).",
            "Define and explain unexpected loss (UL).",
            "Estimate the mean and standard deviation of credit losses assuming a binomial distribution.",
            "Describe the Gaussian copula model and its application.",
            "Describe and apply the Vasicek model to estimate default rate and credit risk capital for a bank.",
            "Describe the CreditMetrics model and explain how it is applied in estimating economic capital.",
            "Describe and apply Euler's theorem to determine the contribution of a loan to the overall risk of a portfolio.",
            "Explain why it is more difficult to calculate credit risk capital for derivatives than for loans.",
            "Describe challenges to quantifying credit risk.",
        ],
    },
    {
        "code": "VRM-7", "domain_id": "domain-vrm", "obj_id": "obj-vrm-credit-op", "icon": "alert-triangle",
        "title": "Operational Risk", "week": "Week 10", "style": "mixed", "study_days": 1,
        "calc": "Memorize Basel BIA (15% GI), Standardized betas (12%/15%/18%), SMA (BIC * ILM), and power-law tail intuition.",
        "focus": "Know the 7 Basel II op-risk event categories, loss-data biases (reporting/survivorship/scale), RCSA, KRIs, and insurance moral hazard.",
        "trap": "Using net income instead of 3-year average positive Gross Income in BIA, or forgetting why SMA replaced AMA (comparability).",
        "los": [
            "Describe the different categories of operational risk and explain how each type of risk can arise.",
            "Compare the basic indicator approach, the standardized approach, and the advanced measurement approach for calculating operational risk regulatory capital.",
            "Describe the standardized measurement approach and explain the reasons for its introduction by the Basel Committee.",
            "Explain how a loss distribution is derived from an appropriate loss frequency distribution and loss severity distribution using Monte Carlo simulation.",
            "Describe the common data issues that can introduce inaccuracies and biases in the estimation of loss frequency and severity distributions.",
            "Describe how to use scenario analysis in instances when data are scarce.",
            "Describe how to identify causal relationships and how to use Risk and Control Self-Assessment (RCSA), Key Risk Indicators (KRIs), and education to understand and manage operational risks.",
            "Describe the allocation of operational risk capital to business units.",
            "Explain how to use the power law to measure operational risk.",
            "Explain how the moral hazard and adverse selection problems faced by insurance companies relate to insurance against operational risk.",
        ],
    },
    {
        "code": "VRM-8", "domain_id": "domain-vrm", "obj_id": "obj-vrm-credit-op", "icon": "shield",
        "title": "Stress Testing", "week": "Week 10", "style": "qualitative", "study_days": 1,
        "calc": "Contrast traditional VaR vs Stressed VaR/ES (250-day crisis window) and board vs senior management vs internal audit roles.",
        "focus": "Understand reverse stress testing (start from failure, trace triggers), coherence in scenario design, and Basel stress-testing governance.",
        "trap": "Confusing reverse stress testing (working backward from insolvency) with historical or hypothetical forward stress scenarios.",
        "los": [
            "Describe the rationale for the use of stress testing as a risk management tool.",
            "Describe the relationship between stress testing and other risk measures, particularly in enterprise-wide stress testing.",
            "Describe stressed VaR and stressed ES, including their advantages and disadvantages, and compare the process of determining stressed VaR and ES to that of traditional VaR and ES.",
            "Explain key considerations and challenges related to developing stress testing scenarios and building stress testing models.",
            "Describe reverse stress testing and describe an example of regulatory stress testing.",
            "Describe the responsibilities of the board of directors, senior management, and the internal audit function in stress testing governance.",
            "Describe the role of policies and procedures, validation, and independent review in stress testing governance.",
            "Describe the Basel stress testing principles for banks regarding the implementation of stress testing.",
        ],
    },
    {
        "code": "VRM-9", "domain_id": "domain-vrm", "obj_id": "obj-vrm-val", "icon": "book-open",
        "title": "Pricing Conventions, Discounting, and Arbitrage", "week": "Week 11", "style": "quant", "study_days": 1,
        "calc": "Solve replicating bond portfolios (law of one price arbitrage) and clean vs dirty price with ACT/ACT accrued interest.",
        "focus": "Distinguish P-STRIPS vs C-STRIPS (fungibility/liquidity) and identify arbitrage profits when bond prices diverge from replicating cash flows.",
        "trap": "Forgetting that quoted bond prices are CLEAN (excluding accrued interest) while actual settlement cash is DIRTY.",
        "los": [
            "Define discount factor and calculate present and future values using a discount function.",
            "Define the 'law of one price,' explain it using an arbitrage argument, and describe how it can be applied to bond pricing.",
            "Identify arbitrage opportunities for fixed-income securities with certain cash flows.",
            "Identify the components of a U.S. Treasury coupon bond and compare the structure to Treasury STRIPS, including the difference between P-STRIPS and C-STRIPS.",
            "Construct a replicating portfolio using multiple fixed-income securities to match the cash flows of a given fixed-income security.",
            "Differentiate between 'clean' and 'dirty' bond pricing and explain the implications of accrued interest with respect to bond pricing.",
            "Describe the common day-count conventions used to calculate interest on a fixed-income security.",
        ],
    },
    {
        "code": "VRM-10", "domain_id": "domain-vrm", "obj_id": "obj-vrm-val", "icon": "trending-up",
        "title": "Interest Rates", "week": "Week 11", "style": "quant", "study_days": 1,
        "calc": "Convert discount factors d(t), spot rates z(t), forward rates f(t1,t2), and par rates c_par smoothly.",
        "focus": "Know the ordering of spot, forward, and par curves when upward-sloping (forward > spot > par) and bull/bear steepener/flattener trades.",
        "trap": "Mixing up semiannual vs continuous compounding factors when solving for par or forward rates.",
        "los": [
            "Calculate and interpret the impact of different compounding frequencies on a bond's value.",
            "Define spot rate and calculate discount factors given spot rates.",
            "Interpret the forward rate and calculate forward rates given spot rates.",
            "Define par rate and describe how to determine the par rate of a bond.",
            "Interpret the relationship between spot, forward, and par rates.",
            "Assess the impact of a change in time to maturity on the price of a bond.",
            "Define the 'flattening' and 'steepening' of rate curves and describe a trade to reflect expectations that a curve will flatten or steepen.",
            "Describe a swap transaction and explain how a swap market defines par rates.",
        ],
    },
    {
        "code": "VRM-11", "domain_id": "domain-vrm", "obj_id": "obj-vrm-val", "icon": "trending-up",
        "title": "Bond Yields and Return Calculations", "week": "Week 11", "style": "quant", "study_days": 1,
        "calc": "Use TI BA II Plus Pro TVM/BOND to solve YTM, realized holding-period return (with explicit reinvestment rate), and carry roll-down.",
        "focus": "Decompose bond P&L into carry roll-down, rate change, and spread change under unchanged-term-structure vs unchanged-spot assumptions.",
        "trap": "Assuming realized return equals YTM when coupon reinvestment rate differs from initial YTM or holding period < maturity.",
        "los": [
            "Differentiate between gross and net realized returns and calculate the realized return for a bond over a holding period including reinvestments.",
            "Define and interpret the spread of a bond and explain how a spread is derived from a bond price and a term structure of rates.",
            "Define, interpret, and apply a bond's yield to maturity (YTM) to bond pricing.",
            "Calculate a bond's YTM given its structure and price.",
            "Calculate the price of an annuity and a perpetuity.",
            "Explain the relationship between spot rates and YTM.",
            "Define the coupon effect and explain the relationship between coupon rate, YTM, and bond prices.",
            "Explain the decomposition of the profit and loss (P&L) for a bond position or portfolio into separate factors including carry roll-down, rate change, and spread change effects.",
            "Describe the common assumptions made about interest rates when calculating carry roll-down, and calculate carry roll-down under these assumptions.",
        ],
    },
    {
        "code": "VRM-12", "domain_id": "domain-vrm", "obj_id": "obj-vrm-val", "icon": "shield",
        "title": "Applying Duration, Convexity, and DV01", "week": "Week 11", "style": "quant", "study_days": 2,
        "calc": "Compute DV01 = (P_- - P_+) / (2 * dy_bps), effective duration/convexity, hedge face amount, and cost+duration-matched barbells.",
        "focus": "Match bullet vs barbell trade-offs (barbell has higher convexity and wins on large parallel shifts, loses if curve steepens).",
        "trap": "Using (dy)^2 in percent (2 instead of 0.02) in the convexity denominator or price-change formula, or forgetting to scale by face value.",
        "los": [
            "Describe a one-factor interest rate model and identify common examples of interest rate factors.",
            "Define and calculate the DV01 of a fixed-income security given a change in rates and the resulting change in price.",
            "Calculate the face amount of bonds required to hedge an interest rate-sensitive position given the DV01 of each.",
            "Define, calculate, and interpret the effective duration of a fixed-income security given a change in rates and the resulting change in price.",
            "Compare and contrast DV01 and effective duration as measures of price sensitivity.",
            "Define, calculate, and interpret the convexity of a fixed-income security given a change in rates and the resulting change in price.",
            "Calculate the DV01, duration, and convexity of a portfolio of fixed-income securities.",
            "Explain the hedging of a position based on effective duration and convexity.",
            "Construct a barbell portfolio to match the cost and duration of a given bullet investment and explain the advantages and disadvantages of bullet and barbell portfolios.",
        ],
    },
    {
        "code": "VRM-13", "domain_id": "domain-vrm", "obj_id": "obj-vrm-val", "icon": "git-branch",
        "title": "Modeling Non-Parallel Term Structure Shifts and Hedging", "week": "Week 12", "style": "quant", "study_days": 2,
        "calc": "Solve sequential KR01 hedges from longest key rate inward, and compute portfolio vol using PCA factor loadings.",
        "focus": "Know the top 3 PCA yield-curve factors (~90%+ level/shift, twist/slope, butterfly/curvature) and KR01 vs forward bucket 01.",
        "trap": "Hedging short-maturity KR01 first when longer-maturity hedging instruments also carry short-key-rate exposure.",
        "los": [
            "Describe principal components analysis and identify the factors that are the most important drivers of term structure movements.",
            "Describe key rate shift analysis and define key rate 01 (KR01).",
            "Calculate the KR01s of a portfolio given a set of key rates.",
            "Calculate the positions in hedging instruments necessary to hedge the key rate risks of a portfolio.",
            "Apply key rate analysis and principal components analysis to estimating portfolio volatility.",
            "Describe an interest rate bucketing approach, define forward bucket 01, and compare forward bucket 01s to KR01s.",
            "Calculate the corresponding duration measure given a KR01 or forward bucket 01.",
        ],
    },
    {
        "code": "VRM-14", "domain_id": "domain-vrm", "obj_id": "obj-vrm-val", "icon": "git-branch",
        "title": "Binomial Trees", "week": "Week 12", "style": "quant", "study_days": 2,
        "calc": "Drill u = e^(sigma sqrt(dt)), d = 1/u, risk-neutral p = (e^((r-q)dt) - d)/(u - d), and backward induction with early exercise checks.",
        "focus": "Price 1-step/2-step European and American calls/puts, compute node delta = (f_u - f_d)/(S_u - S_d), and adapt growth rate for dividends/FX/futures.",
        "trap": "Using r instead of (r - q), (r - r_f), or 0 (for futures options!) in the risk-neutral probability p.",
        "los": [
            "Calculate the value of an American and a European call or put option using a one-step and two-step binomial model.",
            "Describe how volatility is captured in the binomial model.",
            "Describe how the value calculated using a binomial model converges as time periods are added.",
            "Define and calculate delta of a stock option.",
            "Explain how the binomial model can be altered to price options on stocks with dividends, stock indices, currencies, and futures.",
        ],
    },
    {
        "code": "VRM-15", "domain_id": "domain-vrm", "obj_id": "obj-vrm-val", "icon": "trending-up",
        "title": "The Black-Scholes-Merton Model", "week": "Week 12", "style": "quant", "study_days": 2,
        "calc": "Calculate d1, d2 = d1 - sigma sqrt(T), BSM call/put prices, lognormal return intervals, and warrant dilution adjustment.",
        "focus": "Master all BSM assumptions (continuous trading, constant vol/r, no jumps/dividends), dividend/FX/futures variants, and Black's approximation.",
        "trap": "Using expected stock return mu instead of risk-free rate r in BSM d1 (risk-neutral valuation replaces mu with r).",
        "los": [
            "Explain the lognormal property of stock prices, the distribution of rates of return, and the calculation of expected return.",
            "Calculate the realized return and historical volatility of a stock.",
            "Describe the assumptions underlying the Black-Scholes-Merton option pricing model.",
            "Calculate the value of a European option on a non-dividend-paying stock using the Black-Scholes-Merton model.",
            "Define implied volatilities and describe how to calculate implied volatilities from market prices of options using the Black-Scholes-Merton model.",
            "Explain how dividends affect the decision to exercise early for American call and put options.",
            "Calculate the value of a European option on a dividend-paying stock, futures, or foreign currency using the Black-Scholes-Merton model.",
            "Describe warrants, calculate the value of a warrant, and calculate the dilution cost of the warrant to existing shareholders.",
        ],
    },
    {
        "code": "VRM-16", "domain_id": "domain-vrm", "obj_id": "obj-vrm-val", "icon": "activity",
        "title": "Option Sensitivity Measures: The 'Greeks'", "week": "Week 13", "style": "quant", "study_days": 2,
        "calc": "Solve simultaneous 2-equation delta+gamma or delta+vega neutral hedges, and compute Taylor P&L = Delta dS + 0.5 Gamma dS^2 + Theta dt.",
        "focus": "Memorize signs of Delta, Gamma, Vega, Theta, Rho for long/short calls & puts, and the BSM PDE tradeoff (long Gamma = negative Theta).",
        "trap": "Trying to make a portfolio gamma-neutral using the underlying stock (stock has zero gamma and zero vega—you need another option!).",
        "los": [
            "Describe and assess the risks associated with naked and covered option positions.",
            "Describe the use of a stop-loss hedging strategy, including its advantages and disadvantages, and explain how this strategy can generate naked and covered option positions.",
            "Calculate the delta of an option.",
            "Explain delta hedging for an option position, including its dynamic aspects.",
            "Define and describe vega, gamma, theta, and rho for option positions and calculate the gamma and vega of an option.",
            "Explain how to implement and maintain a delta-neutral and gamma-neutral position.",
            "Describe the relationship between delta, theta, gamma, and vega.",
            "Calculate the delta, gamma, and vega of a portfolio.",
            "Describe how to implement portfolio insurance and how this strategy compares with delta hedging.",
        ],
    },

    # --- BOOK 1: FOUNDATIONS OF RISK MANAGEMENT (FRM-1..FRM-11) ---
    {
        "code": "FRM-1", "domain_id": "domain-frm", "obj_id": "obj-frm-gov-capm", "icon": "shield",
        "title": "The Building Blocks of Risk Management", "week": "Week 14", "style": "qualitative", "study_days": 1,
        "calc": "Sketch the 6-class risk taxonomy (market, credit, liquidity, operational, legal/reg, business/strategic/reputation) + EL vs UL.",
        "focus": "Differentiate risk management from risk taking, EL (priced/provisioned) vs UL (capitalized), and cross-risk aggregation hurdles.",
        "trap": "Claiming risk management tries to minimize risk (it aligns risk with expected reward/appetite and avoids uncompensated tail risk).",
        "los": [
            "Explain the concept of risk and compare risk management with risk taking.",
            "Evaluate, compare, and apply tools and procedures used to measure and manage risk, including quantitative measures, qualitative risk assessment techniques, and enterprise risk management.",
            "Differentiate between expected loss and unexpected loss and provide examples of each.",
            "Interpret the relationship between risk and reward and explain how conflicts of interest can impact risk management.",
            "Describe and differentiate between the key classes of risks, explain how each type of risk can arise, and assess the potential impact of each type of risk on an organization.",
            "Explain how risk factors can interact with each other and describe challenges in aggregating risk exposures.",
        ],
    },
    {
        "code": "FRM-2", "domain_id": "domain-frm", "obj_id": "obj-frm-gov-capm", "icon": "shield",
        "title": "How Do Firms Manage Financial Risk?", "week": "Week 14", "style": "qualitative", "study_days": 1,
        "calc": "Map the 4 risk-response choices (accept, avoid, transfer, mitigate) and Modigliani-Miller hedging frictions.",
        "focus": "Understand why corporate hedging can add value (taxes, distress costs, underinvestment) and operational/FX/rate hedging pitfalls.",
        "trap": "Assuming hedging always protects shareholders without checking asymmetric upside, liquidity/margin calls, or accounting mismatch.",
        "los": [
            "Compare different strategies that a firm can use to manage its risk exposures and explain situations in which a firm would want to use each strategy.",
            "Explain the relationship between risk appetite and a firm's risk management decisions.",
            "Evaluate some advantages and disadvantages of hedging risk exposures and explain challenges that can arise when implementing a hedging strategy.",
            "Apply appropriate methods to hedge operational and financial risks, including pricing, foreign currency, and interest rate risk.",
            "Assess the impact of risk management tools and instruments, including risk limits and derivatives.",
        ],
    },
    {
        "code": "FRM-3", "domain_id": "domain-frm", "obj_id": "obj-frm-gov-capm", "icon": "lock",
        "title": "The Governance of Risk Management", "week": "Week 14", "style": "qualitative", "study_days": 1,
        "calc": "Draw the 3 Lines of Defense + Board / Risk Committee / Audit Committee / CRO reporting lines.",
        "focus": "Connect post-2008 governance reforms, board independence, CRO independence, and incentive alignment to risk appetite.",
        "trap": "Assigning risk-appetite setting to the CRO alone (the Board approves risk appetite; management/CRO execute and monitor).",
        "los": [
            "Explain changes in regulations and corporate risk governance that occurred as a result of the 2007-2009 financial crisis.",
            "Describe best practices for the governance of a firm's risk management processes.",
            "Explain the risk management role and responsibilities of a firm's board of directors.",
            "Evaluate the relationship between a firm's risk appetite and its business strategy, including the role of incentives.",
            "Illustrate the interdependence of functional units within a firm as it relates to risk management.",
            "Assess the role and responsibilities of a firm's audit committee.",
        ],
    },
    {
        "code": "FRM-4", "domain_id": "domain-frm", "obj_id": "obj-frm-gov-capm", "icon": "workflow",
        "title": "Credit Risk Transfer Mechanisms", "week": "Week 14", "style": "qualitative", "study_days": 1,
        "calc": "Compare CDS, CLN, TRS, CDO/CLO, and SPV bankruptcy-remoteness + originate-to-distribute incentives.",
        "focus": "Distinguish traditional mitigants (collateral, guarantees, netting, syndication) from credit derivatives and subprime securitization flaws.",
        "trap": "Confusing a Total Return Swap (transfers BOTH market and credit risk) with a CDS (transfers ONLY credit/default risk).",
        "los": [
            "Compare different types of credit derivatives, explain their applications, and describe their advantages.",
            "Explain different traditional approaches or mechanisms that firms can use to help mitigate credit risk.",
            "Evaluate the role of credit derivatives in the 2007-2009 financial crisis and explain changes in the credit derivative market that occurred as a result of the crisis.",
            "Explain the process of securitization, describe a special purpose vehicle (SPV), and assess the risk of different business models that banks can use for securitized products.",
        ],
    },
    {
        "code": "FRM-5", "domain_id": "domain-frm", "obj_id": "obj-frm-gov-capm", "icon": "trending-up",
        "title": "Modern Portfolio Theory (MPT) and the Capital Asset Pricing Model (CAPM)", "week": "Week 14", "style": "quant", "study_days": 2,
        "calc": "Drill CAPM E[R], portfolio beta, Sharpe, Treynor, Jensen's alpha, Information Ratio, tracking error, and Sortino ratio.",
        "focus": "Compare CML (total risk sigma, efficient portfolios only) vs SML (systematic risk beta, all assets/portfolios).",
        "trap": "Using standard deviation in Treynor or beta in Sharpe, or dividing Sortino by full standard deviation instead of downside deviation.",
        "los": [
            "Explain Modern Portfolio Theory and interpret the Markowitz efficient frontier.",
            "Interpret the derivation and components of the CAPM.",
            "Describe the assumptions underlying the CAPM.",
            "Interpret and compare the capital market line and the security market line.",
            "Apply the CAPM in calculating the expected return on an asset.",
            "Interpret beta and calculate the beta of a single asset or portfolio.",
            "Calculate, compare, and interpret the following performance measures: the Sharpe performance index, the Treynor performance index, the Jensen performance index, the tracking error, information ratio, and Sortino ratio.",
        ],
    },
    {
        "code": "FRM-6", "domain_id": "domain-frm", "obj_id": "obj-frm-gov-capm", "icon": "trending-up",
        "title": "The Arbitrage Pricing Theory and Multifactor Models of Risk and Return", "week": "Week 15", "style": "quant", "study_days": 1,
        "calc": "Compute factor-model E[R], factor-hedging portfolio weights, and Fama-French 3-factor expected returns.",
        "focus": "Compare APT (no-arbitrage, well-diversified portfolios, few assumptions) vs CAPM, and factor-hedging challenges.",
        "trap": "Using total realized factor returns instead of factor risk premiums (or forgetting Rf) in Fama-French / APT pricing.",
        "los": [
            "Explain the Arbitrage Pricing Theory (APT), describe its assumptions, and compare the APT to the CAPM.",
            "Describe the inputs, including factor betas, to a multifactor model and explain the challenges of using multifactor models in hedging.",
            "Calculate the expected return of an asset using a single-factor and a multifactor model.",
            "Explain how to construct a portfolio to hedge exposure to multiple factors.",
            "Describe and apply the Fama-French three-factor model in estimating asset returns.",
        ],
    },
    {
        "code": "FRM-7", "domain_id": "domain-frm", "obj_id": "obj-frm-erm-crises", "icon": "database",
        "title": "Principles for Effective Data Aggregation and Risk Reporting", "week": "Week 15", "style": "qualitative", "study_days": 1,
        "calc": "Group BCBS 239's 14 principles into 4 pillars: Governance/Infra, Aggregation, Reporting, Supervisory Review.",
        "focus": "Connect poor data lineage/manual spreadsheets to slow crisis aggregation and list properties of strong risk reports.",
        "trap": "Thinking automated aggregation removes human judgment (BCBS 239 still requires manual override controls, documentation, and validation).",
        "los": [
            "Explain the potential benefits of having effective risk data aggregation and reporting.",
            "Explain challenges to the implementation of a strong risk data aggregation and reporting process and the potential impacts of using poor-quality data.",
            "Describe key governance principles related to risk data aggregation and risk reporting.",
            "Describe characteristics of effective data architecture, IT infrastructure, and risk-reporting practices.",
        ],
    },
    {
        "code": "FRM-8", "domain_id": "domain-frm", "obj_id": "obj-frm-erm-crises", "icon": "layers",
        "title": "Enterprise Risk Management and Future Trends", "week": "Week 15", "style": "qualitative", "study_days": 1,
        "calc": "Contrast siloed vs ERM risk management and list the 4 risk-culture levers (tone at top, accountability, challenge, incentives).",
        "focus": "Understand ERM benefits (integrated tail risk, capital allocation), risk culture challenges, and scenario analysis in stress testing/capital planning.",
        "trap": "Thinking ERM eliminates all risk silos operationally (ERM integrates governance, aggregation, and appetite across silos).",
        "los": [
            "Describe Enterprise Risk Management (ERM) and compare an ERM program with a traditional silo-based risk management program.",
            "Describe the motivations for a firm to adopt an ERM initiative.",
            "Explain best practices for the governance and implementation of an ERM program.",
            "Describe risk culture, explain the characteristics of a strong corporate risk culture, and describe challenges to the establishment of a strong risk culture at a firm.",
            "Explain the role of scenario analysis in the implementation of an ERM program and describe its advantages and disadvantages.",
            "Explain the use of scenario analysis in stress testing programs and capital planning.",
        ],
    },
    {
        "code": "FRM-9", "domain_id": "domain-frm", "obj_id": "obj-frm-erm-crises", "icon": "alert-triangle",
        "title": "Learning from Financial Disasters", "week": "Week 15", "style": "qualitative", "study_days": 1,
        "calc": "Build a 1-page table: Case -> Strategy/Instrument -> Primary Risk Failure -> Core Lesson.",
        "focus": "Drill all 14 named cases: 1980s S&L, Lehman, Continental Illinois, Northern Rock, Metallgesellschaft, Niederhoffer, LTCM, London Whale, Barings, Bankers Trust, Orange County, Sachsen LB, VW, Enron, SWIFT.",
        "trap": "Mixing up Metallgesellschaft (stack-and-roll basis + funding liquidity mismatch) with Barings (rogue trader + back-office control failure).",
        "los": [
            "Analyze the following factors that contributed to the given case studies of financial disasters and examine the key lessons learned from these case studies: Interest rate risk (1980s U.S. savings and loan crisis); Funding liquidity risk (Lehman Brothers, Continental Illinois, Northern Rock); Constructing and implementing a hedging strategy (Metallgesellschaft); Model risk (Niederhoffer, Long Term Capital Management, London Whale); Rogue trading and misleading reporting (Barings); Financial engineering (Bankers Trust, Orange County, Sachsen Landesbank); Reputation risk (Volkswagen); Corporate governance (Enron); Cyber risk (SWIFT).",
        ],
    },
    {
        "code": "FRM-10", "domain_id": "domain-frm", "obj_id": "obj-frm-erm-crises", "icon": "alert-triangle",
        "title": "Anatomy of the Great Financial Crisis of 2007-2009", "week": "Week 15", "style": "qualitative", "study_days": 1,
        "calc": "Trace the crisis chain: teaser ARMs + subprime -> CDOs/rating agencies -> ABCP/repo runs -> central bank liquidity facilities.",
        "focus": "Compare institutional incentives (originators, rating agencies, banks, SIVs) and central bank responses (TAF, PDCF, TARP, QE).",
        "trap": "Blaming subprime mortgages alone while missing short-term wholesale funding runs (repo haircuts / ABCP rollovers) as the systemic amplifier.",
        "los": [
            "Describe the historical background and summarize the major events of the 2007-2009 financial crisis.",
            "Describe the build-up to the financial crisis and the factors that played an important role.",
            "Explain the role of subprime mortgages and collateralized debt obligations (CDOs) in the crisis.",
            "Compare the roles of different types of institutions in the financial crisis, including banks, financial intermediaries, mortgage brokers and lenders, and rating agencies.",
            "Describe trends in the short-term wholesale funding markets that contributed to the financial crisis, including their impact on systemic risk.",
            "Describe responses made by central banks in response to the crisis.",
        ],
    },
    {
        "code": "FRM-11", "domain_id": "domain-frm", "obj_id": "obj-frm-erm-crises", "icon": "check-circle-2",
        "title": "GARP Code of Conduct", "week": "Week 15", "style": "qualitative", "study_days": 1,
        "calc": "Memorize the 5 principles: Professional Integrity, Ethical Conduct, Conflicts of Interest, Confidentiality, Fundamental Responsibilities.",
        "focus": "Apply scenario-based judgment on employer vs client conflicts, material nonpublic info, and sanctions for violations.",
        "trap": "Assuming GARP sanctions are purely advisory (violations can trigger suspension or permanent revocation of FRM designation/membership).",
        "los": [
            "Describe the responsibility of each GARP Member with respect to professional integrity, ethical conduct, conflicts of interest, confidentiality of information, and adherence to generally accepted practices in risk management.",
            "Describe the potential consequences of violating the GARP Code of Conduct.",
        ],
    },
]


def classify_lo_verb(text: str) -> str:
    low = text.strip().lower()
    if re.match(r"^(calculate|compute|estimate|construct|determine|solve|derive)\b", low):
        return "calculate"
    if re.match(r"^(compare|contrast|differentiate|distinguish|evaluate|assess)\b", low):
        return "compare"
    if re.match(r"^(apply|analyze|illustrate|identify)\b", low):
        return "apply"
    return "explain"


_TAG_RE = re.compile(r"<[^>]+>")


def _strip_html(raw: str) -> str:
    return re.sub(r"\s+", " ", _TAG_RE.sub(" ", raw or "")).strip()


_KAPLAN_BASE = "https://www.kaplanlearn.com/education/dashboard/index/43ad7da8d481e0992ddedc23d72bfb65"
KAPLAN_BOOK1_NODES: dict[str, int] = {
    "1.1": 5832732, "1.2": 5832733, "1.kc": 5832734,
    "2.1": 5832737, "2.2": 5832738, "2.kc": 5832739,
    "3.1": 5832742, "3.2": 5832743, "3.kc": 5832744,
    "4.1": 5832747, "4.2": 5832748, "4.kc": 5832749,
    "5.1": 5832753, "5.2": 5832754, "5.3": 5832755, "5.kc": 5832756,
    "6.1": 5832759, "6.2": 5832760, "6.kc": 5832761,
    "7.1": 5832764, "7.2": 5832765, "7.kc": 5832766,
    "8.1": 5832769, "8.2": 5832770, "8.kc": 5832771,
    "9.1": 5832775, "9.2": 5832776, "9.3": 5832777, "9.kc": 5832778,
    "10.1": 5832781, "10.kc": 5832782,
    "11.1": 5832785,
}


def _kaplan_url_for(ch_code: str, unit_key: str = "") -> str:
    """Return exact Kaplanlearn node URL when mapped, otherwise dashboard URL."""
    code = ch_code.upper()
    if code.startswith("FRM-"):
        num = code.split("-", 1)[1]
        if unit_key == "key-concepts" and f"{num}.kc" in KAPLAN_BOOK1_NODES:
            return f"{_KAPLAN_BASE}/course/141928356/node/{KAPLAN_BOOK1_NODES[f'{num}.kc']}"
        m = re.match(r"^module\s+(\d+\.\d+)", unit_key, re.IGNORECASE)
        if m and m.group(1) in KAPLAN_BOOK1_NODES:
            return f"{_KAPLAN_BASE}/course/141928356/node/{KAPLAN_BOOK1_NODES[m.group(1)]}"
        if f"{num}.1" in KAPLAN_BOOK1_NODES:
            return f"{_KAPLAN_BASE}/course/141928356/node/{KAPLAN_BOOK1_NODES[f'{num}.1']}"
    return _KAPLAN_BASE


_KAPLAN_MOD_RE = re.compile(r"^(module\s+\d+\.\d+)(?:\s+overview)?\s*:", re.IGNORECASE)
_KAPLAN_KEY_RE = re.compile(r"^(reading\s+\d+\s+key concepts|chapter\s+\d+\s+key|kaplan\s+schweser\s+highlights)", re.IGNORECASE)


def _group_kaplan_units(sections: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Group chapter note sections into Kaplan-style Module X.Y + Key Concepts units."""
    if not sections:
        return []
    groups: list[dict[str, Any]] = []
    by_key: dict[str, dict[str, Any]] = {}
    for sec in sections:
        title = str(sec.get("title") or "").strip()
        m = _KAPLAN_MOD_RE.match(title)
        if m:
            key = m.group(1).lower()
            label = title if ":" in title else key
            if key not in by_key:
                grp = {"key": key, "title": label, "sections": []}
                by_key[key] = grp
                groups.append(grp)
            by_key[key]["sections"].append(sec)
        elif _KAPLAN_KEY_RE.match(title):
            key = "key-concepts"
            if key not in by_key:
                grp = {"key": key, "title": title, "sections": []}
                by_key[key] = grp
                groups.append(grp)
            by_key[key]["sections"].append(sec)
        else:
            key = f"other-{len(groups)}"
            grp = {"key": key, "title": title or "notes", "sections": [sec]}
            groups.append(grp)
    # Require at least one explicit Kaplan module heading to switch to module-unit layout
    if not any(_KAPLAN_MOD_RE.match(str(s.get("title") or "")) for s in sections):
        return []
    return groups


def _chapter_note_sections(code: str, day_part: int = 0) -> list[dict[str, Any]]:
    sections = BOOK1_CHAPTER_NOTES.get(code, [])
    if day_part in (1, 2) and any("part" in s for s in sections):
        return [s for s in sections if s.get("part") == day_part]
    return sections


def build_kaplan_module_unit_html(ch: dict[str, Any], group: dict[str, Any], *, is_key_concepts: bool = False) -> str:
    parts: list[str] = []
    if not is_key_concepts:
        parts.append(
            f"<div class=\"notion-callout callout-info\">"
            f"<span class=\"callout-icon\" data-icon=\"book-open\"></span>"
            f"<div class=\"callout-body\">"
            f"<div class=\"callout-title\">{escape(ch['code'].lower())} · kaplan schwesernotes style summary</div>"
            f"<p><strong>exam trap to watch:</strong> {escape(ch['trap'])}</p>"
            f"</div></div>"
        )
    for sec in group["sections"]:
        parts.append(f"<h3>{escape(sec['title'])}</h3>{sec['html']}")
    return "".join(parts)


def build_unit_html(ch: dict[str, Any], *, day_part: int = 0) -> str:
    bp = BENCHPREP_CHAPTER_META[ch["code"]]
    style_label = (
        "quant + ti ba ii plus pro"
        if ch["style"] == "quant"
        else "qualitative + comparison tables"
        if ch["style"] == "qualitative"
        else "mixed quant & conceptual"
    )
    day_note = (
        "day 1 of 2 — read first half + re-solve examples + 6 practice questions"
        if day_part == 1
        else "day 2 of 2 — read second half + re-solve examples + 10-12 full-chapter mcqs"
        if day_part == 2
        else "single 2h block — full chapter loop + 10-12 timed mcqs"
    )
    note_sections = _chapter_note_sections(ch["code"], day_part)
    notes_html = ""
    if note_sections:
        parts = ["<hr />", "<h3>key notes &amp; examples</h3>"]
        for sec in note_sections:
            parts.append(f"<h4>{escape(sec['title'])}</h4>{sec['html']}")
        notes_html = "".join(parts)
    return (
        f"<div class=\"notion-callout callout-info\">"
        f"<span class=\"callout-icon\" data-icon=\"clock\"></span>"
        f"<div class=\"callout-body\">"
        f"<div class=\"callout-title\">{escape(ch['code'].lower())} · est. {escape(bp['estimated_time'])} · {escape(style_label)}</div>"
        f"<p><strong>session scope:</strong> {escape(day_note)}.</p>"
        f"<p><strong>ti ba ii plus pro / sheet focus:</strong> {escape(ch['calc'])}</p>"
        f"</div></div>"
        f"<h3>active reading prompts (no notes needed)</h3>"
        f"<ul>"
        f"<li><strong>1-subheading look-away rule:</strong> after every 1-2 pages, look away and summarize the section in 2-3 plain-english sentences before reading on.</li>"
        f"<li><strong>core intuition &amp; levers:</strong> {escape(ch['focus'])}</li>"
        f"<li><strong>watch for this garp exam trap:</strong> {escape(ch['trap'])}</li>"
        f"</ul>"
        f"<h3>2-hour execution loop</h3>"
        f"<ul>"
        f"<li><strong>0:00-0:10:</strong> skim yesterday's 1-page sheet &amp; error log, then check the action verbs on the learning objectives above.</li>"
        f"<li><strong>0:10-0:50:</strong> active reading pass in your garp/prep book (keep notes to 1 page max of formulas &amp; compare tables).</li>"
        f"<li><strong>0:50-1:10:</strong> cover solutions and re-solve worked examples closed-book on your calculator (or sketch comparison tables).</li>"
        f"<li><strong>1:15-1:45:</strong> timed closed-book mcqs (~2.5 min/q); put <code>?</code> next to every guess.</li>"
        f"<li><strong>1:45-2:00:</strong> debrief every miss and <code>?</code> guess, then log a 1-line fix rule in the error log below.</li>"
        f"</ul>"
        f"{notes_html}"
    )


def build_curriculum() -> dict[str, Any]:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    dom_by_id = {d["id"]: d for d in DOMAINS}
    obj_map: dict[str, dict[str, Any]] = {}
    for idx, om in enumerate(OBJECTIVES_META, start=1):
        d = dom_by_id[om["domain_id"]]
        obj_map[om["id"]] = {
            "id": om["id"],
            "index": idx,
            "domain_id": d["id"],
            "domain_title": d["title"],
            "domain_weight": d["weight"],
            "domain_weight_label": d["weight_label"],
            "title": om["title"],
            "skills": [],
            "linked_modules": [],
            "quiz_questions": [],
            "study_questions": [],
            "flashcards": [],
            "gemini_prompt": "",
        }

    modules: list[dict[str, Any]] = []
    lp_modules: dict[str, list[str]] = {d["lp_id"]: [] for d in DOMAINS}
    dom_modules: dict[str, list[str]] = {d["id"]: [] for d in DOMAINS}
    dom_objs: dict[str, list[str]] = {d["id"]: [] for d in DOMAINS}
    for om in OBJECTIVES_META:
        dom_objs[om["domain_id"]].append(om["id"])

    domain_order = {d["id"]: idx for idx, d in enumerate(DOMAINS)}
    ordered_chapters = sorted(CHAPTERS, key=lambda c: domain_order[c["domain_id"]])

    total_units = 0
    for m_idx, ch in enumerate(ordered_chapters, start=1):
        code_slug = ch["code"].lower()
        mod_id = f"frm-{m_idx:02d}-{code_slug}"
        dom = dom_by_id[ch["domain_id"]]
        obj = obj_map[ch["obj_id"]]
        bp = BENCHPREP_CHAPTER_META[ch["code"]]

        lo_entries: list[dict[str, str]] = []
        for lo_text in ch["los"]:
            s_idx = len(obj["skills"])
            obj["skills"].append(lo_text)
            lo_entries.append({
                "skill_key": f"{obj['id']}::{s_idx}",
                "verb": classify_lo_verb(lo_text),
                "text": lo_text,
            })

        def _unit_headings(day_part: int) -> list[dict[str, str]]:
            h = [
                {"title": "active reading prompts (no notes needed)"},
                {"title": "2-hour execution loop"},
            ]
            secs = _chapter_note_sections(ch["code"], day_part)
            if secs:
                h.append({"title": "garp benchprep notes"})
                h.extend({"title": s["title"]} for s in secs)
            return h

        def _unit_notes_text(day_part: int) -> str:
            secs = _chapter_note_sections(ch["code"], day_part)
            return " ".join(f"{s['title']} {_strip_html(s['html'])}" for s in secs)

        kaplan_groups = _group_kaplan_units(BOOK1_CHAPTER_NOTES.get(ch["code"], []))
        if kaplan_groups:
            content_groups = [g for g in kaplan_groups if g["key"] != "key-concepts"]
            units = []
            lo_idx = 0
            for g_idx, grp in enumerate(kaplan_groups, start=1):
                is_kc = grp["key"] == "key-concepts"
                if is_kc:
                    unit_los = []
                else:
                    # Distribute LOs evenly across the module units
                    remaining_mods = max(1, len(content_groups) - sum(1 for pg in kaplan_groups[:g_idx - 1] if pg["key"] != "key-concepts"))
                    take = max(0, (len(lo_entries) - lo_idx + remaining_mods - 1) // remaining_mods)
                    unit_los = lo_entries[lo_idx:lo_idx + take]
                    lo_idx += take
                units.append({
                    "id": f"{mod_id}-u{g_idx:02d}",
                    "index": g_idx,
                    "title": grp["title"],
                    "is_quiz": False,
                    "is_exercise": False,
                    "url": bp["url"],
                    "kaplan_url": _kaplan_url_for(ch["code"], grp["key"]),
                    "garp_url": bp["url"],
                    "lo_items": unit_los,
                    "headings": [{"title": s["title"]} for s in grp["sections"]],
                    "search_text": f"{ch['code']} {ch['title']} {grp['title']} " + " ".join(
                        f"{s['title']} {_strip_html(s['html'])}" for s in grp["sections"]
                    ),
                    "html": build_kaplan_module_unit_html(ch, grp, is_key_concepts=is_kc),
                })
        elif ch["study_days"] == 2 and len(lo_entries) >= 2:
            split = (len(lo_entries) + 1) // 2
            units = [
                {
                    "id": f"{mod_id}-u01",
                    "index": 1,
                    "title": f"{ch['code'].lower()} day 1: first half + examples + 6 mcqs",
                    "is_quiz": False,
                    "is_exercise": False,
                    "url": bp["url"],
                    "kaplan_url": _kaplan_url_for(ch["code"]),
                    "garp_url": bp["url"],
                    "lo_items": lo_entries[:split],
                    "headings": _unit_headings(1),
                    "search_text": f"{ch['code']} {ch['title']} day 1 {ch['focus']} {ch['trap']} " + " ".join(x["text"] for x in lo_entries[:split]) + " " + _unit_notes_text(1),
                    "html": build_unit_html(ch, day_part=1),
                },
                {
                    "id": f"{mod_id}-u02",
                    "index": 2,
                    "title": f"{ch['code'].lower()} day 2: second half + full-chapter mcqs",
                    "is_quiz": False,
                    "is_exercise": False,
                    "url": bp["url"],
                    "kaplan_url": _kaplan_url_for(ch["code"]),
                    "garp_url": bp["url"],
                    "lo_items": lo_entries[split:],
                    "headings": _unit_headings(2),
                    "search_text": f"{ch['code']} {ch['title']} day 2 {ch['focus']} {ch['trap']} " + " ".join(x["text"] for x in lo_entries[split:]) + " " + _unit_notes_text(2),
                    "html": build_unit_html(ch, day_part=2),
                },
            ]
        else:
            units = [
                {
                    "id": f"{mod_id}-u01",
                    "index": 1,
                    "title": f"{ch['code'].lower()}: 2h active-reading cockpit",
                    "is_quiz": False,
                    "is_exercise": False,
                    "url": bp["url"],
                    "kaplan_url": _kaplan_url_for(ch["code"]),
                    "garp_url": bp["url"],
                    "lo_items": lo_entries,
                    "headings": _unit_headings(0),
                    "search_text": f"{ch['code']} {ch['title']} {ch['focus']} {ch['trap']} " + " ".join(ch["los"]) + " " + _unit_notes_text(0),
                    "html": build_unit_html(ch, day_part=0),
                },
            ]

        total_units += len(units)
        mod_title = f"[{ch['code']}] {ch['title']}"
        mod_fc = {
            "id": f"fc-{mod_id}-trap",
            "front": f"[{ch['code']}] Watch-out trap in {ch['title']}?",
            "back": ch["trap"],
            "tag": ch["code"].lower(),
            "unit_index": 1,
            "match_type": "heading",
            "match_key": "active reading prompts (no notes needed)",
        }
        mod_fc_focus = {
            "id": f"fc-{mod_id}-focus",
            "front": f"[{ch['code']}] Core mental model for {ch['title']}?",
            "back": ch["focus"],
            "tag": ch["code"].lower(),
            "unit_index": 1,
            "match_type": "heading",
            "match_key": "active reading prompts (no notes needed)",
        }

        lo_preview = "\n".join(f"- {lo}" for lo in ch["los"])
        modules.append({
            "id": mod_id,
            "slug": mod_id,
            "index": m_idx,
            "code": ch["code"],
            "study_days": ch["study_days"],
            "estimated_time": bp["estimated_time"],
            "title": mod_title,
            "icon": ch["icon"],
            "domain_id": dom["id"],
            "learning_path_title": dom["lp_title"],
            "learning_path_url": BENCHPREP_PLAN_URL,
            "linked_objective_ids": [obj["id"]],
            "unit_count": len(units),
            "image_count": 0,
            "url": bp["url"],
            "gemini_prompt": (
                f"You are a GARP FRM Part I (2027) exam coach.\n\n"
                f"Test me on {ch['code']}: {ch['title']} ({dom['title']}, {dom['weight_label']} of exam).\n\n"
                f"Official 2027 Learning Objectives:\n{lo_preview}\n\n"
                f"Ask one realistic FRM Part I MCQ or numerical calculation at a time (including TI BA II Plus Pro steps where applicable), "
                f"wait for my answer, explain any subtle distractor or sign trap, and after 5 questions output a JSON block with "
                f"score (0-100), summary, strengths, gaps, and next_steps."
            ),
            "units": units,
            "quiz_questions": [],
            "study_questions": [
                f"[{ch['code']}] {ch['focus']}",
                f"[{ch['code']}] What is the classic GARP trap here? ({ch['trap']})",
            ],
            "flashcards": [mod_fc, mod_fc_focus],
        })

        obj["linked_modules"].append({
            "id": mod_id,
            "slug": mod_id,
            "index": m_idx,
            "title": mod_title,
            "icon": ch["icon"],
            "unit_count": len(units),
        })
        if len(obj["flashcards"]) < 8:
            obj["flashcards"].append(mod_fc)
        if len(obj["study_questions"]) < 5:
            obj["study_questions"].append(f"[{ch['code']}] {ch['focus']}")
        lp_modules[dom["lp_id"]].append(mod_id)
        dom_modules[dom["id"]].append(mod_id)

    for obj in obj_map.values():
        skills_md = "\n".join(f"- {s}" for s in obj["skills"][:18])
        obj["gemini_prompt"] = (
            f"You are a GARP FRM Part I (2027) exam coach.\n\n"
            f"Quiz me across: {obj['title']} ({obj['domain_title']}, {obj['domain_weight_label']}).\n"
            f"Key LOs:\n{skills_md}\n\n"
            f"Ask 6 tough mixed questions one at a time, then output JSON with score, summary, strengths, gaps, and next_steps."
        )

    domains_out = [
        {
            "id": d["id"],
            "code": d["code"],
            "title": d["title"],
            "weight_label": d["weight_label"],
            "weight": d["weight"],
            "weight_min": d["weight_min"],
            "weight_max": d["weight_max"],
            "icon": d["icon"],
            "objective_ids": dom_objs[d["id"]],
            "module_ids": dom_modules[d["id"]],
        }
        for d in DOMAINS
    ]

    learning_paths_out = [
        {
            "id": d["lp_id"],
            "index": idx,
            "code": d["code"],
            "domain_id": d["id"],
            "title": d["lp_title"],
            "url": BENCHPREP_PLAN_URL,
            "module_ids": lp_modules[d["lp_id"]],
        }
        for idx, d in enumerate(DOMAINS, start=1)
    ]

    objectives_out = [obj_map[om["id"]] for om in OBJECTIVES_META]
    total_skills = sum(len(o["skills"]) for o in objectives_out)

    return {
        "meta": {
            "exam_code": "FRM-P1-2027",
            "title": "GARP 2027 FRM Part I",
            "subtitle": "All 62 Part I readings aligned to GARP Learning (FRM -> QA -> FMP -> VRM) with official 2027 Learning Objectives",
            "generated_at": now,
            "total_domains": len(domains_out),
            "total_objectives": len(objectives_out),
            "total_skills": total_skills,
            "total_modules": len(modules),
            "total_units": total_units,
        },
        "skills_measured": {
            "audience_html": (
                "<p><strong>2027 GARP FRM Part I Exam:</strong> 100 equally weighted multiple-choice questions in 4 hours (May 8-13, 2027). "
                "Aligned to GARP Learning sequence: <strong>Foundations of Risk Management (20%) &rarr; Quantitative Analysis (20%) &rarr; "
                "Financial Markets and Products (30%) &rarr; Valuation and Risk Models (30%)</strong>.</p>"
            ),
        },
        "domains": domains_out,
        "objectives": objectives_out,
        "learning_paths": learning_paths_out,
        "modules": modules,
    }


def build_study_notes() -> dict[str, Any]:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    paths = [
        {
                "id": "lp-02",
                "index": 2,
                "domain_id": "domain-qa",
                "domain_code": "qa",
                "weight_label": "20%",
                "title": "Book 2: Quantitative Analysis — Core Formula & Trap Sheet",
                "summary": "Probability, distributions, OLS regression diagnostics, ARMA stationarity, EWMA/GARCH volatility precursors, simulation variance reduction, and ML evaluation.",
                "objective_ids": ["obj-qa-prob", "obj-qa-reg", "obj-qa-ts-ml"],
                "path_diagrams": [
                    {
                        "id": "diag-frm-qa-map",
                        "title": "Quantitative Analysis Toolkit Flow",
                        "caption": "Probability and sampling feed OLS diagnostics and stationary ARMA forecasting, which power risk estimation in Books 3 and 4.",
                        "mermaid": "flowchart LR\n  P[\"Probability (QA-1 to QA-4)\"] --> S[\"Moments and Tests (QA-5 to QA-6)\"]\n  S --> R[\"OLS and Diagnostics (QA-7 to QA-9)\"]\n  S --> T[\"ARMA and Unit Roots (QA-10 to QA-11)\"]\n  R --> M[\"Simulation and ML (QA-12 to QA-15)\"]\n  T --> M",
                    }
                ],
                "modules": [
                    {
                        "module_id": "frm-12-qa-1",
                        "index": 1,
                        "title": "Probability, Bayes & Moments (QA-1 to QA-5)",
                        "essential_concepts": [
                            {
                                "topic": "Bayes' Rule & Linear Transformations",
                                "layman": "Bayes updates a prior probability with new evidence; linear scaling stretches standard deviation by |a| and variance by a^2.",
                                "must_know": [
                                    "Bayes' theorem: $P(A|B) = \\frac{P(B|A)P(A)}{P(B)}$ where $P(B) = \\sum_i P(B|A_i)P(A_i)$.",
                                    "For $Y = aX + b$: $E[Y] = aE[X]+b$, $\\text{Var}(Y) = a^2\\text{Var}(X)$, $\\sigma_Y = |a|\\sigma_X$, skewness flips sign if $a < 0$, kurtosis is unchanged.",
                                    "Portfolio variance: $\\text{Var}(w_1 X_1 + w_2 X_2) = w_1^2\\sigma_1^2 + w_2^2\\sigma_2^2 + 2w_1 w_2 \\rho_{12}\\sigma_1\\sigma_2$.",
                                ],
                                "example": "If $R_p = 0.6 R_1 + 0.4 R_2$ with $\\sigma_1=10\\%, \\sigma_2=20\\%, \\rho=0.25$: $\\text{Var} = 0.36(0.01) + 0.16(0.04) + 2(0.24)(0.25)(0.02) = 0.0124 \\Rightarrow \\sigma_p = 11.14\\%$.",
                                "exam_trap": "Mutually exclusive events with nonzero probability are NEVER independent ($P(A\\cap B)=0 \\neq P(A)P(B)$).",
                            },
                            {
                                "topic": "OLS Diagnostics & Time Series Stationarity (QA-7 to QA-12)",
                                "layman": "Regression errors bias inference before they bias slopes; stationary AR(1) series pull forecasts back toward their long-run mean.",
                                "must_know": [
                                    "Heteroskedasticity and multicollinearity leave OLS coefficients **unbiased** (still consistent), but distort standard errors/t-stats; use White robust SEs or GLS.",
                                    "Omitted relevant variable correlated with included regressors **biases** OLS coefficients; irrelevant variable inflates variance.",
                                    "AR(1) $y_t = c + \\phi y_{t-1} + \\varepsilon_t$ is covariance stationary when $|\\phi| < 1$, with long-run mean $\\mu = \\frac{c}{1-\\phi}$ and lag-$k$ ACF $\\rho_k = \\phi^k$.",
                                    "Jarque-Bera test: $JB = \\frac{n}{6}\\left(S^2 + \\frac{(K-3)^2}{4}\\right) \\sim \\chi^2_2$ (uses **excess** kurtosis $K-3$).",
                                ],
                                "example": "AR(1) $y_t = 0.02 + 0.6 y_{t-1} + \\varepsilon_t$ has mean-reverting level $0.02 / (1 - 0.6) = 0.05$.",
                                "exam_trap": "Stationarity in lag-operator form requires characteristic roots to lie **outside** the unit circle.",
                            },
                        ],
                        "flashcards": [
                            {"id": "sn-qa-1", "front": "Does heteroskedasticity bias OLS coefficient estimates?", "back": "No. OLS remains unbiased and consistent, but standard errors are biased (making t-stats/F-stats unreliable unless White robust SEs are used).", "tag": "qa-9"},
                            {"id": "sn-qa-2", "front": "What is the Jarque-Bera statistic formula?", "back": "$JB = \\frac{n}{6}\\left(S^2 + \\frac{(K-3)^2}{4}\\right)$, tested against $\\chi^2_2$ with 2 degrees of freedom.", "tag": "qa-12"},
                        ],
                    }
                ],
            },
            {
                "id": "lp-03",
                "index": 3,
                "domain_id": "domain-fmp",
                "domain_code": "fmp",
                "weight_label": "30%",
                "title": "Book 3: Financial Markets & Products — Core Formula & Trap Sheet",
                "summary": "Hedging with futures, covered IRP, forward/commodity pricing, put-call parity, bond duration/convexity, MBS prepayments, T-bond CTD, and swap valuation.",
                "objective_ids": ["obj-fmp-inst", "obj-fmp-fwd", "obj-fmp-opt", "obj-fmp-fi-swaps"],
                "path_diagrams": [
                    {
                        "id": "diag-frm-fmp-map",
                        "title": "Derivatives & Fixed-Income Pricing Links",
                        "caption": "No-arbitrage cost-of-carry links spot prices to forwards, FX parity, and swaps, while spot rates bootstrap into bond and MBS valuation.",
                        "mermaid": "flowchart LR\n  Inst[\"Institutions and CCPs (FMP-1 to FMP-6)\"] --> Fwd[\"Hedging, FX Parity and Cost of Carry (FMP-7 to FMP-11)\"]\n  Fwd --> Opt[\"Options, Put-Call Parity and Exotics (FMP-12 to FMP-15)\"]\n  Opt --> FI[\"Rates, Bonds, MBS, Rate Futures and Swaps (FMP-16 to FMP-20)\"]",
                    }
                ],
                "modules": [
                    {
                        "module_id": "frm-34-fmp-8",
                        "index": 1,
                        "title": "Futures Hedging, FX & Forward Pricing (FMP-8 to FMP-13)",
                        "essential_concepts": [
                            {
                                "topic": "Optimal Hedge Ratio, Cost of Carry & FX Parity",
                                "layman": "Match futures sensitivity to spot sensitivity, adjust for daily mark-to-market (tailing), and price forwards by funding cost minus asset yield.",
                                "must_know": [
                                    "Minimum-variance hedge ratio: $h^* = \\rho\\frac{\\sigma_S}{\\sigma_F}$; tailed contract count $N^* = h^*\\frac{V_S}{V_F}$ (using spot/futures dollar values).",
                                    "Equity beta adjustment: $N^* = (\\beta^* - \\beta)\\frac{V_P}{F \\times \\text{multiplier}}$.",
                                    "Financial forward price: $F_0 = (S_0 - I)e^{rT}$ (discrete income) or $F_0 = S_0 e^{(r-q)T}$ (yield); commodity with storage $u$ and convenience yield $y$: $F_0 = S_0 e^{(r+u-y)T}$.",
                                    "Covered IRP (quote $S$ as Quote/Base): $F = S\\frac{1+r_{\\text{quote}}}{1+r_{\\text{base}}}$ (or $S e^{(r_{\\text{quote}}-r_{\\text{base}})T}$).",
                                    "Put-call parity (European): $c + K e^{-rT} = p + S_0 - D$.",
                                ],
                                "example": "To cut beta from 1.2 to 0.8 on a \\$50M portfolio when S&P futures price $\\times$ multiplier = \\$250,000: $N^* = (0.8 - 1.2) \\times 50,000,000 / 250,000 = -80$ (short 80 contracts).",
                                "exam_trap": "Contango ($F_0 > S_0$) vs Normal Backwardation ($F_0 < E[S_T]$) are NOT opposites of the same curve—one compares to spot, the other to expected future spot.",
                            },
                            {
                                "topic": "Rates, MBS Prepayments, CTD & Swaps (FMP-16 to FMP-20)",
                                "layman": "Bond prices move linearly with duration and bend upward with convexity; mortgages prepay when rates fall, giving MBS negative convexity.",
                                "must_know": [
                                    "Price change: $\\frac{\\Delta P}{P} \\approx -D_{\\text{mod}}\\Delta y + \\frac{1}{2} C (\\Delta y)^2$.",
                                    "MBS prepayment conversion: $\\text{SMM} = 1 - (1 - \\text{CPR})^{1/12}$; 100% PSA ramps CPR linearly by 0.2%/mo to 6.0% at month 30.",
                                    "Treasury bond futures delivery cost: $\\text{Quoted Bond Price} - (\\text{Futures Price} \\times \\text{CF})$ (accrued interest cancels in invoice minus dirty purchase!).",
                                    "Interest rate swap value to fixed receiver: $V_{\\text{swap}} = B_{\\text{fixed}} - B_{\\text{float}}$, where $B_{\\text{float}}$ resets to par right after each coupon date.",
                                ],
                                "example": "If CPR = 6%, $\\text{SMM} = 1 - (0.94)^{1/12} = 0.005143$ (0.5143% per month).",
                                "exam_trap": "TI BA II Plus Pro `BOND` worksheet computes **Modified Duration (`MOD`)** directly—the standard BA II Plus does not.",
                            },
                        ],
                        "flashcards": [
                            {"id": "sn-fmp-1", "front": "When yields are ABOVE 6% (notional coupon), which Treasury bond tends to be Cheapest-to-Deliver (CTD)?", "back": "Low-coupon, long-maturity (HIGH duration) bonds.", "tag": "fmp-19"},
                            {"id": "sn-fmp-2", "front": "How do IO and PO MBS tranches react when interest rates rise?", "back": "PO falls sharply (slower prepayments extend principal); IO often RISES at moderate rate hikes because interest payments last longer.", "tag": "fmp-18"},
                        ],
                    }
                ],
            },
            {
                "id": "lp-04",
                "index": 4,
                "domain_id": "domain-vrm",
                "domain_code": "vrm",
                "weight_label": "30%",
                "title": "Book 4: Valuation & Risk Models — Core Formula & Trap Sheet",
                "summary": "VaR vs Expected Shortfall, EWMA & GARCH(1,1), credit EL/UL & Vasicek, DV01/KR01/barbells, binomial trees, Black-Scholes-Merton, and Greeks.",
                "objective_ids": ["obj-vrm-var", "obj-vrm-credit-op", "obj-vrm-val"],
                "path_diagrams": [
                    {
                        "id": "diag-frm-vrm-map",
                        "title": "Valuation & Risk Measurement Architecture",
                        "caption": "Conditional volatility feeds VaR/ES, credit models separate expected vs unexpected loss, and Greeks/KR01 hedge option and bond books.",
                        "mermaid": "flowchart LR\n  Vol[\"EWMA and GARCH(1,1) (VRM-3)\"] --> VaR[\"VaR and Expected Shortfall (VRM-1 to VRM-2)\"]\n  CR[\"Hazard Rates, Vasicek and Op Risk (VRM-4 to VRM-8)\"] --> Cap[\"Economic and Regulatory Capital\"]\n  FI[\"DV01, Convexity and KR01 (VRM-9 to VRM-13)\"] --> Hedge[\"Dynamic and Multi-Key Hedging\"]\n  Opt[\"Binomial Trees, BSM and Greeks (VRM-14 to VRM-16)\"] --> Hedge",
                    }
                ],
                "modules": [
                    {
                        "module_id": "frm-47-vrm-1",
                        "index": 1,
                        "title": "VaR, Volatility, Credit, Fixed Income & BSM Greeks (VRM-1 to VRM-16)",
                        "essential_concepts": [
                            {
                                "topic": "VaR, ES, EWMA & GARCH(1,1)",
                                "layman": "VaR draws a single quantile line (and can break subadditivity); ES averages the tail beyond VaR; EWMA and GARCH update today's variance from yesterday's shock.",
                                "must_know": [
                                    "1-tailed normal VaR z-scores: 95% -> $1.645$, 99% -> $2.326$; $\\text{VaR}_{T} = \\text{VaR}_{1}\\sqrt{T}$ under i.i.d. zero-mean normal returns.",
                                    "Normal Expected Shortfall: $\\text{ES}_\\alpha = \\mu + \\sigma \\frac{\\phi(z_\\alpha)}{1-\\alpha}$ (for loss, always $\\ge \\text{VaR}_\\alpha$ and coherent!).",
                                    "EWMA: $\\sigma_n^2 = \\lambda\\sigma_{n-1}^2 + (1-\\lambda)u_{n-1}^2$; GARCH(1,1): $\\sigma_n^2 = \\omega + \\alpha u_{n-1}^2 + \\beta\\sigma_{n-1}^2$ with $V_L = \\frac{\\omega}{1-\\alpha-\\beta}$ and persistence $\\alpha+\\beta < 1$.",
                                ],
                                "example": "If GARCH(1,1) has $\\omega = 0.000002, \\alpha = 0.08, \\beta = 0.90$, then $V_L = 0.000002 / 0.02 = 0.0001 \\Rightarrow \\sigma_L = 1\\%$/day.",
                                "exam_trap": "Update **variance** ($\\sigma^2$), never volatility ($\\sigma$), inside EWMA and GARCH recursions before taking the square root.",
                            },
                            {
                                "topic": "Credit EL/UL, DV01/KR01, Binomial Trees & Greeks",
                                "layman": "Reserves cover Expected Loss while Capital covers Unexpected Loss; binomial trees check early exercise at every node; stock cannot hedge Gamma.",
                                "must_know": [
                                    "Unconditional PD over $t$ years with constant hazard $\\lambda$: $PD(t) = 1 - e^{-\\lambda t}$; credit $EL = PD \\times LGD \\times EAD$; binomial loan $UL = \\sqrt{PD(1-PD)} \\times LGD \\times EAD$.",
                                    "DV01 hedge: $F_{\\text{hedge}} = -F_{\\text{port}}\\frac{\\text{DV01}_{\\text{port}}}{\\text{DV01}_{\\text{hedge}}}$; sequential KR01 hedging starts from the longest maturity inward.",
                                    "Binomial risk-neutral probability: $p = \\frac{e^{(r-q)\\Delta t} - d}{u - d}$ with $u = e^{\\sigma\\sqrt{\\Delta t}}, d = 1/u$.",
                                    "Delta-Gamma-Vega hedging: match Gamma or Vega **first** using traded options, then neutralize residual Delta using the underlying stock.",
                                ],
                                "example": "If a portfolio has $\\Gamma = -2,000$ and an option has $\\Delta=0.5, \\Gamma=0.4$, buy $2000/0.4 = +5,000$ options (adding $+2,500$ delta), then short $2,500$ shares.",
                                "exam_trap": "You CANNOT neutralize Gamma or Vega with shares of stock because linear stock has $\\Gamma = 0$ and $\\nu = 0$.",
                            },
                        ],
                        "flashcards": [
                            {"id": "sn-vrm-1", "front": "Which coherent risk measure axiom does VaR violate?", "back": "Subadditivity: $\\text{VaR}(A+B)$ can exceed $\\text{VaR}(A) + \\text{VaR}(B)$ for skewed/discrete portfolios.", "tag": "vrm-1"},
                            {"id": "sn-vrm-2", "front": "What is the risk-neutral probability $p$ for a binomial tree on a FUTURES contract?", "back": "$p = \\frac{1 - d}{u - d}$ because futures have zero drift ($q = r$, so $e^{(r-r)\\Delta t} = 1$).", "tag": "vrm-14"},
                        ],
                    }
                ],
            },
            {
                "id": "lp-01",
                "index": 1,
                "domain_id": "domain-frm",
                "domain_code": "frm",
                "weight_label": "20%",
                "title": "Book 1: Foundations of Risk Management — Core Formula & Trap Sheet",
                "summary": "Governance & ERM, CAPM/APT & performance ratios, BCBS 239 data aggregation, financial disasters table, 2007-2009 crisis, and GARP Code of Conduct.",
                "objective_ids": ["obj-frm-gov-capm", "obj-frm-erm-crises"],
                "path_diagrams": [
                    {
                        "id": "diag-frm-b1-map",
                        "title": "Foundations: Governance, Pricing & Crisis Lessons",
                        "caption": "Risk governance and data aggregation set the guardrails; CAPM/APT price systematic risk; historical disasters prove how models and liquidity break.",
                        "mermaid": "flowchart LR\n  Gov[\"Governance, Appetite and ERM (FRM-1 to FRM-3, FRM-8)\"] --> Data[\"BCBS 239 Data and CRT (FRM-4, FRM-7)\"]\n  Capm[\"CAPM, Ratios and APT (FRM-5 to FRM-6)\"] --> Ev[\"Market Risk Pricing\"]\n  Hist[\"Disasters, 2008 Crisis and Ethics (FRM-9 to FRM-11)\"] --> Gov",
                    }
                ],
                "modules": [
                    {
                        "module_id": "frm-01-frm-1",
                        "index": 1,
                        "title": "Building Blocks, Governance & Credit Risk Transfer (FRM-1 to FRM-4)",
                        "essential_concepts": [
                            {
                                "topic": "Risk Typology, EL/UL, VaR/ES & RAROC (FRM-1 to FRM-2)",
                                "layman": "Expected loss is priced into margins; economic capital absorbs unexpected loss; RAROC checks whether return beats cost of equity.",
                                "must_know": [
                                    "Loan Expected Loss: $EL = EAD \\times LGD \\times PD$; $RAROC = \\frac{\\text{After-Tax Net Risk-Adjusted Expected Return}}{\\text{Economic Capital}} > \\text{Cost of Equity}$.",
                                    "Operational risk (BCBS) includes legal, cyber, data privacy, AML, and rogue trading, and excludes business, strategic, and reputational risk.",
                                    "Three Lines of Defense: (1) business line -> (2) independent risk management -> (3) internal audit.",
                                    "Risk profile < Risk appetite (willing to accept) < Risk capacity (max before insolvency/regulatory breach).",
                                ],
                                "example": "Exchange derivatives standardize contracts (low counterparty risk, higher basis risk); OTC derivatives customize terms (low basis risk, higher bilateral counterparty risk unless cleared).",
                                "exam_trap": "Diversified equity investors diversify firm-specific risk themselves; firm-level hedging adds value via lower financial distress and planning stability.",
                            },
                            {
                                "topic": "Governance, Post-Crisis Rules & Securitization (FRM-3 to FRM-4)",
                                "layman": "Separate CEO and Chairman, separate Risk and Audit committees, enforce Tier 1/2 limits, and keep 5% skin in the game on securitizations.",
                                "must_know": [
                                    "SOX (2002/2003): CEO & CFO personally certify SEC reports; Dodd-Frank (2010): OLA, Living Wills, Volcker Rule, DFAST/CCAR (9-quarter horizon, 4.5% CET1).",
                                    "Basel III adds 30-day LCR, 1-year NSFR, and 3% leverage ratio; no manager (including CEO) may exclude a limit breach from the daily exception report.",
                                    "SEC Section 15G (Dodd-Frank 941): securitizers (including CLOs) must retain at least 5% credit risk unhedged.",
                                ],
                                "example": "In OTD securitization, banks broke true risk transfer by holding ~50% of AA-rated ABS in levered off-balance-sheet ABCP conduits/SIVs.",
                                "exam_trap": "Basel standards are NOT legally binding; national regulators implement them.",
                            },
                        ],
                        "flashcards": [
                            {"id": "sn-frm-b1-1", "front": "What is the difference between Risk Appetite and Risk Capacity?", "back": "Risk appetite is the risk a firm is willing to accept; risk capacity is the maximum risk it can absorb before insolvency or regulatory breach.", "tag": "frm-2"},
                            {"id": "sn-frm-b1-2", "front": "What % of credit risk must securitizers retain unhedged under SEC Section 15G?", "back": "At least 5% ('skin in the game').", "tag": "frm-4"},
                        ],
                    },
                    {
                        "module_id": "frm-05-frm-5",
                        "index": 2,
                        "title": "CAPM Ratios & Multifactor Models (FRM-5 to FRM-6)",
                        "essential_concepts": [
                            {
                                "topic": "CAPM, Performance Ratios & APT (FRM-5 to FRM-6)",
                                "layman": "Sharpe prices total risk, Treynor and Jensen price beta risk, Information Ratio prices active tracking error, and Sortino penalizes only downside volatility.",
                                "must_know": [
                                    "Sharpe $= \\frac{R_p - R_f}{\\sigma_p}$ (use for total portfolio); Treynor $= \\frac{R_p - R_f}{\\beta_p}$ (use for well-diversified sub-portfolios).",
                                    "Jensen's alpha $\\alpha = R_p - [R_f + \\beta_p(R_m - R_f)]$; Information Ratio $= \\frac{R_p - R_b}{\\text{TE}}$; Sortino $= \\frac{R_p - MAR}{\\sigma_{\\text{downside}}}$.",
                                    "APT (Ross 1976) requires only systematic factors, diversification, and no-arbitrage (no normality or mean-variance utility required).",
                                    "Fama-French 3-factor model adds SMB (size) and HML (book-to-market value/distress); 5-factor adds RMW and CMA (making HML redundant).",
                                ],
                                "example": "If $R_p = 12\\%, R_f = 3\\%, \\beta_p = 1.2, \\sigma_p = 15\\%, R_m = 10\\%$: Sharpe $= 0.60$, Treynor $= 7.5\\%$, Jensen's $\\alpha = 12 - (3 + 1.2\\times 7) = +0.6\\%$.",
                                "exam_trap": "CML applies ONLY to efficient portfolios (using $\\sigma$); SML applies to ALL individual assets and portfolios (using $\\beta$).",
                            },
                        ],
                        "flashcards": [
                            {"id": "sn-frm-1", "front": "Which ratio compares excess return over a benchmark to tracking error?", "back": "Information Ratio = $(R_p - R_b) / \\sigma(R_p - R_b)$.", "tag": "frm-5"},
                            {"id": "sn-frm-b1-3", "front": "Which errors matter 10x more in mean-variance optimization (Chopra & Ziemba)?", "back": "Errors in estimating expected returns (means) are at least 10x more important than errors in variances/covariances.", "tag": "frm-5"},
                        ],
                    },
                    {
                        "module_id": "frm-07-frm-7",
                        "index": 3,
                        "title": "BCBS 239 Data Aggregation & ERM (FRM-7 to FRM-8)",
                        "essential_concepts": [
                            {
                                "topic": "BCBS 239 (14 Principles), Risk Culture & Scenario Analysis",
                                "layman": "Accurate automated data feeds enterprise-wide ERM, scenario stress testing, and strong risk culture.",
                                "must_know": [
                                    "BCBS 239: P1-2 Governance & Architecture/IT; P3-6 Aggregation (Accuracy, Completeness, Timeliness, Adaptability); P7-11 Reporting; P12-14 Supervisory Review.",
                                    "FSB 4 Risk Culture Indicators: Accountability, Effective communication & challenge, Incentives, Tone from the top.",
                                    "Behavioral traps (Box 8.3): anchoring, framing, groupthink, herding, home bias, loss aversion, mental accounting, ostrich effect.",
                                ],
                                "example": "Northern Rock (Box 8.1) is a classic cross-over risk: credit/business strategy weakness triggered a wholesale funding liquidity collapse.",
                                "exam_trap": "No bank met the original 2016 BCBS 239 full compliance deadline; reporting (P7-11) generally scored higher than aggregation (P3-6) and architecture (P2).",
                            },
                        ],
                        "flashcards": [
                            {"id": "sn-frm-b1-4", "front": "What are the 4 data model types in BCBS 239 data architecture?", "back": "Semantic, conceptual, logical, and physical.", "tag": "frm-7"},
                        ],
                    },
                    {
                        "module_id": "frm-09-frm-9",
                        "index": 4,
                        "title": "Financial Disasters, GFC & GARP Code of Conduct (FRM-9 to FRM-11)",
                        "essential_concepts": [
                            {
                                "topic": "Financial Disasters, 2007-2009 GFC & GARP Code of Conduct",
                                "layman": "Nearly every famous failure pairs leverage or unmonitored model/basis assumptions with a sudden funding liquidity crunch.",
                                "must_know": [
                                    "Metallgesellschaft: stack-and-roll short-dated oil futures hedging long-dated supply contracts -> oil drop + contango triggered USD 1.3B margin calls.",
                                    "LTCM: ~25:1 leverage on convergence trades -> 1998 Russian default spiked correlations to 1 and froze liquidity.",
                                    "Barings: Nick Leeson controlled BOTH front-office trading and back-office settlement (lack of segregation of duties).",
                                    "London Whale (JPM CIO): USD 6.2B+ loss, mismarked bid-ask edges, >330 limit breaches, unvetted VaR model cutting VaR by 50%.",
                                    "GFC (2007-2009): Basel II 20% RWA on AAA tranches vs. 50% whole mortgages; repo haircuts jumped ~0% -> >45%; Gorton liquidity-to-solvency fire-sale spiral.",
                                    "GARP Code of Conduct: local law takes precedence when local law conflicts; apply the higher standard for overlapping cultural/professional standards.",
                                ],
                                "example": "When asked how to prevent Barings-style rogue trading, the textbook fix is strict segregation between front-office trade execution and back-office confirmation/reconciliation.",
                                "exam_trap": "In Metallgesellschaft, the hedge was economically sound over the long run—the fatal blow was cash-flow timing mismatch on variation margin.",
                            },
                        ],
                        "flashcards": [
                            {"id": "sn-frm-2", "front": "What single control failure enabled Nick Leeson to hide Barings' losses?", "back": "He ran both front-office trading and back-office settlement/accounting (no segregation of duties).", "tag": "frm-9"},
                            {"id": "sn-frm-b1-5", "front": "When local law conflicts with the GARP Code of Conduct, which takes precedence?", "back": "Local law takes precedence (whereas for overlapping cultural customs/standards, apply the higher standard).", "tag": "frm-11"},
                        ],
                    },
                ],
            },
    ]
    paths.sort(key=lambda p: p["index"])
    return {
        "version": 1,
        "generated_at": now,
        "paths": paths,
    }


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    curriculum = build_curriculum()
    study_notes = build_study_notes()

    (DATA_DIR / "curriculum.json").write_text(
        json.dumps(curriculum, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (DATA_DIR / "study_notes.json").write_text(
        json.dumps(study_notes, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(
        f"Built frm-part1: {curriculum['meta']['total_modules']} modules, "
        f"{curriculum['meta']['total_units']} units, {curriculum['meta']['total_skills']} LOs."
    )


if __name__ == "__main__":
    main()
