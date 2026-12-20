"""Structured GARP 2027 FRM Part I Book 1 (Foundations of Risk Management) notes.

Extracted from GARP Learning / BenchPrep (Chapters 1-11) for deterministic
embedding into subjects/frm-part1/data/curriculum.json via build_content.py.
Zero external dependencies, zero emojis.
"""

from __future__ import annotations

from typing import Any


BOOK1_CHAPTER_NOTES: dict[str, list[dict[str, Any]]] = {
    "FRM-1": [
        {
            "title": "10 risk management building blocks & timeline",
            "html": (
                "<p>Risk is the possibility that bad things might happen; behavioral biases and framing "
                "irrationally affect risk decisions. Most financial disasters result from failing one or more "
                "basic building blocks rather than failure of sophisticated models.</p>"
                "<ul>"
                "<li><strong>10 building blocks (figure 1.1):</strong> (1) the risk management process; "
                "(2) identifying risk: knowns and unknowns; (3) expected loss, unexpected loss, and tail loss; "
                "(4) risk factor breakdown; (5) structural change: from tail risk to systemic crisis; "
                "(6) human agency and conflicts of interest; (7) typology of risks and risk interactions; "
                "(8) risk aggregation; (9) balancing risk and reward; (10) enterprise risk management (ERM).</li>"
                "<li><strong>key timeline milestones (figure 1.2):</strong> Babylonian maritime loan insurance (c. 1750 BC); "
                "Lloyd's coffee house (1688); Osaka rice futures (1730); De Moivre normal distribution (1730); "
                "Bayes (1764); CBOT corn futures (1864); Bachelier Brownian motion (1900); Frank Knight "
                "<em>Risk, Uncertainty and Profit</em> (1921); Markowitz (1952); CAPM Sharpe/Lintner (1961-1966); "
                "Black-Scholes &amp; CBOT stock options (1973); Basel I (1988); J.P. Morgan RiskMetrics VaR (1994); "
                "LTCM (1998); Enron (2001); SOX (2002); Basel II (2004); GFC (2007-2009); Dodd-Frank &amp; Basel III (2010); "
                "Solvency II (2016); Finalized Basel III (2017).</li>"
                "</ul>"
            ),
        },
        {
            "title": "1.1 typology of risks and risk interactions",
            "html": (
                "<p>Banks treat market and credit risk as natural reward-scaling risks, whereas operational risk offers "
                "no added reward and is avoided or mitigated. Risks interact and cascade (e.g., GFC: credit -> liquidity -> "
                "market risk; a fat-finger operational error -> market risk -> reputational damage).</p>"
                "<ul>"
                "<li><strong>1.1.1 market risk:</strong> loss from changes in market prices or rates (equity, interest rate, "
                "currency, commodity). Driven by <strong>general market risk</strong> (asset class falls) and "
                "<strong>specific market risk</strong> (individual asset falls more than its class). Includes "
                "<strong>tracking error</strong> (portfolio vs. benchmark) and <strong>basis risk</strong> (imperfect hedge, "
                "e.g., hedging jet fuel with crude oil futures when correlation breaks down).</li>"
                "<li><strong>1.1.2 credit risk:</strong> failure of a party to fulfill financial obligations: "
                "<strong>default/bankruptcy risk</strong>, <strong>downgrade risk</strong>, and "
                "<strong>counterparty/settlement risk (Herstatt risk, 1974)</strong>. Driven by <strong>PD</strong>, "
                "<strong>EAD</strong> (volatile for derivatives), and <strong>LGD / recovery rate</strong>. Portfolio credit "
                "risk rises with obligor concentration, positive default correlation, and positive correlation among PD, EAD, and LGD.</li>"
                "<li><strong>1.1.3 liquidity risk:</strong> <strong>funding liquidity risk</strong> (inability to access cash/assets "
                "to meet obligations; heightened by maturity mismatches, managed via ALM gap and duration analysis) vs. "
                "<strong>market (trading) liquidity risk</strong> (fire-sale losses when markets seize up; normal volume/bid-ask "
                "spreads fail in crises, and market illiquidity can trigger funding crises for wholesale-funded banks).</li>"
                "<li><strong>1.1.4 operational risk (box 1.1):</strong> BCBS definition: loss from inadequate or failed internal "
                "processes, people, and systems, or from external events. Includes <strong>legal, cyber, data privacy, AML, "
                "and rogue trading</strong>; <strong>excludes</strong> business, strategic, and reputational risk. In 2016, BCBS "
                "pivoted from complex internal models (AMA) to the Standardized Measurement Approach (SMA).</li>"
                "<li><strong>1.1.5 business and strategic risk:</strong> business risk covers routine commercial uncertainties "
                "(demand, pricing, suppliers, competition); strategic risk covers large long-term directional bets (capital, "
                "reputation, FinTech). Risk managers define risk appetite, quantify sub-elements, and join early planning.</li>"
                "<li><strong>1.1.6 reputation risk:</strong> sudden fall in market standing/brand causing economic loss "
                "(customer flight, depositor runs, regulatory sanctions), usually triggered by failures in other risk areas.</li>"
                "</ul>"
            ),
        },
        {
            "title": "1.2-1.3 risk management process, knowns & unknowns",
            "html": (
                "<ul>"
                "<li><strong>1.2 four-step process:</strong> Identify -> Analyze &amp; Measure -> Assess effects -> Manage.</li>"
                "<li><strong>four risk-management choices:</strong> <strong>Avoid</strong> (exit unnatural risks), "
                "<strong>Retain</strong> (self-insure, risk capital, captive insurance), <strong>Mitigate</strong> (controls, "
                "collateral, hedging), <strong>Transfer</strong> (derivatives, structured products, insurance). "
                "Risk transfer is a <em>zero-sum game</em> across the economy — it shifts risk rather than eliminating it, "
                "and derivatives can amplify herding, volatility, and balance-sheet opacity when risk concentrates.</li>"
                "<li><strong>box 1.2 identification tools:</strong> brainstorming, structured interviews/surveys, industry "
                "checklists, internal/external loss databases, basic triage, what-if analysis, front-line observation, "
                "and backward process tracing.</li>"
                "<li><strong>1.3 knowns &amp; unknowns (box 1.3-1.4):</strong> Rumsfeld framework (known knowns, known unknowns, "
                "unknown unknowns). <strong>Frank Knight (1921)</strong> &amp; Keynes distinguished measurable "
                "<strong>risk proper</strong> (probabilities quantifiable) from <strong>Knightian uncertainty</strong> "
                "(probabilities unknown). Alex Brazier (BoE 2018) warns of <strong>moonwalking bears</strong> (plain to see, "
                "ignored), <strong>underwater icebergs</strong> (hidden leverage), and <strong>elephants in the room</strong>.</li>"
                "</ul>"
            ),
        },
        {
            "title": "1.4-1.10 quantitative metrics, raroc & erm",
            "html": (
                "<ul>"
                "<li><strong>1.4 expected loss (EL):</strong> predictable average loss priced into product margins "
                "(when confidently modeled, treated as a forecasted expense/variable cost rather than a risk): "
                "$$\\text{EL} = \\text{EAD} \\times \\text{LGD} \\times \\text{PD}$$</li>"
                "<li><strong>unexpected &amp; extreme loss:</strong> deviations above EL driven by concentration, small loan count, "
                "and <strong>correlation risk</strong> (e.g., default rates rising at the same time recovery rates fall in downturns); "
                "covered by <strong>economic (risk) capital</strong>. <strong>Wrong-way risk</strong> occurs "
                "when PD rises simultaneously as collateral value falls.</li>"
                "<li><strong>VaR vs. Expected Shortfall (ES):</strong> VaR is the worst expected loss over a horizon under normal "
                "conditions at a given confidence level (works best for liquid, short-horizon, normal markets; blind to tail severity). "
                "Historical VaR reads the left-tail cutoff directly from past returns (e.g., 5% cutoff on 1,000 months). "
                "<strong>ES (CVaR)</strong> averages losses exceeding the VaR cutoff.</li>"
                "<li><strong>1.5-1.6 factor breakdown &amp; structural change:</strong> Extreme Value Theory (EVT) models rare "
                "outliers in stable systems, but <strong>structural change</strong> (e.g., 2000s subprime teaser mortgages) "
                "breaks historical correlations.</li>"
                "<li><strong>1.7 human agency &amp; three lines of defense:</strong> (1) business line (owns/manages risk); "
                "(2) independent risk management (oversight); (3) internal audit (periodic independent assurance).</li>"
                "<li><strong>1.8 risk aggregation (box 1.6):</strong> option Greeks cannot be summed across asset classes; "
                "supplement VaR with ES, <strong>stress testing</strong> (shock one parameter at a time), "
                "<strong>scenario analysis</strong> (multi-factor best/worst-case shocks; observable historical vs. hypothetical "
                "parameters that add model risk), and <strong>reverse stress testing</strong> "
                "(identify catastrophic failure -> trace backwards to exposures).</li>"
                "<li><strong>1.9 RAROC (box 1.7):</strong> $$\\text{RAROC} = \\frac{\\text{After-Tax Net Risk-Adjusted Expected Return}}{\\text{Economic Capital}}$$ "
                "Value is added when $\\text{RAROC} > \\text{Cost of Equity (Hurdle Rate)}$. Used for business comparison, "
                "investment analysis, pricing, and risk-management cost/benefit. Beware KRI proxies masking total risk.</li>"
                "<li><strong>1.10 ERM (box 1.8):</strong> overcomes silos; links statistical insight and expert judgment to "
                "governance and action across the enterprise.</li>"
                "</ul>"
            ),
        },
        {
            "title": "chapter 1 key exam checkpoints",
            "html": (
                "<ul>"
                "<li>Operational risk includes legal and cyber risk, and excludes business, strategic, and reputational risk.</li>"
                "<li>Three Lines of Defense order: (1) business line -> (2) independent risk management -> (3) internal audit.</li>"
                "<li>Economic capital absorbs <strong>unexpected loss</strong>; <strong>expected loss</strong> is priced into margins/reserves.</li>"
                "<li>Greeks cannot be aggregated across different currencies or asset classes.</li>"
                "<li>Risk-reward spreads reflect not just risk, but also liquidity, taxes, and market risk tolerance "
                "(harder to assess for thinly traded, non-public, or illiquid assets).</li>"
                "<li>Stress testing shocks <em>one</em> variable; scenario analysis shocks <em>multiple</em> variables; "
                "reverse stress testing starts from a crippling loss and traces backward to its drivers.</li>"
                "</ul>"
            ),
        },
        {
            "title": "kaplan schweser highlights (module 1.2)",
            "html": (
                "<ul>"
                "<li><strong>LGD &amp; recovery rate:</strong> $\\text{LGD\\%} = 1 - \\text{Recovery Rate}$ "
                "(e.g., USD 400k recovered on USD 500k futures gain = 80% recovery, 20% LGD). 0% recovery = total default.</li>"
                "<li><strong>credit risk review checklist:</strong> pricing vs. risk, geographic/sector diversification, "
                "correlations, financial ratios, loan granularity vs. concentration risk, PDs, and PD correlations.</li>"
                "<li><strong>derivatives netting trap:</strong> notional values can net to zero while high market volatility "
                "remains; VaR varies by methodology, horizon, and confidence level and ignores tail severity past the cutoff.</li>"
                "<li><strong>Herstatt risk (1974):</strong> FX settlement/counterparty risk named after the German closure of "
                "Herstatt Bank that left counterparties unpaid across time zones.</li>"
                "</ul>"
            ),
        },
    ],
    "FRM-2": [
        {
            "title": "2.1-2.2 road map, hedging philosophy & risk appetite",
            "html": (
                "<ul>"
                "<li><strong>figure 2.1 five-step road map:</strong> (1) identify risk appetite -> (2) map risks &amp; make "
                "choices (RAROC) -> (3) operationalize risk appetite (policies, limits, incentives) -> (4) implement "
                "(tactics/instruments, oversight) -> (5) re-evaluate regularly.</li>"
                "<li><strong>2.1 hedging philosophy (box 2.1):</strong> diversified shareholders can diversify firm-specific risk "
                "themselves (so concentrated/family/state-owned firms benefit more from firm-level hedging). Real-world "
                "hedging adds value by cutting <strong>financial distress</strong> costs (bankruptcy + underinvestment), "
                "reassuring counterparties/customers, and locking in FX/planning margins. Watch for agency risk (EPS smoothing) "
                "and structured derivatives turning a hedge into a speculative bet.</li>"
                "<li><strong>2.2 risk appetite vs. risk capacity (figure 2.3, boxes 2.2-2.3):</strong> "
                "<strong>risk appetite</strong> = risk a firm is <em>willing</em> to accept (board-approved RAS); "
                "<strong>risk capacity</strong> = <em>maximum</em> risk absorbable before insolvency or regulatory breach "
                "(e.g., 3% Basel leverage floor). Maintain $\\text{risk profile} < \\text{risk appetite} < \\text{risk capacity}$. "
                "Firm risk appetite is through-the-cycle; industry CFO sentiment is point-in-time.</li>"
                "</ul>"
            ),
        },
        {
            "title": "2.3-2.5 risk mapping, strategy & limit types",
            "html": (
                "<ul>"
                "<li><strong>2.3 risk mapping:</strong> map cash-flow exposures (amount, timing, currency, benchmark, probable vs. "
                "certain sales) to spot natural netting and unquantified cyber/privacy risks.</li>"
                "<li><strong>2.4-2.5 rightsizing &amp; accounting:</strong> match team independence, back-office separation, and "
                "cost-center vs. profit-center treatment to hedging complexity.</li>"
                "<li><strong>figure 2.5 limit types &amp; weaknesses:</strong> <em>stop-loss</em> (triggers close-out on realized "
                "losses, doesn't prevent future exposure); <em>notional</em> (poor proxy for options); <em>risk-specific</em> "
                "(hard to aggregate); <em>maturity/gap</em> (liquidity, not price risk); <em>concentration</em> (misses crisis "
                "correlation spikes); <em>Greeks</em> (model/desk integrity risk); <em>VaR</em> (blind to tail severity); "
                "<em>stress/scenario</em> (cannot cover infinite scenarios).</li>"
                "</ul>"
            ),
        },
        {
            "title": "2.6-2.8 risk transfer toolbox, industry cases & mgrm",
            "html": (
                "<ul>"
                "<li><strong>exchange-traded vs. OTC:</strong> exchange derivatives are liquid and standardized (low counterparty "
                "risk via margining/netting, higher <strong>basis risk</strong>); OTC derivatives are customizable (lower basis "
                "risk, higher bilateral counterparty risk unless centrally cleared).</li>"
                "<li><strong>industry cases:</strong> AB InBev uses liquid CBOT wheat futures vs. tailored OTC aluminum swaps. "
                "Airlines (fuel is 15-20% of operating costs) face crack-spread basis risk when hedging jet fuel with crude/heating "
                "oil; unhedged American Airlines saved USD 600M in 2014-2015 while hedged rivals lost. Multinationals (McDonald's "
                "box 2.4) use natural local-currency hedges and OTC IR/FX swaps without speculating.</li>"
                "<li><strong>2.7 metallgesellschaft (MGRM, 1993):</strong> sold 10-year fixed-price fuel contracts, hedged via "
                "stack-and-roll short futures. Oil fell and curve shifted from <strong>backwardation to contango</strong>, "
                "triggering huge variation margin calls (funding liquidity drain). Parent liquidated hedges at a loss, then oil "
                "rebounded—losing twice.</li>"
                "<li><strong>2.8 risk culture check:</strong> regular risk communication &amp; near-miss response; shared staff "
                "understanding of risk appetite; board awareness of top 10 risks.</li>"
                "</ul>"
            ),
        },
        {
            "title": "kaplan schweser highlights & exam traps",
            "html": (
                "<ul>"
                "<li><strong>exam trap — firm vs. industry risk appetite:</strong> separate a company's static internal "
                "<em>risk appetite</em> from media-reported <em>industry-level risk appetite</em> (market sentiment).</li>"
                "<li><strong>buffer layering:</strong> leave headroom below both capacity and appetite "
                "(e.g., USD 200M capacity -> USD 170M appetite -> USD 150M operating cap).</li>"
                "<li><strong>operational vs. financial hedging:</strong> operational protects income-statement flows "
                "(inputs/sales via forwards/futures); financial protects balance-sheet assets/liabilities (FX debt, swaps, swaptions).</li>"
                "<li><strong>static vs. dynamic hedging:</strong> static sets one matching hedge (low cost, low monitoring); "
                "dynamic rebalances as risk moves (higher transaction costs, MTM/liquidity exposure).</li>"
                "<li><strong>airline fuel example:</strong> exchange-traded crude futures introduce jet-fuel/crude <em>basis risk</em>; "
                "OTC jet-fuel contracts add <em>counterparty risk</em>; vertical integration (buying a refinery) introduces refining risk.</li>"
                "<li><strong>MGRM (1993):</strong> hedging 10-year fixed oil delivery contracts with short-dated rolling futures "
                "triggered margin calls; parent liquidated hedges at a loss before prices reversed for a second loss wave.</li>"
                "</ul>"
            ),
        },
    ],
    "FRM-3": [
        {
            "title": "3.1 post-crisis regulation: sox, basel, dodd-frank & srep",
            "html": (
                "<ul>"
                "<li><strong>sarbanes-oxley (SOX, 2002/2003, box 3.1):</strong> CEO &amp; CFO personally certify SEC financial "
                "reports, maintain internal controls, and disclose material deficiencies to auditors/audit committee.</li>"
                "<li><strong>table 3.1 banking governance concerns:</strong> stakeholder priority (depositors/taxpayers care about "
                "solvency, not just shareholder upside), board expertise/independence, CRO direct reporting, formal RAS, and "
                "clawback/deferred pay.</li>"
                "<li><strong>BCBS standards (not legally binding):</strong> Basel I (1988, 8% credit RWA); Basel II (2006, 3 pillars); "
                "Basel III (2010+, core Tier 1 equity, <strong>30-day LCR</strong>, <strong>1-year NSFR</strong>, FRTB 2016, "
                "<strong>3% leverage ratio</strong>, countercyclical buffer, TLAC for G-SIBs, SIMIs for OTC clearing). "
                "Table 3.2 lists 13 BCBS corporate governance principles (2015).</li>"
                "<li><strong>dodd-frank act (2010):</strong> followed Glass-Steagall (1933) repeal by Gramm-Leach-Bliley (1999). "
                "Includes Fed SIFI oversight, Orderly Liquidation Authority (OLA), Living Wills, OTC derivatives clearing, "
                "<strong>Volcker Rule</strong> (bans proprietary trading), CFPB, and stress tests: <strong>DFAST</strong> and "
                "<strong>CCAR</strong> (annual, 9-quarter horizon, 3 supervisory + 2 internal scenarios, 4.5% CET1 floor).</li>"
                "<li><strong>europe (SREP &amp; EBA):</strong> SREP integrates <strong>ICAAP</strong> (capital) and "
                "<strong>ILAAP</strong> (liquidity); EBA 3-year stress tests are static (unlike dynamic CCAR).</li>"
                "</ul>"
            ),
        },
        {
            "title": "3.2-3.5 governance infrastructure, ras, cro & limits",
            "html": (
                "<ul>"
                "<li><strong>3.2 board &amp; agency risk:</strong> separate <strong>CEO and Board Chairman</strong> roles "
                "(MF Global 2011: Jon Corzine held both roles, ignored CRO warnings, collapsed). Maintain a dedicated "
                "<strong>Board Risk Committee</strong> separate from the <strong>Board Audit Committee</strong>.</li>"
                "<li><strong>3.3 risk appetite statement (figure 3.1, boxes 3.2-3.3):</strong> risk tolerance is the tactical band "
                "around objectives; risk appetite is the aggregate board-approved level set below risk capacity.</li>"
                "<li><strong>3.4 board committees:</strong> Audit Committee verifies reporting/controls/compliance; Risk Advisory "
                "Director bridges technical gaps; Board Risk Management Committee sets RAS, policies, and monitors limit breaches.</li>"
                "<li><strong>3.5 CRO &amp; limits:</strong> CRO reports to CEO with seat on Board Risk Committee and authority to "
                "cut positions. <strong>Tier 1 limits</strong> = specific asset/stress/drawdown limits (normal use 40-60%, peak "
                "75-85%, cleared immediately on breach). <strong>Tier 2 limits</strong> = aggregated economic capital limits "
                "across business lines. <strong>No manager, including CEO, may exclude a breach</strong> from the daily exception report.</li>"
                "</ul>"
            ),
        },
        {
            "title": "3.6-3.8 incentives, unit interdependence & internal audit",
            "html": (
                "<ul>"
                "<li><strong>3.6 incentives:</strong> pre-crisis bonuses acted like call options. FSB (2009) bans multi-year "
                "guaranteed bonuses and mandates deferred pay, clawbacks, and RAROC alignment; EU caps bonuses at 100% of salary "
                "(200% with 2/3 shareholder vote). Creditor-like <strong>bonus bonds</strong> (e.g., UBS) align downside risk.</li>"
                "<li><strong>3.7 organizational interdependence:</strong> Operations independently executes, settles, reconciles "
                "front/back office, and computes independent MTM; Finance sets valuation policies and verifies earnings.</li>"
                "<li><strong>3.8 internal audit (IIA IPPF):</strong> independently verifies risk governance, VaR/derivative model "
                "vetting, back-testing, and risk MIS; must never implement risk management itself.</li>"
                "</ul>"
            ),
        },
        {
            "title": "kaplan schweser highlights & exam traps",
            "html": (
                "<ul>"
                "<li><strong>US vs. Europe governance:</strong> SOX (2002) is mandatory in the US; Europe adopted a voluntary "
                "<em>comply-or-explain</em> model. Dodd-Frank's forward-looking European counterpart is the <strong>SREP</strong> "
                "(Supervisory Review and Evaluation Process).</li>"
                "<li><strong>board composition surprise (2007-2009):</strong> internal vs. external director mix showed "
                "no clear difference in bank crisis outcomes — proactive risk education and oversight mattered more.</li>"
                "<li><strong>CEO/Chair separation &amp; CRO authority:</strong> MF Global (2010) dual CEO/Chair ignored CRO "
                "warnings on European sovereign debt -> USD 1.6B loss and bankruptcy.</li>"
                "<li><strong>risk advisory director &amp; exception logging:</strong> independent industry expert advises "
                "risk/audit committees; CRO may grant temporary breaches inside board tolerance bands only if logged in the "
                "<em>daily risk limit exception report</em>.</li>"
                "<li><strong>G20 pay reforms &amp; bonus bonds:</strong> variable pay capped at 100% of salary (200% with "
                "shareholder approval); no multi-year bonus guarantees; UBS forfeits exec bonus bonds if capital falls below 7.5%.</li>"
                "<li><strong>DFAST vs. CCAR:</strong> DFAST applies to banks &gt; USD 10B; CCAR applies to banks &gt; USD 50B "
                "with dynamic 9-quarter capital-plan stress tests.</li>"
                "</ul>"
            ),
        },
    ],
    "FRM-4": [
        {
            "title": "4.1-4.2 credit risk transfer mechanisms & skin in the game",
            "html": (
                "<ul>"
                "<li><strong>table 4.1 key vehicles:</strong> ABS (auto/card/student loans), ABCP (short-term CP funding longer "
                "receivables), CDO (debt pool tranches), CDO-squared (CDO tranches of CDOs — largely died post-GFC), "
                "CMBS, CLO (commercial bank loans — surged post-2011), MBS, SIV (short-term funded spread vehicle), and CDS.</li>"
                "<li><strong>traditional credit mitigation:</strong> monoline third-party insurance, bilateral netting, daily "
                "MTM/margining, collateral (beware <strong>wrong-way risk</strong>), early termination/put triggers, and reassignment.</li>"
                "<li><strong>credit derivatives (CDS):</strong> transfer pure credit risk off-balance-sheet without selling the loan "
                "or disrupting client relationships; provide real-time credit spread price discovery.</li>"
                "<li><strong>SEC section 15G (Dodd-Frank 941, 2014):</strong> requires securitizers (including CLOs) to retain "
                "<strong>at least 5%</strong> of credit risk unhedged ('skin in the game').</li>"
                "<li><strong>box 4.1 loan syndication:</strong> lead bank retains ~20%; <strong>firm commitment</strong> guarantees "
                "full amount vs. <strong>best efforts</strong> (no guarantee).</li>"
                "</ul>"
            ),
        },
        {
            "title": "4.3-4.4 securitization, spv & originate-to-distribute",
            "html": (
                "<ul>"
                "<li><strong>buy-and-hold vs. originate-to-distribute (OTD):</strong> buy-and-hold retains credit, price, and "
                "liquidity risk; OTD sells loan pools to a bankruptcy-remote <strong>SPV</strong> issuing Senior (AAA), "
                "Junior/Mezzanine, and small Equity/residual (first-loss) tranches.</li>"
                "<li><strong>GFC breakdown:</strong> OTD created moral hazard (lax underwriting). Worse, banks retained ~50% of "
                "AA-rated ABS inside levered off-balance-sheet <strong>ABCP conduits and SIVs</strong> (30% banks, 20% conduits/SIVs) "
                "for regulatory capital arbitrage, creating massive maturity/liquidity mismatches and pipeline risk.</li>"
                "<li><strong>four flaws to fix:</strong> misaligned incentives, asset/correlation opacity, poor pipeline/liquidity "
                "stress testing, and blind overreliance on credit ratings.</li>"
                "</ul>"
            ),
        },
        {
            "title": "kaplan schweser highlights & exam traps",
            "html": (
                "<ul>"
                "<li><strong>exam trap — syndication:</strong> lead bank typically keeps ~20% and places ~80% "
                "(<em>firm commitment</em> vs. <em>best-efforts</em>), which does <strong>not</strong> transfer targeted risks "
                "on the retained 20% — pair with credit derivatives to shed specific undesired risks.</li>"
                "<li><strong>CDS price discovery:</strong> CDS spreads isolate <em>pure credit risk</em> unblurred by "
                "interest-rate risk; pre-2007 CDS notional swelled to USD 45T (Lehman had ~USD 400B of USD 600B debt covered by CDS).</li>"
                "<li><strong>CDO vs. CLO vs. CDO-squared:</strong> CLOs backed by underwritten bank loans held up far better "
                "than ABS-backed CDOs; CDO-squared repackaged unsold junior tranches for marketability, not risk reduction.</li>"
                "<li><strong>wrong-way risk example:</strong> oil-barrel collateral losing value during an oil downturn "
                "just as an energy borrower defaults.</li>"
                "<li><strong>SIV vs. SPV:</strong> an SIV is a specialized off-balance-sheet SPV designed to profit from the "
                "short- vs. long-term rate spread; OTD growth was partly fueled by lighter Basel capital charges off-balance-sheet.</li>"
                "<li><strong>Section 15G (2014):</strong> US risk-retention rule requires securitizers to keep at least "
                "<strong>5% unhedged economic exposure</strong> (skin in the game).</li>"
                "</ul>"
            ),
        },
    ],
    "FRM-5": [
        {
            "title": "5.1 modern portfolio theory (mpt) & efficient frontier",
            "part": 1,
            "html": (
                "<ul>"
                "<li><strong>Harry Markowitz (1952):</strong> risk-averse investors maximize expected utility over "
                "<strong>mean</strong> (expected return) and <strong>variance</strong> (risk), assuming perfect capital markets "
                "and <strong>normally distributed</strong> returns.</li>"
                "<li><strong>efficient frontier (figure 5.1):</strong> upper curve of portfolios offering highest expected return "
                "for a given $\\sigma$; diversification reduces portfolio variance whenever asset correlations are below $+1$.</li>"
                "<li><strong>correlation instability (table 5.1):</strong> correlations spike toward $+1$ during crises "
                "(e.g., Oct 2006 vs. Oct 2008 equity correlations jumped to $0.92$-$0.98$); index/ETF basket trading also raises "
                "equity correlations. Regime-based allocation shifts to cash/low-risk assets in high-vol/wide-spread regimes.</li>"
                "<li><strong>box 5.1 Chopra &amp; Ziemba (1993):</strong> mean-variance weights are hypersensitive to input errors; "
                "errors in estimating <strong>expected returns (means)</strong> are at least <strong>10x more important</strong> "
                "than errors in variances/covariances. Real returns also have fat tails and skewness.</li>"
                "</ul>"
            ),
        },
        {
            "title": "5.2-5.3 capm, cml & sml",
            "part": 1,
            "html": (
                "<ul>"
                "<li><strong>risk decomposition:</strong> total risk = <strong>systematic (market) risk</strong> (non-diversifiable, "
                "priced via $\\beta$) + <strong>idiosyncratic/specific risk</strong> (diversifiable, uncompensated). "
                "Variance split: $\\sigma_i^2 = \\sigma_i^2 \\rho_{i,M}^2 + \\sigma_i^2(1 - \\rho_{i,M}^2)$.</li>"
                "<li><strong>CAPM assumptions:</strong> frictionless markets (no taxes/transaction costs), free instant info, "
                "homogeneous expectations, mean-variance optimization, perfect divisibility, common risk-free borrowing/lending "
                "rate $r$, and price-taking investors.</li>"
                "<li><strong>beta &amp; CAPM formulas (eq. 5.1-5.3):</strong> "
                "$$\\beta_i = \\frac{\\text{Cov}(R_i, R_M)}{\\sigma_M^2} = \\frac{\\sigma_i}{\\sigma_M}\\rho_{i,M}, \\qquad "
                "\\sum_{i=1}^N x_i \\beta_i = 1, \\qquad E(R_i) = r + \\beta_i\\big[E(R_M) - r\\big]$$</li>"
                "<li><strong>unlevered beta:</strong> $\\beta_U = \\frac{\\beta_L}{1 + (1 - \\text{Tax Rate})(\\text{Debt}/\\text{Equity})}$.</li>"
                "<li><strong>two-fund separation &amp; CML (eq. 5.4):</strong> all investors combine $r$ and tangency market "
                "portfolio $M$: $$E(R_P) = r + \\left(\\frac{E(R_M) - r}{\\sigma_M}\\right)\\sigma_P$$</li>"
                "<li><strong>CML vs. SML:</strong> <strong>CML</strong> applies ONLY to efficient portfolios using total risk "
                "$\\sigma_P$; <strong>SML</strong> applies to ALL individual assets and portfolios using systematic risk $\\beta_i$.</li>"
                "</ul>"
            ),
        },
        {
            "title": "5.4-5.5 estimating beta & performance measures",
            "part": 2,
            "html": (
                "<ul>"
                "<li><strong>5.4 market model (eq. 5.5):</strong> $R_{it} - r_t = a_i + b_i(R_{Mt} - r_t) + \\varepsilon_{it}$ "
                "(uses realized data vs. CAPM expectations). $\\beta > 1$ = aggressive; $\\beta < 1$ = defensive.</li>"
                "<li><strong>Sharpe Performance Index (SPI):</strong> $\\text{SPI} = \\frac{E(R_I) - r}{\\sigma_I}$ "
                "(excess return per unit of <strong>total risk</strong>; compare to CML slope; use for total/undiversified portfolios).</li>"
                "<li><strong>Treynor Performance Index (TPI):</strong> $\\text{TPI} = \\frac{E(R_I) - r}{\\beta_I}$ "
                "(excess return per unit of <strong>systematic risk</strong>; compare to $E(R_M) - r$; assumes well-diversified).</li>"
                "<li><strong>Jensen's Alpha (JPI):</strong> $\\hat{\\alpha}_I = (\\bar{R}_I - r) - \\hat{\\beta}_I(\\bar{R}_M - r)$. "
                "Link: $\\text{TPI} = \\frac{\\hat{\\alpha}_I}{\\hat{\\beta}_I} + (\\bar{R}_M - r)$, so signs agree for "
                "$\\hat{\\beta}_I > 0$, but <strong>relative rankings can differ</strong> between TPI and JPI.</li>"
                "<li><strong>Sortino Ratio (SR):</strong> $\\text{SR} = \\frac{R_P - T}{\\sqrt{\\frac{1}{N}\\sum_{t=1}^N \\min(0, R_{Pt}-T)^2}}$ "
                "(penalizes only <strong>downside deviation</strong> below target/MAR $T$).</li>"
                "<li><strong>Information Ratio (IR) &amp; Tracking Error (TE):</strong> $\\text{IR} = \\frac{\\overline{R_P - R_B}}{\\text{TE}}$, "
                "where $\\text{TE} = \\sigma(R_P - R_B)$ relative to a benchmark (indexed fund $\\text{TE} \\approx 0$).</li>"
                "</ul>"
            ),
        },
        {
            "title": "chapter 5 practice & exam checkpoints",
            "part": 2,
            "html": (
                "<ul>"
                "<li>CAPM example: if $r=5\\%$, $E(R_M)=13\\%$, $\\beta=0.5, 1.0, 2.0 \\implies E(R) = 9\\%, 13\\%, 21\\%$.</li>"
                "<li>Sharpe and Treynor use the risk-free rate $r$; Information Ratio uses a customized benchmark $R_B$; "
                "Sortino uses target/MAR $T$.</li>"
                "<li>Two portfolios with the same beta do NOT necessarily have the same realized monthly return (idiosyncratic noise differs).</li>"
                "</ul>"
            ),
        },
        {
            "title": "kaplan schweser highlights & formulas",
            "html": (
                "<ul>"
                "<li><strong>CML vs. SML:</strong> CML uses <em>total risk</em> ($\\sigma_P$) and applies only to efficient portfolios; "
                "SML uses <em>systematic risk</em> ($\\beta_i$) and prices all individual assets and portfolios.</li>"
                "<li><strong>CML:</strong> $$E(R_P) = R_F + \\frac{E(R_M) - R_F}{\\sigma_M}\\sigma_P$$ "
                "(left of M = lending at $R_F$; right of M = borrowing/leverage).</li>"
                "<li><strong>beta &amp; CAPM:</strong> $\\beta_i = \\frac{\\text{cov}(i,M)}{\\sigma_M^2} = \\rho_{i,M}\\frac{\\sigma_i}{\\sigma_M}$; "
                "$$E(R_i) = R_F + [E(R_M) - R_F]\\beta_i$$ ($\\beta > 1$ cyclical; $\\beta < 1$ defensive; above SML = undervalued/buy).</li>"
                "<li><strong>Sharpe (SPI) &amp; Treynor (TPI):</strong> "
                "$\\text{SPI} = \\frac{E(R_P)-R_F}{\\sigma_P}$ (valid for all portfolios; market SPI = CML slope); "
                "$\\text{TPI} = \\frac{E(R_P)-R_F}{\\beta_P}$ (well-diversified portfolios; market TPI = MRP = SML slope).</li>"
                "<li><strong>Jensen's alpha (JPI):</strong> $\\alpha_P = E(R_P) - \\{R_F + [E(R_M)-R_F]\\beta_P\\}$. "
                "TPI and JPI always agree on market outperformance, though rankings across portfolios can differ.</li>"
                "<li><strong>tracking error, IR &amp; Sortino:</strong> "
                "$\\text{TE} = \\sigma(R_P - R_B)$ (exam trap: TE is the <em>standard deviation</em> of active return, not active return itself); "
                "$\\text{IR} = \\frac{E(R_P - R_B)}{\\text{TE}}$; "
                "$\\text{Sortino} = \\frac{R_P - R_{\\text{MIN}}}{\\text{downside deviation}}$.</li>"
                "</ul>"
            ),
        },
    ],
    "FRM-6": [
        {
            "title": "6.1 arbitrage pricing theory (apt) vs. capm",
            "html": (
                "<ul>"
                "<li><strong>Stephen Ross (1976):</strong> APT requires only three assumptions: (1) returns driven by systematic "
                "factors (no normality required); (2) idiosyncratic risk eliminated by diversification; (3) <strong>no arbitrage</strong> "
                "among well-diversified portfolios. Does NOT require mean-variance optimization or utility assumptions.</li>"
                "<li><strong>return-generating process (eq. 6.1):</strong> "
                "$$R_i = E(R_i) + \\beta_{i1}[I_1 - E(I_1)] + \\dots + \\beta_{iK}[I_K - E(I_K)] + e_i$$</li>"
                "<li><strong>APT expected return (eq. 6.2):</strong> "
                "$$E(R_P) = E(R_Z) + \\beta_{P1}[E(I_1) - E(R_Z)] + \\dots + \\beta_{PK}[E(I_K) - E(R_Z)]$$ "
                "where $E(R_Z)$ is the zero-beta (risk-free) return. CAPM is a special one-factor case of APT.</li>"
                "</ul>"
            ),
        },
        {
            "title": "6.2 macroeconomic, fundamental & statistical factor models",
            "html": (
                "<ul>"
                "<li><strong>6.2.1 macroeconomic models (Chen, Roll &amp; Ross 1986):</strong> 4 key factors: "
                "(1) term spread (long minus short rates), (2) expected/unexpected inflation, (3) industrial production, "
                "(4) credit spread (high-risk minus low-risk corporate yields). <em>(Excludes money supply.)</em></li>"
                "<li><strong>6.2.2 fundamental models — Fama-French 3-factor (1993):</strong> "
                "$$E(R_P) - r = \\alpha_P + \\beta_{P,M}[E(R_M)-r] + \\beta_{P,\\text{SMB}}E(\\text{SMB}) + \\beta_{P,\\text{HML}}E(\\text{HML})$$ "
                "<strong>SMB</strong> = small minus big (size); <strong>HML</strong> = high minus low book-to-market (value/distress). "
                "Fama-French 5-factor (2015) adds <strong>RMW</strong> (operating profitability) and <strong>CMA</strong> "
                "(investment, making HML redundant). Carhart (1997) adds <strong>MOM</strong> (momentum).</li>"
                "<li><strong>sector ETFs (box 6.3):</strong> 9 S&amp;P 500 SPDR ETFs reduce S&amp;P 500 covariance parameters from "
                "~125,000 to &lt;5,019.</li>"
                "<li><strong>6.2.3 statistical factor models:</strong> Principal Components Analysis (PCA) extracts uncorrelated "
                "statistical factors explaining variance; analyst must still interpret their economic meaning.</li>"
                "</ul>"
            ),
        },
        {
            "title": "6.3 factor hedging challenges",
            "html": (
                "<ul>"
                "<li>Neutralize unwanted systematic factor betas using offsetting factor portfolios (or hedge all to zero-beta).</li>"
                "<li><strong>three challenges:</strong> (1) parsimony &amp; factor selection; (2) rebalancing tradeoff "
                "(too infrequent = tracking error; too frequent = high trading costs); (3) model risk (linearity misses "
                "nonlinear payoffs, non-stationarity over time, breakdown in crises).</li>"
                "</ul>"
            ),
        },
        {
            "title": "kaplan schweser highlights & formulas",
            "html": (
                "<ul>"
                "<li><strong>APT expected return:</strong> "
                "$$E(R_i) = R_F + \\beta_1 RP_1 + \\beta_2 RP_2 + \\dots + \\beta_k RP_k$$ "
                "(flexibility in choosing factors is both a strength and a model-risk weakness; re-estimate periodically).</li>"
                "<li><strong>Chen-Roll-Ross (1986) 4 macro factors:</strong> yield curve spread, expected vs. unexpected inflation, "
                "industrial production, and credit spread.</li>"
                "<li><strong>APT arbitrage nuance:</strong> APT can be violated for a single security without ruining a "
                "well-diversified portfolio, but must hold for <em>nearly all</em> securities to rule out portfolio arbitrage.</li>"
                "<li><strong>Fama-French 3-factor model:</strong> "
                "$$E(R_i) = R_F + \\beta_{i,M} RP_M + \\beta_{i,\\text{SMB}} F_{\\text{SMB}} + \\beta_{i,\\text{HML}} F_{\\text{HML}}$$ "
                "(SMB = long small / short big; HML = long high B/M value / short low B/M — both are zero-investment hedge strategies). "
                "Carhart (1997) adds <em>momentum</em>; Fama-French (2015) adds <em>RMW</em> and <em>CMA</em>.</li>"
                "<li><strong>residual ($e_i$) vs. alpha ($\\alpha$):</strong> $e_i$ is the realized firm-specific shock; "
                "$\\alpha$ is the regression intercept (expected return unexplained by model factors).</li>"
                "<li><strong>3 hedging challenges:</strong> model risk (wrong factors/shifting betas), rebalancing trade-off "
                "(trading costs vs. drift), and crisis non-stationarity.</li>"
                "</ul>"
            ),
        },
    ],
    "FRM-7": [
        {
            "title": "7.1-7.4 bcbs 239 governance, architecture & data models",
            "html": (
                "<ul>"
                "<li><strong>BCBS 239 (Jan 2013):</strong> 14 principles across 4 areas for effective risk data aggregation and "
                "risk reporting (RDARR). No bank met the original 2016 full compliance deadline.</li>"
                "<li><strong>7.2 benefits &amp; model risk (box 7.1):</strong> reduces input risk (4 components of model risk: "
                "input, estimation, valuation, hedging); enables ML/big data, Fed SR 11-7 compliance, and CDO standardization "
                "(e.g., FpML/XML, unified customer IDs).</li>"
                "<li><strong>principle 1 (governance):</strong> clear board oversight, roles, incentives, and <strong>independent "
                "validation</strong> of RDARR.</li>"
                "<li><strong>principle 2 (architecture &amp; IT infrastructure):</strong> must work in normal <strong>and</strong> "
                "stress/crisis times; ETL into data warehouses prevents analytics from slowing live trading/ops systems. "
                "(Architecture = design; Infrastructure = physical components.)</li>"
                "<li><strong>7.4 four data model types:</strong> (1) <strong>semantic</strong> (agreed meaning/behavior); "
                "(2) <strong>conceptual</strong> (high-level human understanding); (3) <strong>logical</strong> (detailed "
                "logical structure); (4) <strong>physical</strong> (hardware/database implementation).</li>"
                "</ul>"
            ),
        },
        {
            "title": "7.5-7.8 aggregation (p3-6), reporting (p7-11) & review (p12-14)",
            "html": (
                "<ul>"
                "<li><strong>principles 3-6 (aggregation):</strong> <strong>P3 Accuracy &amp; Integrity</strong> (largely "
                "automated, reconciled); <strong>P4 Completeness</strong> (all material group exposures/concentrations); "
                "<strong>P5 Timeliness</strong> (faster for trading floor than loan books); <strong>P6 Adaptability</strong> "
                "(on-demand ad hoc stress/supervisory queries).</li>"
                "<li><strong>principles 7-11 (reporting):</strong> <strong>P7 Accuracy</strong> (reconciled, models vetted); "
                "<strong>P8 Comprehensiveness</strong> (Pillar 1 market/credit/op + Pillar 2 business/reputation/strategic); "
                "<strong>P9 Clarity &amp; Usefulness</strong> (tailored to audience, drill-down capable); <strong>P10 Frequency</strong> "
                "(increased in stress/crisis); <strong>P11 Distribution</strong> (timely to decision-makers with confidentiality).</li>"
                "<li><strong>principles 12-14 (supervisory):</strong> P12 periodic review; P13 remedial actions; P14 home/host "
                "cross-border cooperation. Across 30 banks, reporting (P7-11) scored higher than aggregation (P3-6), while "
                "governance/architecture (P1-2) lagged most.</li>"
                "</ul>"
            ),
        },
        {
            "title": "kaplan schweser highlights & exam traps",
            "html": (
                "<ul>"
                "<li><strong>4 data models (schemas):</strong> <em>Conceptual</em> (most abstract — concepts/objectives), "
                "<em>Semantic</em> (logical order, meanings, relationships), <em>Logical</em> (detailed structure without "
                "implementation specifics), <em>Physical</em> (database tables, columns, primary/foreign keys).</li>"
                "<li><strong>BCBS 239 trade-off trap:</strong> prioritizing <em>timeliness (P5)</em> can hurt completeness "
                "or accuracy; rigid <em>accuracy controls (P3)</em> can reduce adaptability (P6).</li>"
                "<li><strong>Pillar 1 vs. Pillar 2 risks:</strong> Pillar 1 (core capital-tied) = credit, market, operational; "
                "Pillar 2 expands to business, reputation, concentration, and strategic risks.</li>"
                "<li><strong>M&amp;A / new product rule (P1):</strong> governance explicitly evaluates RDARR impact and sets "
                "integration timelines during acquisitions, new products, or divestitures.</li>"
                "<li><strong>P10 stress frequency exception:</strong> reporting frequency rises in crises — except when "
                "massive stochastic simulations slow processing to preserve accuracy/consistency.</li>"
                "</ul>"
            ),
        },
    ],
    "FRM-8": [
        {
            "title": "8.1-8.4 erm vs. silos, concentrations & captives",
            "html": (
                "<ul>"
                "<li><strong>ERM vs. silo-based (table 8.1):</strong> ERM manages the enterprise-wide portfolio of risks using "
                "comparable cross-risk metrics (VaR, scenario analysis), global risk committee/CRO oversight, unified "
                "total cost of risk, and balance-sheet integration. Spots cross-over risks (<strong>box 8.1 Northern Rock:</strong> "
                "credit/business strategy weakness triggered wholesale funding liquidity collapse).</li>"
                "<li><strong>table 8.2 five ERM dimensions:</strong> Targets (risk appetite), Structure (board/CRO), "
                "Identification &amp; Metrics (stress testing, CFaR, EaR), ERM Strategies (avoid/mitigate/transfer), Culture.</li>"
                "<li><strong>8.4 four drivers:</strong> (1) top-to-bottom vertical vision; (2) cross-division <strong>concentrations</strong> "
                "(name, geography/industry, product, supplier/cloud); (3) cross-risk diversification (figure 8.2); "
                "(4) enterprise retention &amp; <strong>captive insurers</strong> (used by &gt;50% of &ge;USD 10B firms, growing for cyber).</li>"
                "</ul>"
            ),
        },
        {
            "title": "8.5-8.8 risk culture, scenario analysis, ccar & behavioral traps",
            "html": (
                "<ul>"
                "<li><strong>8.5 risk culture:</strong> FSB 4 KRCIs: (1) accountability, (2) effective communication &amp; challenge, "
                "(3) incentives, (4) tone from the top. Watch 5 culture clashes: tying KRCIs to pay causes metric gaming; "
                "common risk language; local vs. firm-wide gaps; fading memory after crises; big data integration.</li>"
                "<li><strong>8.6 scenario analysis vs. sensitivity &amp; stress testing:</strong> sensitivity = 1 variable; "
                "stress test = 1+ variables under stress; scenario analysis = coherent multi-period narrative.</li>"
                "<li><strong>DFAST vs. CCAR (figure 8.5-8.6):</strong> CCAR covers large BHCs/G-SIBs over a <strong>9-quarter "
                "horizon</strong> with 3 Fed scenarios (baseline, adverse, severely adverse) + bank-own scenarios, integrating "
                "capital/payout plans (CET1 4.5%, Tier 1 6%, Total 8%, Leverage 4%). <strong>CoCos (box 8.2)</strong> convert/write "
                "down on accounting or market triggers. Future trend: dynamic-stochastic simulation + reverse stress testing.</li>"
                "<li><strong>8.7-8.8 strategy &amp; behavioral science (box 8.3):</strong> strategy blunders caused 81% of major "
                "value destruction (2002-2012). Key biases: <strong>anchoring</strong>, <strong>feedback effects</strong>, "
                "<strong>framing</strong>, <strong>groupthink</strong>, <strong>herding</strong>, <strong>home bias</strong>, "
                "<strong>loss aversion</strong>, <strong>mental accounting</strong>, and <strong>ostrich effect</strong> "
                "(ignoring bad news).</li>"
                "</ul>"
            ),
        },
        {
            "title": "kaplan schweser highlights & exam traps",
            "html": (
                "<ul>"
                "<li><strong>5 ERM program dimensions:</strong> Targets, Structure, Identification &amp; Metrics, "
                "ERM Strategies, and Culture (the &quot;heart and soul&quot; — avoid just rebranding a CRO without changing culture).</li>"
                "<li><strong>FSB 4 risk culture indicators:</strong> (1) tone from the top, (2) effective communication &amp; "
                "challenge (openness to dissent), (3) incentives, (4) accountability.</li>"
                "<li><strong>5 culture obstacles:</strong> managing indicators like levers instead of real culture, "
                "skipping board education, business-line subcultures, the <em>culture cycle</em> (vigilance fades after crises), "
                "and the <em>curse of data</em>.</li>"
                "<li><strong>scenario vs. sensitivity analysis:</strong> sensitivity shocks 1 variable; scenario analysis "
                "shifts multiple variables with a coherent narrative (frequency-irrelevant, intuitive, yet qualitative and "
                "backward-looking toward the last crisis).</li>"
                "<li><strong>capital floors in CCAR/Basel stress tests:</strong> CET1 &gt;= 4.5%, Tier 1 risk-based &gt;= 6%, "
                "Total risk-based &gt;= 8%, Tier 1 leverage &gt;= 4% (across Baseline, Adverse, and Severely Adverse 9-quarter paths).</li>"
                "<li><strong>CoCos:</strong> convert to equity on capital/stock-price triggers — transfer risk without "
                "specifying the risk type upfront.</li>"
                "</ul>"
            ),
        },
    ],
    "FRM-9": [
        {
            "title": "9.1-9.3 interest rate, funding liquidity & hedging disasters",
            "html": (
                "<ul>"
                "<li><strong>S&amp;L crisis (1980s):</strong> rode the upward-sloping yield curve (30-year fixed mortgages funded "
                "by short-term deposits under Reg Q). Fed rate hikes inverted margins -> gambling for resurrection -> 1,043 of "
                "3,234 S&amp;Ls failed (USD 160B bailout).</li>"
                "<li><strong>Lehman Brothers (Sept 15, 2008):</strong> retained USD 111B mortgage/CRE assets, ~31:1 leverage, "
                "Repo 105 window dressing, funded via overnight repo -> collateral calls &amp; counterparty run -> bankruptcy.</li>"
                "<li><strong>Continental Illinois (1984):</strong> bought &gt;USD 1B Penn Square oil/gas loans; tiny retail deposit "
                "base, relied on wholesale Fed funds/CDs/foreign funding -> USD 6B run in 10 days -> regulatory rescue.</li>"
                "<li><strong>Northern Rock (2007):</strong> OTD mortgage bank funded via global wholesale markets; Aug 2007 freeze "
                "+ BoE support leak triggered first U.K. bank run in 140 years -> nationalized. <em>ALM rule (9.2.4 / Q9.5):</em> "
                "shorter-duration liabilities vs. loan assets mean lower interest rate risk and higher funding liquidity risk.</li>"
                "<li><strong>Metallgesellschaft (MGRM, 1993):</strong> stack-and-roll short oil futures hedging 10-year fixed "
                "supply contracts; oil drop + backwardation-to-contango shift caused USD 1.3B margin calls; IFRS accounting "
                "mismatch (&lt;80% effectiveness) masked economic offsets -> parent liquidated at huge loss.</li>"
                "</ul>"
            ),
        },
        {
            "title": "9.4-9.9 model risk, rogue trading, financial engineering, governance & cyber",
            "html": (
                "<ul>"
                "<li><strong>Niederhoffer (1997):</strong> sold uncovered deep OTM S&amp;P 500 puts assuming normality -> &gt;7% "
                "one-day drop in Oct 1997 wiped out fund via &gt;USD 50M margin calls.</li>"
                "<li><strong>LTCM (1998):</strong> ~25:1 leverage (USD 4.8B equity, USD 125B assets) in convergence arbitrage -> "
                "Aug 1998 Russian default triggered flight to quality, correlation spikes, vanishing liquidity, and &gt;USD 1B "
                "losses (10-day VaR USD 320M was far too short/static) -> USD 3.5B private consortium bailout.</li>"
                "<li><strong>London Whale (JPMorgan CIO, 2012):</strong> Synthetic Credit Portfolio grew 10x (USD 4B -> USD 51B), "
                "lost &ge;USD 6.2B; mismarked positions at bid-ask edges (USD 432M underreported, USD 690M collateral disputes), "
                "ignored &gt;330 limit breaches, and adopted an unvetted VaR model cutting VaR by 50%.</li>"
                "<li><strong>Barings (1995):</strong> Nick Leeson controlled BOTH front-office trading and back-office settlement, "
                "hiding GBP 200M losses in a secret account -> sold to ING for GBP 1. Lesson: strict front/back segregation.</li>"
                "<li><strong>financial engineering (1994 &amp; 2007):</strong> <strong>Bankers Trust</strong> (leveraged swaps "
                "sold to P&amp;G/Gibson Greetings blew up on 250 bps Fed hike); <strong>Orange County</strong> (Robert Citron "
                "leveraged USD 7.7B via USD 12.9B repos into inverse floaters -> USD 1.5B loss &amp; bankruptcy); "
                "<strong>Sachsen Landesbank</strong> (misclassified SIV liquidity guarantees as low-weight operational risk).</li>"
                "<li><strong>reputation, governance &amp; cyber:</strong> <strong>Volkswagen (2015)</strong> diesel emissions "
                "cheating (&gt;10M cars, stock fell &gt;1/3); <strong>Enron (2001)</strong> fraudulent SPVs, waived CFO conflict, "
                "MTM profit booking, Arthur Andersen collapse -> SOX 2002 &amp; PCAOB; <strong>SWIFT / Bangladesh Bank (2016)</strong> "
                "USD 81M cyber heist via malware and deleted confirmation logs.</li>"
                "</ul>"
            ),
        },
        {
            "title": "kaplan schweser quick-reference table of cases",
            "html": (
                "<ul>"
                "<li><strong>US S&amp;L (1980s, interest rate risk):</strong> 1,043 of 3,234 failed (~USD 160B rescue); "
                "short deposits funding fixed 10-yr mortgages under inverted yield curve.</li>"
                "<li><strong>Continental Illinois (1984, funding liquidity):</strong> ~USD 1B Penn Square energy loans + "
                "short wholesale funding; ~20% deposits pulled in 10 days (&quot;too big to fail&quot;).</li>"
                "<li><strong>Northern Rock (2007, funding liquidity):</strong> 20%/yr OTD growth funded in short wholesale markets; "
                "BoE leak triggered retail run -> public ownership.</li>"
                "<li><strong>Lehman (2008, funding liquidity):</strong> 31:1 leverage in overnight repos backing illiquid MBS; "
                "filed Sept 15, 2008.</li>"
                "<li><strong>MGRM (1993, hedging/liquidity):</strong> 5-10 yr oil forwards hedged via 1-month stack-and-roll futures; "
                "contango + USD 1.3B margin call broke liquidity (same root failure as LTCM!).</li>"
                "<li><strong>Niederhoffer (1997, model risk):</strong> wrote deep-OTM S&amp;P puts assuming normality; 7% Asian-crisis "
                "drop -> USD 50M margin call wiped equity.</li>"
                "<li><strong>LTCM (1998, model -> liquidity):</strong> USD 4.8B equity, USD 125B assets (25:1), &gt;USD 1T notional; "
                "USD 320M 10-day VaR vs &gt;USD 1B loss -> USD 3.5B rescue.</li>"
                "<li><strong>London Whale / JPMorgan CIO (2012, model/limits):</strong> 330 VaR breaches ignored, altered VaR model &amp; "
                "cherry-picked marks -> USD 6.2B loss.</li>"
                "<li><strong>Barings / Leeson (1995, rogue trading):</strong> controlled front &amp; back office; hid GBP 200M loss "
                "while reporting profit -> sold to ING for GBP 1.</li>"
                "<li><strong>Bankers Trust/P&amp;G (1994) &amp; Orange County (1994):</strong> +250 bps Fed hikes broke 20:1 leveraged "
                "swaps (P&amp;G USD 78M judgment) and USD 12.9B repo-funded inverse floaters (Orange County bankruptcy).</li>"
                "<li><strong>Sachsen LB, VW &amp; Enron:</strong> off-balance-sheet subprime SPV (Sachsen LB); &gt;10M emissions-cheating "
                "cars (VW, ~1/3 share drop); dual Chair/CEO + SPVs + Arthur Andersen (Enron, SOX 2002).</li>"
                "<li><strong>Bangladesh Bank / SWIFT (2016, cyber):</strong> USD 1B attempted, USD 81M stolen (stopped by typo "
                "&quot;fandations&quot;).</li>"
                "</ul>"
            ),
        },
    ],
    "FRM-10": [
        {
            "title": "10.1-10.4 gfc build-up, subprime, otd & rating agencies",
            "html": (
                "<ul>"
                "<li><strong>build-up (2002-2007):</strong> debt/income rose 375% -> 475%, housing +11%/yr, global credit losses "
                "&gt;USD 1T. Subprime originations surged from USD 35B (4.5%, 1994) to USD 600B (20%, 2006; USD 1.3T outstanding). "
                "<strong>Alt-A</strong> = strong credit score but missing income/asset documentation.</li>"
                "<li><strong>five delinquency drivers:</strong> weak credit, falling down payments (43% of 2005 first-time buyers "
                "put 0% down), 2/28 ARM teaser resets as Fed funds rose 1% -> 5.25%, falling home prices (LTV &gt;100%), and "
                "predatory/broker volume incentives (NINJA and liar loans).</li>"
                "<li><strong>Basel II capital arbitrage:</strong> whole mortgages carried 50% RWA vs. 20% RWA for AAA tranches, "
                "incentivizing banks to hold AAA tranches in off-balance-sheet SIVs/conduits funded by ABCP.</li>"
                "<li><strong>rating agency failures:</strong> issuer-pay conflict of interest, short historical subprime data, "
                "and unverified arranger inputs.</li>"
                "</ul>"
            ),
        },
        {
            "title": "10.5-10.9 wholesale freeze, valuation opacity, central banks & contagion",
            "html": (
                "<ul>"
                "<li><strong>wholesale debt (repos &amp; ABCP):</strong> primary dealer repo grew USD 1.6T (2000) -> &gt;USD 4.5T "
                "(2008). Repos are <strong>excluded from bankruptcy automatic stay</strong>. During the crisis, repo haircuts "
                "jumped from ~0% to &gt;45% (figure 10.2) and Libor-OIS exploded from 2-5 bps (figure 10.1 -> bi-curve pricing &amp; CVA).</li>"
                "<li><strong>Gorton liquidity-to-solvency spiral:</strong> rising repo haircuts force simultaneous fire sales, "
                "depressing asset prices below debt and wiping out equity (Bear Stearns, Northern Rock, Lehman all met Basel "
                "minimums before failing).</li>"
                "<li><strong>valuation opacity (FASB levels):</strong> Level 1 (observable prices), Level 2 (MTM), Level 3 "
                "(unobservable model inputs — CDO-squared, complex MBS). Aug 2007: BNP Paribas froze 3 funds (USD 2.2B) due to "
                "inability to value subprime assets, freezing wholesale markets.</li>"
                "<li><strong>Sept 2008 cascade &amp; Fed rescue:</strong> Lehman bankruptcy, Fannie/Freddie conservatorship, AIG "
                "USD 150B rescue, Goldman/Morgan Stanley converted to BHCs. Fed deployed <strong>TAF</strong>, "
                "<strong>PDCF</strong>, discount window expansion, and Treasury deployed <strong>TARP</strong> (Oct 2008).</li>"
                "<li><strong>systemic contagion:</strong> illiquid CDOs forced hedge funds to fire-sell liquid high-rated assets, "
                "banks hoarded cash for SIV credit lines, and credit tightened globally.</li>"
                "</ul>"
            ),
        },
        {
            "title": "kaplan schweser highlights & stress metrics",
            "html": (
                "<ul>"
                "<li><strong>subprime loan features:</strong> 30-yr <em>2-28 ARMs</em> (2-yr teaser reset), 100% LTV, "
                "interest-only, <em>NINJA</em> (no income/job/assets), and <em>liar loans</em> (unverified income).</li>"
                "<li><strong>rating agency failure:</strong> gave senior CDO tranches AAA using <em>prime historical data</em>, "
                "unverified issuer inputs, and an <em>issuer-pays conflict of interest</em>.</li>"
                "<li><strong>peak stress metrics (exam favorites):</strong> repo haircuts jumped from <strong>0% to ~45%</strong> "
                "(Sept 2008); <strong>LIBOR-OIS spread</strong> spiked from ~0% to <strong>&gt;3.6%</strong>.</li>"
                "<li><strong>Fed &amp; US response programs:</strong> cut rates, opened discount window to investment banks, "
                "<strong>TAF</strong> (Term Auction Facility for depository banks), <strong>PDCF</strong> (Primary Dealer Credit "
                "Facility via repos), Fannie/Freddie bailout (Sept 2008), and <strong>TARP</strong> (Oct 2008).</li>"
                "</ul>"
            ),
        },
    ],
    "FRM-11": [
        {
            "title": "i-ii. scope, principles & professional standards",
            "html": (
                "<ul>"
                "<li><strong>applicability:</strong> applies to all GARP Members (FRM/ERP holders, candidates, Board, committees, "
                "and staff).</li>"
                "<li><strong>three core principles:</strong> (1.1) <strong>Professional Integrity &amp; Ethical Conduct</strong> "
                "(honesty, competence, no disguised contrivances); (1.2) <strong>Conflicts of Interest</strong> (never perform "
                "conflicted services without <strong>full disclosure to all affected parties</strong>); (1.3) "
                "<strong>Confidentiality</strong> (prevent intentional and unintentional disclosure).</li>"
                "<li><strong>three professional standards:</strong> (2.1) <strong>Fundamental Responsibilities</strong> "
                "(<strong>personal ethical responsibility cannot be outsourced or delegated</strong>); (2.2) "
                "<strong>Best Practices</strong>; (2.3) <strong>Communication and Disclosure</strong> (clear, accurate, "
                "appropriate to audience).</li>"
                "</ul>"
            ),
        },
        {
            "title": "iii-iv. rules of conduct, local law precedence & enforcement",
            "html": (
                "<ul>"
                "<li><strong>1. integrity &amp; gifts:</strong> never offer, solicit, or accept gifts/benefits reasonably expected "
                "to compromise independence/objectivity; protect FRM exam integrity; if cultural/overlapping standards conflict, "
                "apply the <strong>higher standard</strong>.</li>"
                "<li><strong>2. conflicts of interest:</strong> fully disclose actual or potential conflicts and any matter "
                "impairing objectivity to all affected parties.</li>"
                "<li><strong>3. confidentiality:</strong> maintain client/employer confidentiality unless prior consent is given; "
                "<strong>never use confidential information for personal benefit</strong>.</li>"
                "<li><strong>4. fundamental responsibilities:</strong> obey all laws/regulations; cannot outsource ethics; "
                "do not overstate accuracy/certainty; <strong>clearly disclose limits of knowledge and expertise</strong>.</li>"
                "<li><strong>5. generally accepted practices:</strong> execute diligently and independently; "
                "<strong>clearly indicate any departure</strong> from generally accepted practices; <strong>distinguish between "
                "fact and opinion</strong>.</li>"
                "<li><strong>IV. local law precedence &amp; sanctions:</strong> when <strong>local laws/regulations conflict</strong> "
                "with the Code, <strong>local law takes precedence</strong> (whereas for overlapping cultural/professional customs, "
                "apply the higher standard). Violations risk <strong>temporary suspension or permanent removal</strong> from GARP "
                "Membership and removal of the right to use the FRM designation.</li>"
                "</ul>"
            ),
        },
        {
            "title": "kaplan schweser highlights & exam trap",
            "html": (
                "<ul>"
                "<li><strong>5-section structure:</strong> <em>Principles</em> (1. Professional Integrity &amp; Ethical Conduct, "
                "2. Conflict of Interest, 3. Confidentiality) + <em>Professional Standards</em> (4. Fundamental Responsibilities, "
                "5. Best Practices).</li>"
                "<li><strong>key exam trap — overlapping standards vs. law:</strong> among overlapping ethical standards or local "
                "customs (Sec. 1.7), apply the <strong>highest standard</strong>; if the Code conflicts with binding local "
                "<em>laws or regulations</em> (LO 11.b), <strong>local law takes priority</strong>.</li>"
                "<li><strong>cannot delegate ethics (Sec. 4.2):</strong> members cannot outsource or delegate ethical "
                "responsibilities; must also disclose limits of personal expertise (4.5), indicate departures from generally "
                "accepted practices (5.2), and distinguish <em>fact from opinion</em> (5.4).</li>"
                "</ul>"
            ),
        },
    ],
}
