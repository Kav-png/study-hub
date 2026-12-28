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
            "title": "module 1.1: risk basics, process & known vs. unknown",
            "html": (
                "<ul>"
                "<li><strong>definition of risk:</strong> uncertainty regarding future outcomes, with primary concern focused on unexpected "
                "downside losses. A large but predictable loss is a budgeted <em>cost</em>; risk is driven by the "
                "<strong>variability</strong> around what you expected.</li>"
                "<li><strong>risk management vs. risk taking:</strong> <em>risk management</em> trims preventable losses, "
                "smooths surprises, and picks how much uncertainty to accept. <em>Risk taking</em> is actively choosing "
                "extra risk to chase higher expected returns.</li>"
                "<li><strong>four-step loop:</strong> (1) identify risks -> (2) measure &amp; analyze -> (3) assess "
                "possible impact -> (4) manage (decide whether reward justifies risk).</li>"
                "<li><strong>how firms spot risks:</strong> brainstorming with leaders and frontline staff, industry "
                "reports/regulators/surveys, historical loss frequency &amp; severity logs, and scenario modeling.</li>"
                "<li><strong>known-to-unknown layers:</strong> (inner) <em>expected loss</em> (predictable) -> "
                "<em>unexpected loss</em> -> <em>known unknowns</em> (Knightian uncertainty: you know the factor exists "
                "but reliable probabilities cannot be assigned) -> (outer) <em>unknown unknowns</em> (unforeseeable tail risk events). "
                "Goal: push exposures inward toward measurable territory.</li>"
                "</ul>"
                "<figure class=\"md-figure\" style=\"margin:14px 0;\">"
                "<img src=\"/frm-part1/images/frm-known-unknown-layers.jpg\" alt=\"Known-to-Unknown Loss Categories diagram\" class=\"zoomable-img\" style=\"width:100%;max-width:720px;border-radius:10px;border:1px solid rgba(255,255,255,0.08);\" loading=\"lazy\" />"
                "<figcaption style=\"font-size:11.5px;color:var(--text-muted);margin-top:6px;\">Known-to-unknown loss categories: goal is shifting exposures inward toward measurable territory.</figcaption>"
                "</figure>"
                "<ul>"
                "<li><strong>four choices once a risk is spotted:</strong> <strong>Avoid</strong> (exit the market/line), "
                "<strong>Retain</strong> (keep it if reward beats expected pain), <strong>Mitigate</strong> (shrink size "
                "or odds with controls/hedges), <strong>Transfer</strong> (pass it to an insurer or derivatives counterparty).</li>"
                "<li><strong>macro and systemic limits:</strong> transferring risk is a <em>zero-sum</em> reallocation across the economy: "
                "it shifts risk between counterparties rather than eliminating aggregate risk. It fails when risk concentrates in too few hands (2007–2009), "
                "when leveraged derivatives amplify fire-sale herding, or when inaccurate accounting obscures true exposure.</li>"
                "</ul>"
            ),
        },
        {
            "title": "module 1.1: measuring risk, el vs. ul & three lines of defense",
            "html": (
                "<ul>"
                "<li><strong>Value at Risk (VaR):</strong> the loss threshold that a portfolio is expected to exceed with a given probability over a specified time horizon under normal market conditions (e.g., 1-day 95% VaR of USD 2.5M means a 5% probability of losing more than USD 2.5M in one day). "
                "Useful for liquid positions over short horizons in normal markets; unreliable for illiquid assets, abnormal markets, "
                "or long horizons, and does not measure loss severity <em>beyond</em> the cutoff.</li>"
                "</ul>"
                "<div class=\"notion-callout callout-tip\"><span class=\"callout-icon\" data-icon=\"calculator\"></span>"
                "<div class=\"callout-body\"><div class=\"callout-title\">worked example: historical 1-month var</div>"
                "<p><strong>Given:</strong> 1,000 monthly returns for a USD 1,000,000 portfolio; worst 5% (50th lowest return) = -15.5%.</p>"
                "<p><strong>Formula:</strong> $\\text{VaR}_{95\\%} = |r_{5\\%}| \\times \\text{Portfolio Value}$</p>"
                "<p><strong>Step:</strong> $0.155 \\times 1{,}000{,}000 = \\mathbf{\\text{USD } 155{,}000}$</p>"
                "<p><strong>Takeaway:</strong> There is a 5% chance of losing more than USD 155,000 over one month; however, VaR does <em>not</em> tell you how much worse the loss gets past that cutoff (use Expected Shortfall for tail severity).</p>"
                "</div></div>"
                "<ul>"
                "<li><strong>Expected Shortfall (ES / CVaR):</strong> fixes VaR's blind spot by averaging all losses "
                "<em>worse</em> than the VaR cutoff.</li>"
                "<li><strong>economic capital:</strong> liquid capital reserves held specifically to absorb <em>unexpected</em> "
                "losses and preserve solvency during adverse tail events.</li>"
                "<li><strong>qualitative stress tools:</strong> <em>scenario analysis</em> shocks multiple inputs at once "
                "to extreme known levels (focuses on severity, not odds). <em>Stress testing</em> shocks <strong>one</strong> "
                "variable at a time. <em>Reverse stress testing</em> starts from a fatal loss and asks what mix of exposures "
                "could cause it. Historical shocks use real data (may break if regimes change); hypothetical shocks add "
                "estimation/model risk.</li>"
                "<li><strong>Expected Loss (EL):</strong> predictable average loss in normal operations, estimated over short horizons from probability of default, exposure at default, and loss given default (treated as a forecasted operating expense priced into loan spreads): "
                "$$\\text{EL} = \\text{PD} \\times \\text{EAD} \\times \\text{LGD}$$</li>"
                "<li><strong>Unexpected Loss (UL) &amp; correlation risk:</strong> losses above EL when adverse events "
                "cluster: for example, recessions hit auto borrowers at the same time, or falling home prices push "
                "<em>both</em> default rates up and recovery values down simultaneously.</li>"
                "<li><strong>risk vs. reward limits &amp; ERM:</strong> higher yield spreads generally signal higher risk, "
                "but liquidity, taxes, and market risk appetite distort spreads (hardest to read on illiquid/private assets). "
                "Do not reduce enterprise risk to a single VaR figure: combine quantitative metrics with informed managerial judgment across silos (ERM).</li>"
                "<li><strong>conflicts of interest &amp; three lines of defense:</strong> insiders who know a risk best "
                "can game it (rogue trading or hiding losses to lift bonus pay). Stop this with: "
                "(1) frontline/business units owning risk -> (2) independent risk oversight -> (3) periodic internal audit.</li>"
                "</ul>"
            ),
        },
        {
            "title": "module 1.2: types of risk, interactions & raroc",
            "html": (
                "<ul>"
                "<li><strong>1. market risk</strong> (price/rate moves): <em>interest rate</em> (bond prices fall as rates "
                "rise; imperfect hedges add <strong>basis risk</strong>); <em>equity</em> (systematic/general market risk cannot be "
                "diversified away, whereas idiosyncratic/firm-specific risk can); <em>FX</em> (unhedged currency moves hurt margins/competitiveness); "
                "<em>commodity</em> (thin supply/trading causes bigger swings and sudden price jumps).</li>"
                "<li><strong>2. credit risk</strong> (counterparty fails to pay): <em>default</em> (missed interest/principal), "
                "<em>bankruptcy</em> (firm fails, collateral may fall short), <em>downgrade</em> (higher funding costs), "
                "and <em>counterparty/settlement risk</em> (Herstatt risk, 1974: one leg of an FX trade settles while the "
                "other bank shuts down).</li>"
                "<li><strong>worked example (recovery &amp; LGD):</strong> you have a USD 500k derivatives gain; a distressed "
                "counterparty pays USD 400k -> recovery rate = 80%, LGD = USD 100k (20%). Zero payment = 0% recovery.</li>"
                "<li><strong>7 quick credit checks:</strong> rate matches risk? spread across regions/industries? "
                "correlated factors? warning financial ratios? concentration (few large loans vs. many small loans)? individual PDs? "
                "correlated PDs?</li>"
                "<li><strong>3. liquidity risk:</strong> <em>funding liquidity risk</em> = inability to roll over/refinance debt or meet cash outflows "
                "(classic short-deposit / long-loan mismatch); <em>market liquidity</em> = too few buyers, forcing fire-sale "
                "discounts.</li>"
                "<li><strong>4. operational risk:</strong> failed internal processes, people, systems, or external events "
                "(IT outages, fraud, human error, cyberattacks, disasters, rogue traders). Under Basel, operational risk <em>includes</em> legal risk and <em>excludes</em> strategic and reputational risk. Hardest to quantify; requires "
                "strong controls.</li>"
                "<li><strong>5. legal &amp; regulatory risk:</strong> lawsuits (trying to void a trade) vs. rule changes "
                "(tax/margin rules altering trade value).</li>"
                "<li><strong>6. business &amp; strategic risk:</strong> <em>business</em> = everyday revenue/cost swings "
                "(demand, pricing, suppliers); <em>strategic</em> = big long-term bets (product launch, lending standards).</li>"
                "<li><strong>7. reputation risk:</strong> lost trust from financial-health or fairness doubts: usually "
                "triggered by another failure and accelerated by social media.</li>"
                "<li><strong>aggregation traps:</strong> derivatives notionals can net to zero while real volatility stays "
                "high, and option Greeks cannot be aggregated across different asset classes.</li>"
                "<li><strong>RAROC:</strong> "
                "$$\\text{RAROC} = \\frac{\\text{After-Tax Risk-Adjusted Expected Return}}{\\text{Economic Capital}}$$ "
                "Only green-light a project when RAROC beats the cost of equity/capital. Used to compare business units, "
                "vet new products, check pricing, and spot under-paid risks.</li>"
                "</ul>"
            ),
        },
        {
            "title": "reading 1 key concepts & exam traps",
            "html": (
                "<ul>"
                "<li><strong>variability vs. size:</strong> predictable large loss = budgeted expense (EL); unpredictable "
                "swing above average = risk (UL), covered by economic capital.</li>"
                "<li><strong>single-metric trap:</strong> VaR changes with method, horizon, and confidence level: and "
                "ignores losses past the cutoff. Pair it with ES, stress tests, and scenario analysis.</li>"
                "<li><strong>stress vs. scenario vs. reverse:</strong> one factor = stress test; multiple factors = scenario "
                "analysis; start from disaster and trace back = reverse stress test.</li>"
                "<li><strong>three lines order:</strong> (1) frontline business -> (2) independent risk function -> "
                "(3) internal audit.</li>"
                "<li><strong>Herstatt risk:</strong> FX settlement risk when time-zone gaps strand one side of a trade.</li>"
                "</ul>"
            ),
        },
    ],
    "FRM-2": [
        {
            "title": "module 2.1: four strategies, risk appetite & mapping",
            "html": (
                "<ul>"
                "<li><strong>four strategies &amp; when to use them:</strong> <em>Accept/retain</em> (minor risk where hedging "
                "costs more than it helps, investors want the exposure (e.g., a gold miner), or costs pass to buyers); "
                "<em>Avoid</em> (exit non-core risk: e.g., GE shedding finance units post-2008); <em>Mitigate</em> (keep it "
                "but shrink odds/size via higher loan rates, automation, or fuel-efficient fleets); <em>Transfer</em> "
                "(insurance or derivatives: adds cost and counterparty risk).</li>"
                "<li><strong>worked example (cyber exposure):</strong> if a core business faces a worst-case USD 75M cyber "
                "loss, avoidance is not feasible. Compare insurance premiums vs. security-upgrade costs and likely combine "
                "mitigation + transfer.</li>"
                "<li><strong>five-step corporate roadmap:</strong> (1) define risk appetite -> (2) map known risks -> "
                "(3) operationalize into policies/limits -> (4) execute -> (5) monitor &amp; adjust.</li>"
                "<li><strong>risk capacity vs. risk appetite vs. risk profile:</strong> <em>willingness</em> (how much risk leadership "
                "wants) is capped by <em>risk capacity</em> (maximum absorbable risk before insolvency/breach; <em>risk profile</em> is actual current exposure, kept below appetite) (controls and regulatory floors like the 3% Tier 1 leverage ratio). "
                "Keep a safety cushion between each layer: e.g., USD 200M capacity -> USD 170M appetite -> USD 150M operating cap.</li>"
                "<li><strong>board balancing act:</strong> communicate both externally (broad) and internally (specific "
                "limits/VaR). Remember <em>debtholders</em> prefer safety (upside capped at coupon) while <em>shareholders</em> "
                "may favor bolder upside bets.</li>"
                "<li><strong>risk mapping needs 5 details:</strong> magnitude, timing, location, basis (existing vs. "
                "high-probability forecast), and natural <em>netting</em> across exposures. Example: a copper buyer must "
                "know exact pounds, delivery dates, and plants before picking futures; an exporter selling into 12 countries "
                "in 8 currencies must map offsets before hedging.</li>"
                "</ul>"
            ),
        },
        {
            "title": "module 2.1: hedging pros, cons & real-world traps",
            "html": (
                "<ul>"
                "<li><strong>why hedge in practice:</strong> lowers bankruptcy/distress risk and debt costs, smooths "
                "cash flows and planning, sends a steady signal to stakeholders, and swaps/options can cost less than "
                "ongoing insurance.</li>"
                "<li><strong>why classical theory argues against firm-level hedging (and its limits):</strong> Modigliani–Miller (1958) "
                "assumes frictionless markets where investors hedge themselves; Sharpe's CAPM (1964) says ignore "
                "diversifiable risk. Real markets have taxes, transaction costs, and painful distress/bankruptcy costs.</li>"
                "<li><strong>practical downsides:</strong> pulls leadership off the core business, adds audit/compliance "
                "overhead, creates derivative leverage/balloon-payment surprises, exposes sensitive data, and carries "
                "mispricing risk.</li>"
                "<li><strong>execution pitfalls:</strong> wrong hedge size from poor mapping, fast-moving markets outpacing "
                "static hedges, skill gaps (can outsource), and internal miscommunication.</li>"
                "<li><strong>classic disaster (MGRM, 1993):</strong> Metallgesellschaft's US unit sold 10-year fixed-price "
                "fuel contracts (150M barrels) and hedged with short-term rolling futures/swaps. Oil swings triggered large "
                "margin calls. The parent liquidated the hedges at a loss (~USD 1.3B margin calls); prices then reversed, causing a second hit.</li>"
                "<li><strong>four habits of strong risk culture:</strong> repeat goals &amp; breach warnings, train staff "
                "on shared goals, spell out breach consequences, and make sure the board knows the firm's top-10 risks.</li>"
                "</ul>"
            ),
        },
        {
            "title": "module 2.2: hedging methods, limits & derivatives",
            "html": (
                "<ul>"
                "<li><strong>operational vs. financial hedging:</strong> <em>operational</em> stabilizes income-statement "
                "flows (inputs/revenues using forwards/futures); <em>financial</em> protects balance-sheet assets/liabilities "
                "(foreign debt, swaps, swaptions).</li>"
                "<li><strong>quick FX &amp; rate tools:</strong> foreign revenue -> currency puts (floor rate) or forwards "
                "(exact rate); foreign net assets -> forwards or matching foreign-currency debt; rate exposure -> interest "
                "rate swaps or swaptions.</li>"
                "<li><strong>static vs. dynamic hedging:</strong> <em>static</em> matches the exposure once up front "
                "(lower cost &amp; effort); <em>dynamic</em> rebalances as exposure shifts (higher fees, monitoring, and "
                "cash/margin swings). Watch hedge accounting mismatches and cross-border taxes too.</li>"
                "<li><strong>eight risk limits &amp; their blind spots:</strong> <em>stop-loss</em> (caps realized loss, "
                "ignores future moves); <em>notional</em> (poor proxy for true risk); <em>risk-specific</em> (hard to sum "
                "across firm); <em>maturity/gap</em> (manages rollover, misses price risk); <em>concentration</em> (misses "
                "correlation spikes); <em>Greeks</em> (model/estimation risk); <em>VaR</em> (blind to tail severity); "
                "<em>stress/scenario</em> (cannot exhaustively cover every possible crisis).</li>"
                "<li><strong>cost center vs. profit center:</strong> risk desk either minimizes harm (cost center) or "
                "actively chases trading profit (profit center).</li>"
                "<li><strong>seven core derivatives:</strong> forwards (custom OTC), futures (standardized exchange + "
                "clearinghouse), swaps (OTC cash-flow exchange), calls (right to buy), puts (right to sell), exotics "
                "(e.g., Asian average-price options), and swaptions (option to enter a swap).</li>"
                "<li><strong>exchange vs. OTC tradeoff:</strong> exchange = liquid, cheap, low counterparty risk, but "
                "standardized terms create <em>basis risk</em>. OTC = exact fit, but costlier, less liquid, and carries "
                "meaningful counterparty risk.</li>"
                "<li><strong>worked example (airlines &amp; jet fuel):</strong> no exchange-traded jet-fuel futures exist. "
                "Crude futures leave crack-spread <em>basis risk</em>; OTC jet-fuel hedges add <em>counterparty risk</em>; "
                "buying a refinery (like Delta) locks fuel supply but adds refining operational risk.</li>"
                "</ul>"
            ),
        },
        {
            "title": "reading 2 key concepts & exam traps",
            "html": (
                "<ul>"
                "<li><strong>firm vs. industry risk appetite:</strong> firm appetite is an internal board-set limit; "
                "headlines about \"industry risk appetite\" just mean current market mood.</li>"
                "<li><strong>buffer layering:</strong> leave margin below capacity and appetite (e.g., USD 200M capacity -> "
                "USD 170M appetite -> USD 150M operating cap) to absorb estimation error.</li>"
                "<li><strong>MGRM trap:</strong> maturity mismatch between 10-year fixed sales and rolling short-term "
                "futures creates funding liquidity risk via margin calls: even when the hedge is economically sound long term.</li>"
                "<li><strong>operational vs. financial:</strong> income statement = operational; balance sheet = financial.</li>"
                "</ul>"
            ),
        },
    ],
    "FRM-3": [
        {
            "title": "module 3.1: corporate governance & post-gfc regulations",
            "html": (
                "<ul>"
                "<li><strong>Sarbanes-Oxley (SOX, 2002 / effective 2003):</strong> enacted in response to Enron, WorldCom, Global Crossing, "
                "and Parmalat. CEO &amp; CFO personally certify SEC filings, maintain/disclose internal-control gaps, get "
                "annual control audits, and disclose qualified audit committee members. Europe skipped a SOX mandate and "
                "uses a voluntary <em>comply-or-explain</em> approach.</li>"
                "<li><strong>five GFC governance lessons:</strong> (1) executive accountability &amp; risk culture; balance <em>all stakeholders</em> (not just shareholders); "
                "internal vs. external director counts alone did not save banks; active <em>board risk education/oversight</em> "
                "mattered; turn clear <em>risk appetite</em> into real limits; curb reckless bets with deferred pay &amp; "
                "clawbacks.</li>"
                "<li><strong>BCBS standards (27 jurisdictions, non-binding):</strong> <em>Basel I</em> (1988: 8% capital "
                "of RWA); <em>Basel II</em> (2006, 3 pillars: Pillar 1 minimum capital, Pillar 2 supervisory review, Pillar 3 market discipline); "
                "<em>Basel III</em> (post-GFC: stricter common equity Tier 1, 30-day <strong>LCR</strong>, 1-year "
                "<strong>NSFR</strong>, plus macro overlay: <strong>3% leverage ratio</strong>, countercyclical buffer, "
                "G-SIB loss-absorbing capital, central clearing push, stronger tail stress tests). "
                "<em>FRTB (2016)</em> tightens trading-book market-risk rules. <strong>BCBS 2015 Corporate Governance (12 principles):</strong> board overall responsibility, qualified composition, board self-governance, senior management execution, conglomerate parent oversight, independent risk function under a CRO, risk identification/monitoring, firm-wide risk communication, compliance, internal audit, risk-aligned compensation, and stakeholder disclosure.</li>"
                "<li><strong>Dodd-Frank (2010, US):</strong> followed the 1999 repeal of Glass-Steagall. Key pillars: "
                "Fed oversight of SIFIs (&gt; USD 50B), orderly liquidation (end too-big-to-fail), living wills, "
                "transparent/cleared derivatives, <strong>Volcker Rule</strong> (no bank prop trading), CFPB, and "
                "macro stress tests (<strong>DFAST</strong> &gt; USD 10B; <strong>CCAR</strong> &gt; USD 50B). "
                "Europe's forward-looking equivalent is <strong>SREP</strong>.</li>"
                "<li><strong>best-practice board rules:</strong> majority-independent, industry-literate directors; "
                "separate <strong>CEO and Board Chairman</strong>; appoint a CRO with CEO reporting and direct full-board "
                "access; align pay with risk appetite; favor <em>economic</em> performance over accounting noise.</li>"
                "<li><strong>worked example (MF Global, 2011 bankruptcy):</strong> CEO &amp; Chair were the same person (Jon Corzine), "
                "CRO warnings were sidelined, and oversized sovereign-debt bets triggered roughly USD 1.6B in losses "
                "and bankruptcy.</li>"
                "</ul>"
            ),
        },
        {
            "title": "module 3.2: committees, cro, limits & pay incentives",
            "html": (
                "<ul>"
                "<li><strong>risk advisory director:</strong> an outside industry expert brought onto the board to educate "
                "directors, sit on risk &amp; audit committees, and bridge board–management communication.</li>"
                "<li><strong>board risk vs. management risk committees:</strong> the <em>board-level risk committee</em> "
                "approves appetite and oversees independently; <em>management-level committees</em> run day-to-day policy, "
                "monitor limits, and escalate issues.</li>"
                "<li><strong>nine board review items:</strong> risk policies, periodic reports, appetite vs. strategy, "
                "internal controls, financial reports, related-party deals, internal/external audits, governance best "
                "practices, and peer risk practices.</li>"
                "<li><strong>daily limit exception rule:</strong> frontline teams track intraday limits; a CRO may grant "
                "a temporary extension inside board tolerance bands, but <strong>every breach must be logged</strong> in "
                "the daily risk limit exception report.</li>"
                "<li><strong>incentives &amp; G20 pay reforms:</strong> standard bonuses act like a free call option "
                "(big upside, no downside). Post-2008 reforms: ban multi-year guaranteed bonuses, defer pay + add clawbacks, "
                "cap variable pay (100% of salary, or 200% with shareholder vote), disclose pay transparently, and keep "
                "the comp committee independent. <em>Example:</em> UBS bonus bonds forfeit if regulatory capital drops below 7.5%.</li>"
                "<li><strong>who does what:</strong> <em>senior management</em> designs policy &amp; tracks performance; "
                "<em>business units</em> run policy and flag breaches; <em>finance/ops</em> execute hedges and keep limits; "
                "<em>CRO / risk</em> monitors and reports to senior management + Risk Committee.</li>"
                "<li><strong>audit committee &amp; internal audit:</strong> independent from daily risk-taking; financially "
                "literate (GAAP/IFRS/controls). Internal auditors test controls, verify compliance, vet VaR/derivative models, "
                "and challenge assumptions (updated IIA standards, Jan 2017).</li>"
                "</ul>"
            ),
        },
        {
            "title": "reading 3 key concepts & exam traps",
            "html": (
                "<ul>"
                "<li><strong>board vs. management risk committee:</strong> board sets/approves appetite and supervises; "
                "management implements, tracks, and escalates.</li>"
                "<li><strong>SOX vs. Europe:</strong> SOX = US mandatory law; Europe = voluntary <em>comply-or-explain</em>.</li>"
                "<li><strong>DFAST vs. CCAR:</strong> DFAST (&gt; USD 10B) vs. CCAR (&gt; USD 50B). Europe's parallel = SREP.</li>"
                "<li><strong>CEO/Chair split:</strong> combining them concentrates power and weakens CRO pushback (MF Global).</li>"
                "<li><strong>BCBS legal force:</strong> Basel standards are best-practice guidelines: national regulators "
                "write them into binding law.</li>"
                "</ul>"
            ),
        },
    ],
    "FRM-4": [
        {
            "title": "module 4.1: credit derivatives & traditional mitigation",
            "html": (
                "<ul>"
                "<li><strong>two ways to transfer credit risk:</strong> <em>credit derivatives</em> (like CDS) or "
                "<em>securitization structures</em> (like CDO and CLO).</li>"
                "<li><strong>Credit Default Swap (CDS):</strong> a credit derivative functioning like default insurance: the protection buyer pays a regular "
                "(often quarterly) premium; the protection seller pays out if the reference issuer defaults. <em>Pros:</em> facilitates lending "
                "innovation, diversifies seller fee income, and provides <strong>pure credit-risk price discovery</strong> "
                "(isolated from interest-rate risk). <em>Cons:</em> counterparty risk if the seller cannot pay (pre-2008 weak "
                "oversight), and false comfort encouraging lax lending.</li>"
                "<li><strong>CDO vs. CLO vs. subtypes:</strong> a <strong>CDO</strong> pools mixed debt/ABS (mortgages, "
                "auto, credit cards) and slices it into tranches: <em>equity/first-loss</em> (highest coupon, paid last), "
                "<em>mezzanine</em> (middle), and <em>super senior/AAA</em> (lowest coupon, paid first). "
                "<strong>MBS</strong> = mortgage pool; <strong>CMO</strong> = mortgage-only CDO; <strong>ABCP</strong> = "
                "securitized short-term corporate debt; <strong>CDO-squared</strong> = unsold CDO tranches repackaged "
                "mostly for marketing, not risk reduction. A <strong>CLO</strong> pools rigorously underwritten corporate "
                "bank loans: held up far better post-2008 than CDOs.</li>"
                "<li><strong>six traditional credit-risk mitigants:</strong> (1) third-party insurance / single-borrower "
                "guarantee (e.g., MBIA on muni bonds); (2) exposure netting; (3) mark-to-market daily settlement (avoids "
                "balloon-payment default); (4) collateral (watch <strong>wrong-way risk</strong>); (5) termination clauses "
                "(auto-exit on downgrade/covenant breach); (6) reassignment (auto-transfer on trigger).</li>"
                "<li><strong>worked example (wrong-way risk):</strong> an energy producer pledges oil barrels as loan "
                "collateral; when oil prices crash, the borrower defaults <em>at the exact same time</em> its collateral "
                "loses value.</li>"
                "<li><strong>loan syndication:</strong> lead bank typically keeps ~20% and places ~80% with partner banks. "
                "<em>Firm commitment</em> = guarantees full loan; <em>best-efforts</em> = no guarantee. Syndication still "
                "leaves risk on the retained 20%: pair with CDS to hedge specific exposures.</li>"
                "</ul>"
            ),
        },
        {
            "title": "module 4.2: credit derivatives market & securitization",
            "html": (
                "<ul>"
                "<li><strong>2007–2009 GFC breakdown:</strong> risk concentrated in too few CDS sellers, while speculative "
                "<strong>naked CDSs</strong> inflated notional to ~USD 45T. When Lehman failed, ~USD 400B of its "
                "USD 600B debt had CDS protection: pushing major protection sellers (e.g., AIG and monoline insurers such as MBIA/Ambac) toward insolvency. Meanwhile 2004–2006 Fed rate hikes, "
                "ARM resets, and falling home prices hit subprime MBS/CDOs. Root cause: <em>misuse/abuse</em>, not the tools "
                "themselves.</li>"
                "<li><strong>post-crisis reforms:</strong> <em>Dodd-Frank (2010)</em> added the Volcker Rule (curbs prop "
                "trading) and swaps oversight; <em>SEC Section 15G (2014)</em> forces securitizers to keep "
                "<strong>&ge;5% unhedged credit risk</strong> (\"skin in the game\").</li>"
                "<li><strong>4-step securitization via SPV:</strong> (1) set up an off-balance-sheet <strong>SPV</strong> "
                "-> (2) SPV borrows funds to buy loans -> (3) pool and slice into seniority/rating tranches -> (4) sell "
                "tranches to investors. <em>Milestones:</em> 1970 MBS, 1983 CMO, 1985 auto ABS, 1987 CDO &amp; card ABS, "
                "early 1990s CLO. <em>[diagram helpful: 4-step SPV securitization flow + junior-to-senior tranche waterfall]</em></li>"
                "<li><strong>buy-and-hold vs. originate-to-distribute (OTD):</strong> buy-and-hold keeps loans and rewards "
                "<em>loan quality</em>; OTD sells loans for fees and rewards <em>loan volume</em> (4 pros: bank profit, "
                "risk dispersion, investor choice, wider loan access; 3 cons: moral hazard, misaligned incentives, opacity).</li>"
                "<li><strong>SIV trap:</strong> an <strong>SIV</strong> is a specialized off-balance-sheet SPV funded "
                "short-term to buy long-term securitized debt for spread arbitrage: leveraging up losses when defaults hit.</li>"
                "</ul>"
            ),
        },
        {
            "title": "reading 4 key concepts & exam traps",
            "html": (
                "<ul>"
                "<li><strong>CDS pure signal:</strong> isolates credit risk without interest-rate noise (unlike bond prices).</li>"
                "<li><strong>CDO vs. CLO:</strong> mortgage/ABS-heavy CDOs collapsed; corporate-loan CLOs survived far better.</li>"
                "<li><strong>syndication trap:</strong> sharing a loan cuts size, not targeted risk on the retained ~20% slice.</li>"
                "<li><strong>Section 15G rule:</strong> securitizers must retain at least <strong>5%</strong> unhedged.</li>"
                "<li><strong>SIV vs. SPV:</strong> every SIV is an SPV, built specifically to arbitrage short- vs. long-term rates.</li>"
                "</ul>"
            ),
        },
    ],
    "FRM-5": [
        {
            "title": "module 5.1: modern portfolio theory & capital market line",
            "html": (
                "<ul>"
                "<li><strong>Markowitz MPT (3 core assumptions):</strong> (1) normally distributed returns (care only about "
                "mean &amp; variance); (2) rational, risk-averse investors; (3) frictionless perfect markets (no taxes/fees, "
                "free info).</li>"
                "<li><strong>diversification &amp; correlation ($\\rho$):</strong> $\\rho = +1$ gives zero diversification; "
                "any $\\rho < 1$ lowers variance below the weighted average; $\\rho = -1$ allows a zero-variance portfolio. "
                "Only <strong>systematic (market) risk</strong> is priced: idiosyncratic risk can be diversified away for free.</li>"
                "<li><strong>efficient frontier:</strong> curve of portfolios maximizing expected return for each level of total risk ($\\sigma$), starting at the <strong>Global Minimum Variance (GMV)</strong> "
                "portfolio. Below GMV = inefficient; above frontier = unattainable. <em>[diagram helpful: Markowitz efficient frontier with GMV point and tangent CML from risk-free rate]</em></li>"
                "<li><strong>Capital Market Line (CML):</strong> add a risk-free asset ($R_F$) and homogeneous expectations "
                "-> one line tangent to the <strong>market portfolio ($M$)</strong>. Left of $M$ = lending at $R_F$; "
                "right of $M$ = borrowing/leverage. "
                "$$E(R_P) = R_F + \\left[\\frac{E(R_M) - R_F}{\\sigma_M}\\right]\\sigma_P$$</li>"
                "</ul>"
            ),
        },
        {
            "title": "module 5.2: deriving & applying capm & sml",
            "html": (
                "<ul>"
                "<li><strong>7 CAPM assumptions:</strong> free info, zero friction/taxes, infinitely divisible assets, "
                "price takers, mean-variance utility, unlimited borrowing/lending at $R_F$, and single-period homogeneous expectations.</li>"
                "<li><strong>beta ($\\beta$):</strong> measures systematic risk relative to the market ($\\beta_M = 1$). "
                "$\\beta > 1$ = cyclical (amplifies moves); $\\beta < 1$ = defensive (dampens moves). Estimated via OLS slope "
                "of excess asset returns vs. excess market returns. "
                "$$\\beta_i = \\frac{\\text{cov}_{i,M}}{\\sigma_M^2} = \\rho_{i,M}\\frac{\\sigma_i}{\\sigma_M}$$</li>"
                "<li><strong>CAPM / Security Market Line (SML):</strong> intercept = $R_F$, slope = MRP = $E(R_M) - R_F$. "
                "$$E(R_i) = R_F + [E(R_M) - R_F]\\beta_i$$ <em>[diagram helpful: SML plotting undervalued assets above line and overvalued assets below line]</em></li>"
                "<li><strong>mispricing rule:</strong> analyst expected return &gt; CAPM required return -> plots "
                "<strong>above SML (undervalued, buy)</strong>; below SML -> overvalued (avoid/short).</li>"
                "</ul>"
                "<div class=\"notion-callout callout-tip\"><span class=\"callout-icon\" data-icon=\"calculator\"></span>"
                "<div class=\"callout-body\"><div class=\"callout-title\">worked examples: beta &amp; capm hurdle rate</div>"
                "<p><strong>1. Asset Beta:</strong> Given $\\sigma_M = 20\\%$, $\\sigma_A = 30\\%$, $\\rho_{A,M} = 0.80$ (or $\\text{cov}_{A,M} = 0.048$):</p>"
                "<p>$$\\beta_A = 0.80 \\times \\frac{0.30}{0.20} = 1.2 \\qquad \\text{check: } \\frac{0.048}{0.20^2} = \\frac{0.048}{0.04} = \\mathbf{1.2}$$</p>"
                "<p><strong>2. CAPM Required Return:</strong> Given $R_F = 4\\%$, $\\text{MRP} = 5\\%$, $\\beta = 1.5$:</p>"
                "<p>$$E(R) = 4\\% + 1.5(5\\%) = 4\\% + 7.5\\% = \\mathbf{11.5\\%}$$</p>"
                "<p><strong>Takeaway:</strong> Compare your analyst forecast against 11.5%. Above 11.5% plots above the SML (undervalued / buy); below 11.5% plots below the SML (overvalued / avoid).</p>"
                "</div></div>"
            ),
        },
        {
            "title": "module 5.3: performance evaluation measures",
            "html": (
                "<ul>"
                "<li><strong>rule of thumb:</strong> for the <strong>five reward-to-risk ratios</strong> (Sharpe, Treynor, Jensen's alpha, Information Ratio, Sortino), <strong>higher = better</strong>. <strong>Tracking Error (TE)</strong> is a dispersion/risk measure (active-return volatility used as the IR denominator), not a higher-is-better metric.</li>"
                "<li><strong>Sharpe (SPI):</strong> $\\text{SPI} = \\frac{E(R_P)-R_F}{\\sigma_P}$: total risk; works for "
                "<em>all</em> portfolios; market SPI = CML slope.</li>"
                "<li><strong>Treynor (TPI):</strong> $\\text{TPI} = \\frac{E(R_P)-R_F}{\\beta_P}$: systematic risk; "
                "use for <em>well-diversified</em> portfolios; market TPI = MRP = SML slope.</li>"
                "<li><strong>Jensen's alpha ($\\alpha_P$):</strong> $\\alpha_P = E(R_P) - \\{R_F + [E(R_M)-R_F]\\beta_P\\}$ "
                ": excess over CAPM; best for comparing similar-$\\beta$ portfolios. Positive TPI beating market always means "
                "positive $\\alpha$, though TPI and JPI <em>rankings can differ</em>.</li>"
                "<li><strong>tracking error (TE) &amp; Information Ratio (IR):</strong> active return $= R_P - R_B$; "
                "$\\text{TE} = \\sigma(R_P - R_B)$ (volatility of active return, NOT active return itself); "
                "$\\text{IR} = \\frac{E(R_P - R_B)}{\\text{TE}}$.</li>"
                "<li><strong>Sortino ratio:</strong> $\\text{Sortino} = \\frac{R_P - R_{\\text{MIN}}}{\\text{downside deviation}}$ "
                ": penalizes only returns below minimum acceptable return ($R_{\\text{MIN}}$).</li>"
                "</ul>"
                "<div class=\"notion-callout callout-tip\"><span class=\"callout-icon\" data-icon=\"calculator\"></span>"
                "<div class=\"callout-body\"><div class=\"callout-title\">worked examples: sharpe, treynor, alpha, ir &amp; sortino</div>"
                "<p><strong>Part A (10-stock portfolio vs. market):</strong> Given $R_P=14\\%$, $\\sigma_P=25\\%$, $\\beta_P=1.1$, $R_M=12.5\\%$, $\\sigma_M=20.2\\%$, $R_F=2.6\\%$.</p>"
                "<p>1. $\\text{SPI}_P = \\frac{14 - 2.6}{25} = \\mathbf{0.456}$ vs. $\\text{SPI}_M = \\frac{12.5 - 2.6}{20.2} = \\mathbf{0.490}$ (trails market).</p>"
                "<p>2. $\\text{TPI}_P = \\frac{14 - 2.6}{1.1} = \\mathbf{10.36\\%}$ vs. $\\text{TPI}_M = 12.5 - 2.6 = \\mathbf{9.90\\%}$ (beats market).</p>"
                "<p>3. $\\alpha_P = 14\\% - [2.6\\% + 1.1(9.9\\%)] = 14\\% - 13.49\\% = \\mathbf{+0.51\\%}$.</p>"
                "<p><em>Why Sharpe disagrees with Treynor/Alpha:</em> the 10-stock portfolio is under-diversified, so idiosyncratic risk inflates $\\sigma_P$.</p>"
                "<p><strong>Part B (IR &amp; Sortino):</strong> Given $R_P=15\\%$, $R_B=12\\%$, $\\text{TE}=9\\%$, $R_{\\text{MIN}}=4\\%$, downside dev $=7\\%$.</p>"
                "<p>$$\\text{IR} = \\frac{15\\% - 12\\%}{9\\%} = \\mathbf{0.33}, \\qquad \\text{Sortino} = \\frac{15\\% - 4\\%}{7\\%} = \\mathbf{1.57}$$</p>"
                "</div></div>"
            ),
        },
        {
            "title": "reading 5 key concepts & exam traps",
            "html": (
                "<ul>"
                "<li><strong>CML vs. SML:</strong> CML uses <em>total risk</em> ($\\sigma_P$) for efficient portfolios only; "
                "SML uses <em>systematic risk</em> ($\\beta_i$) for all assets and portfolios.</li>"
                "<li><strong>Sharpe vs. Treynor trap:</strong> poorly diversified portfolios look worse on Sharpe "
                "(idiosyncratic risk inflates $\\sigma_P$) than on Treynor.</li>"
                "<li><strong>TE trap:</strong> tracking error is the <em>standard deviation</em> of active returns, not the "
                "mean difference $R_P - R_B$.</li>"
                "<li><strong>Sortino downside only:</strong> upside volatility above $R_{\\text{MIN}}$ never hurts Sortino.</li>"
                "</ul>"
            ),
        },
    ],
    "FRM-6": [
        {
            "title": "module 6.1: apt assumptions & multifactor inputs",
            "html": (
                "<ul>"
                "<li><strong>APT (Stephen Ross, 1976) vs. CAPM:</strong> CAPM uses one market factor; APT allows multiple "
                "macro or financial factors with only <strong>3 simpler assumptions</strong>: (1) profit-maximizing investors; "
                "(2) frictionless markets; (3) <strong>no arbitrage</strong>. Flexibility is a strength (custom fit) and a "
                "weakness (no fixed factor list -> model risk).</li>"
                "<li><strong>Chen, Roll &amp; Ross (1986) 4 macro factors:</strong> yield-curve spread, expected vs. "
                "unexpected inflation, industrial production, and corporate credit spread.</li>"
                "<li><strong>return-generating model:</strong> "
                "$$R_i = E(R_i) + \\beta_1 F_1 + \\beta_2 F_2 + \\dots + \\beta_k F_k + e_i$$ "
                "where $F_j$ = factor surprise, $\\beta_j$ = factor loading/sensitivity, and $E(e_i) = 0$.</li>"
                "<li><strong>worked example (GDP surprise):</strong> expected GDP = 3.2%, actual = 2.2% -> surprise "
                "$F_{\\text{GDP}} = -1\\%$. With $\\beta_{\\text{GDP}} = 2.0$, stock return shifts by $2.0 \\times (-1\\%) = -2\\%$.</li>"
                "</ul>"
            ),
        },
        {
            "title": "module 6.2: applying multifactor models, hedging & fama-french",
            "html": (
                "<ul>"
                "<li><strong>well-diversified arbitrage rule:</strong> APT need not hold for every individual security, "
                "but must hold for <em>nearly all</em> securities so no arbitrage portfolio exists.</li>"
                "<li><strong>multifactor expected return:</strong> "
                "$$E(R_i) = R_F + \\beta_1 RP_1 + \\beta_2 RP_2 + \\beta_3 RP_3$$</li>"
                "<li><strong>factor hedging &amp; 3 challenges:</strong> combine long/short portfolios or single-factor "
                "derivatives + $R_F$ to cancel unwanted $\\beta$s (or isolate pure arbitrage $\\alpha$). Watch out for: "
                "(1) <em>model risk</em> (shifting betas / wrong factors); (2) <em>rebalancing trade-off</em> (too often = "
                "high trading costs; too rare = drift); (3) <em>non-stationarity</em> (crisis correlation breaks).</li>"
                "<li><strong>Fama-French 3-factor model (1996):</strong> "
                "$$E(R_i) = R_F + \\beta_{i,M}RP_M + \\beta_{i,\\text{SMB}}F_{\\text{SMB}} + \\beta_{i,\\text{HML}}F_{\\text{HML}}$$ "
                "<strong>SMB</strong> = small minus big (size); <strong>HML</strong> = high minus low book-to-market (value). "
                "Both are zero-investment long/short hedge strategies. <em>Extensions:</em> Carhart (1997) adds "
                "<strong>momentum</strong>; Fama-French (2015) adds <strong>RMW</strong> (profitability) and <strong>CMA</strong> "
                "(investment).</li>"
                "</ul>"
                "<div class=\"notion-callout callout-tip\"><span class=\"callout-icon\" data-icon=\"calculator\"></span>"
                "<div class=\"callout-body\"><div class=\"callout-title\">worked examples: single-factor, two-factor &amp; fama-french</div>"
                "<p><strong>1. Single- vs. Two-Factor Surprise:</strong> Given $E(R)=10\\%$, $\\beta_{\\text{GDP}^*}=2.0$, GDP expected $3.2\\%$, actual $2.6\\%$ ($F_{\\text{GDP}^*}=-0.60\\%$); CS expected $1.0\\%$, actual $0.75\\%$ ($F_{\\text{CS}^*}=-0.25\\%$), $\\beta_{\\text{CS}^*}=1.5$ (realized return = $8.25\\%$).</p>"
                "<p>Single-factor: $10\\% + 2.0(-0.60\\%) = \\mathbf{8.80\\%}$.</p>"
                "<p>Two-factor: $8.80\\% + 1.5(-0.25\\%) = 8.80\\% - 0.375\\% = \\mathbf{8.43\\%}$ (much closer to actual $8.25\\%$).</p>"
                "<p><strong>2. Fama-French 3-Factor:</strong> Given $R_F=2.75\\%$, $\\beta_M=0.85$ ($RP_M=8.5\\%$), $\\beta_{\\text{SMB}}=1.65$ ($F_{\\text{SMB}}=2.5\\%$), $\\beta_{\\text{HML}}=-0.25$ ($F_{\\text{HML}}=1.75\\%$).</p>"
                "<p>$$E(R_i) = 2.75\\% + 0.85(8.5\\%) + 1.65(2.5\\%) - 0.25(1.75\\%) = 2.75\\% + 7.225\\% + 4.125\\% - 0.4375\\% = \\mathbf{13.66\\%}$$</p>"
                "</div></div>"
            ),
        },
        {
            "title": "reading 6 key concepts & exam traps",
            "html": (
                "<ul>"
                "<li><strong>residual ($e_i$) vs. alpha ($\\alpha$):</strong> $e_i$ = random firm-specific shock in realized "
                "return; $\\alpha$ = regression intercept (expected return unexplained by model factors).</li>"
                "<li><strong>APT flexibility trade-off:</strong> no fixed factor list avoids rigid assumptions, but increases "
                "model risk and requires periodic beta re-estimation.</li>"
                "<li><strong>SMB &amp; HML construction:</strong> long small / short big; long high B/M (value) / short low B/M.</li>"
                "</ul>"
            ),
        },
    ],
    "FRM-7": [
        {
            "title": "module 7.1: data quality, governance & architecture (p1-2)",
            "html": (
                "<ul>"
                "<li><strong>4 benefits of strong RDARR:</strong> (1) spot bank-wide problems early (no silos); (2) find "
                "recovery options in stress (e.g., merger partners); (3) improve resolvability for G-SIBs; (4) smarter "
                "decisions, lower losses, higher profitability.</li>"
                "<li><strong>4 model risks &amp; BCBS 239 origin:</strong> <em>input risk</em> (poor data quality), <em>estimation "
                "risk</em>, <em>valuation risk</em>, <em>hedging risk</em>. Legacy silos and inconsistent IDs (failing to "
                "link one customer's loans/cards) pushed BCBS to issue 14 principles: and fueled the rise of Chief Data "
                "Officers (CDOs).</li>"
                "<li><strong>Principle 1: Governance (6 pillars):</strong> documented, independently validated, reviewed "
                "in new products &amp; M&amp;A (pre-deal RDARR check + integration plan), independent of legal/regional silos, "
                "funded/prioritized by senior mgmt, and overseen by the board.</li>"
                "<li><strong>Principle 2: Architecture &amp; IT:</strong> must work in <em>both</em> normal and stress "
                "times; embedded in planning/BIA; integrated taxonomy/metadata/naming (automated reconciliation if multiple "
                "models exist); clear data ownership.</li>"
                "<li><strong>4 data models (schemas):</strong> <em>Conceptual</em> (most abstract: business concepts), "
                "<em>Semantic</em> (logical meaning &amp; relationships), <em>Logical</em> (full detail without tech specs), "
                "<em>Physical</em> (tables, columns, primary/foreign keys).</li>"
                "</ul>"
            ),
        },
        {
            "title": "module 7.2: risk data aggregation & reporting (p3-11)",
            "html": (
                "<ul>"
                "<li><strong>aggregation (Principles 3–6):</strong> "
                "<strong>P3 Accuracy &amp; Integrity</strong> (automated, accounting-grade controls, single authoritative "
                "source, strict spreadsheet rules); <strong>P4 Completeness</strong> (all material on/off-balance-sheet risks, "
                "disclose gaps); <strong>P5 Timeliness</strong> (fast crisis aggregation for 6 critical risks: large borrowers, "
                "counterparty/derivatives, trading limits, regional/sector concentrations, liquidity, urgent op-risk); "
                "<strong>P6 Adaptability</strong> (ad hoc stress/supervisory queries, drill-downs, slicing by region/class).</li>"
                "<li><strong>core trade-off:</strong> pushing <em>timeliness</em> can hurt accuracy/completeness; rigid "
                "<em>accuracy</em> controls can reduce adaptability; balance all four.</li>"
                "<li><strong>reporting (Principles 7–11):</strong> "
                "<strong>P7 Accuracy</strong> (reconciled, materiality thresholds); <strong>P8 Comprehensiveness</strong> "
                "(11 areas: credit risk, market risk, liquidity risk, operational risk, stress test results, capital adequacy, regulatory capital, liquidity projections, capital "
                "projections, concentrations, funding plans); <strong>P9 Clarity &amp; Usefulness</strong> (tailored to "
                "audience; more qualitative context at higher aggregation); <strong>P10 Frequency</strong> (rises in stress: "
                "except massive stochastic runs needing QC time); <strong>P11 Distribution</strong> (timely + confidential "
                "with receipt confirmation).</li>"
                "<li><strong>compliance gap (PwC study):</strong> banks do better on reporting (P7–11) than on aggregation "
                "(P3–6), governance (P1), and IT architecture (P2).</li>"
                "<li><strong>supervisory principles (P12–14):</strong> <strong>P12 Review</strong> (periodic supervisory assessment), <strong>P13 Remedial Actions</strong> (fix gaps promptly), <strong>P14 Home/Host Cooperation</strong> (cross-border coordination).</li>"
                "</ul>"
            ),
        },
        {
            "title": "reading 7 key concepts & exam traps",
            "html": (
                "<ul>"
                "<li><strong>Pillar 1 vs. Pillar 2 risks:</strong> Pillar 1 (core capital) = credit, market, operational; "
                "Pillar 2 adds business, reputation, concentration, and strategic risks.</li>"
                "<li><strong>schema order (abstract -> build):</strong> conceptual -> semantic -> logical -> physical.</li>"
                "<li><strong>P1 M&amp;A rule:</strong> evaluate the target's RDARR <em>before</em> closing and set an "
                "integration timeline.</li>"
                "<li><strong>P10 crisis exception:</strong> reporting speeds up in crises: unless complex stochastic cash-flow "
                "simulations need extra time to preserve accuracy.</li>"
                "</ul>"
            ),
        },
    ],
    "FRM-8": [
        {
            "title": "module 8.1: erm vs. silos & the five dimensions",
            "html": (
                "<ul>"
                "<li><strong>silos vs. ERM (6 contrasts):</strong> traditional silos manage each risk separately (missed links, "
                "overhedging, incomparable metrics). <strong>ERM</strong> integrates them under one CRO/global committee to "
                "cut earnings volatility and maximize value: (1) cross-unit view spots diversification/concentrations; "
                "(2) integrated managers + CRO; (3) apples-to-apples metrics (VaR, scenarios); (4) firm-wide aggregation; "
                "(5) multi-trigger instruments; (6) linked to capital, balance sheet &amp; financing.</li>"
                "<li><strong>three integration payoffs:</strong> organization integration -> <em>effectiveness</em>; "
                "risk-transfer integration -> <em>better reporting</em>; business-process integration -> <em>stronger performance</em>.</li>"
                "<li><strong>five ERM dimensions:</strong> (1) <strong>Targets</strong> (risk appetite linked to pay &amp; "
                "limits, aligned with strategy); (2) <strong>Structure</strong> (CRO, committees, reporting lines); "
                "(3) <strong>Identification &amp; Metrics</strong> (scenarios, stress tests, VaR, total cost of risk, "
                "concentrations across loans, sectors, single borrowers &amp; third-party vendors); (4) <strong>ERM Strategies</strong> "
                "(avoid/mitigate/transfer at firm scale); (5) <strong>Culture</strong> (tone from top down).</li>"
                "<li><strong>exam trap: CRO rebranding:</strong> naming a CRO changes nothing if it feels like empty "
                "rebranding; also only ~half of CROs review compensation plans even though misaligned incentives drive excessive risk-taking.</li>"
                "</ul>"
            ),
        },
        {
            "title": "module 8.2: risk culture, scenario analysis & capital planning",
            "html": (
                "<ul>"
                "<li><strong>FSB's 4 risk-culture indicators:</strong> (1) tone from the top; (2) effective communication "
                "&amp; challenge (dissent welcomed); (3) incentives aligned with appetite; (4) clear accountability &amp; "
                "escalation. Operates across enterprise, group (groupthink), and individual layers.</li>"
                "<li><strong>5 barriers to strong culture:</strong> gaming indicators (\"managing the metric\"), weak board "
                "education/shared language, siloed sales subcultures, the <em>culture cycle</em> (fear fades after crises), "
                "and the <em>curse of data</em> (giant datasets needing ML to spot warning signals). <em>Limit:</em> surveys "
                "track direction, not dollar losses.</li>"
                "<li><strong>sensitivity vs. scenario analysis:</strong> sensitivity shifts <em>one</em> input; scenario "
                "analysis shifts <em>multiple linked inputs</em> around one narrative (main tail-risk tool post-2008). "
                "<em>Pros:</em> frequency-agnostic, intuitive, forward-looking, builds contingency plans. <em>Cons:</em> "
                "qualitative odds, complex, limited scenarios built, backward-looking bias toward the last crisis.</li>"
                "<li><strong>US stress tests:</strong> 2009 SCAP -> annual <strong>DFAST</strong> (assets &ge; USD 10B, "
                "prescriptive) &amp; <strong>CCAR</strong> (assets &ge; USD 50B, dynamic 9-quarter projections incl. dividends "
                "&amp; buybacks). Three Fed scenarios: Baseline, Adverse, Severely Adverse (28 headline macro variables in 2018).</li>"
                "<li><strong>minimum capital floors across scenarios:</strong> CET1 &ge; 4.5%, Tier 1 risk-based &ge; 6%, "
                "Total risk-based &ge; 8%, Tier 1 leverage &ge; 4%.</li>"
                "<li><strong>CoCos &amp; reverse stress testing:</strong> <em>CoCos</em> convert debt to equity on capital "
                "or stock-drop triggers (cuts crisis cash drain, acts as generic risk transfer). <em>Reverse stress testing</em> "
                "works backward from crippling KPI failure to find what breaks the firm.</li>"
                "</ul>"
            ),
        },
        {
            "title": "reading 8 key concepts & exam traps",
            "html": (
                "<ul>"
                "<li><strong>ERM = whole portfolio:</strong> stops overhedging, spots crossover risks, and uses comparable "
                "cross-unit metrics.</li>"
                "<li><strong>double-edged scenario traits:</strong> narrative scenarios are both intuitive (pro) and complex "
                "(con): weigh both sides on exam stems.</li>"
                "<li><strong>DFAST vs. CCAR:</strong> DFAST (&ge; USD 10B) vs. CCAR (&ge; USD 50B, dynamic 9-quarter capital plans).</li>"
                "<li><strong>capital floor set:</strong> 4.5% CET1 · 6% Tier 1 · 8% Total · 4% Tier 1 leverage.</li>"
                "</ul>"
            ),
        },
    ],
    "FRM-9": [
        {
            "title": "module 9.1: interest rate, liquidity & hedging disasters",
            "html": (
                "<figure class=\"md-figure\" style=\"margin:10px 0 14px;\">"
                "<img src=\"/frm-part1/images/frm-b1-timeline.jpg\" alt=\"Key Risk Disasters and Regulatory Milestones 1974-2016\" class=\"zoomable-img\" style=\"width:100%;max-width:820px;border-radius:10px;border:1px solid rgba(255,255,255,0.08);\" loading=\"lazy\" />"
                "<figcaption style=\"font-size:11.5px;color:var(--text-muted);margin-top:6px;\">Key risk disasters and regulatory milestones (1974-2016).</figcaption>"
                "</figure>"
                "<ul>"
                "<li><strong>1980s US S&amp;L crisis (interest rate risk):</strong> funded 10-yr fixed mortgages with "
                "short-term deposits under Reg Q caps. Late-70s inflation + Fed hikes inverted margins (paying 6% vs. earning 5%). "
                "<strong>1,043 of 3,234</strong> S&amp;Ls failed (~USD 160B bailout). <em>Lesson:</em> match duration or use "
                "caps/floors/swaps.</li>"
                "<li><strong>Continental Illinois (1984, funding liquidity):</strong> bought ~USD 1B energy loans from "
                "failed Penn Square (1981); relied on wholesale Fed/CD/foreign funding -> ~20% deposit run in 10 days -> "
                "Fed rescue coined \"too big to fail.\"</li>"
                "<li><strong>Northern Rock (2007, funding liquidity):</strong> grew OTD mortgages 20%/yr using global "
                "short wholesale funding. Freeze + leaked BoE support triggered a retail depositor run (limited deposit insurance) -> "
                "nationalized.</li>"
                "<li><strong>Lehman Brothers (Sept 15, 2008, funding liquidity):</strong> illiquid mortgage holdings at "
                "<strong>31:1 leverage</strong> funded via overnight repos. Lenders refused to roll -> bankruptcy.</li>"
                "<li><strong>ALM trade-offs:</strong> (1) funding long assets short-term creates <em>both</em> rate-mismatch "
                "and rollover liquidity risk; (2) longer funding &amp; liquidity buffers cost more.</li>"
                "<li><strong>MGRM (1993, hedging + liquidity):</strong> sold 5–10 yr fixed oil contracts hedged with 1-month "
                "stack-and-roll futures. Oil fell into <strong>contango</strong> -> USD 1.3B daily MTM margin calls while "
                "forward gains stayed unrealized -> parent unwound over ~10 days (adding trading liquidity loss). Watch "
                "<em>accounting mismatch</em>, <em>unwind liquidity</em>, and <em>tax differences</em>.</li>"
                "</ul>"
            ),
        },
        {
            "title": "module 9.2: model risk & rogue trading disasters",
            "html": (
                "<ul>"
                "<li><strong>5 sources of model risk:</strong> wrong model, misspecified model, incomplete data, wrong "
                "estimators, flawed assumptions.</li>"
                "<li><strong>Victor Niederhoffer (1997, model risk):</strong> sold massive deep-OTM S&amp;P puts assuming "
                "&lt;5% daily drops. Oct 1997 Asian-crisis spillover hit <strong>-7% in one day</strong> -> USD 50M margin "
                "call eliminated all fund equity.</li>"
                "<li><strong>LTCM (1998, model -> liquidity):</strong> USD 4.8B equity, USD 125B assets (25:1 leverage), "
                "&gt;USD 1T notional (waived initial margins). Aug 1998 Russian default triggered a flight to quality -> equity "
                "fell &gt;40% (USD 2B) in 1 month; 10-day VaR USD 320M vs. &gt;USD 1B loss -> USD 3.5B Fed-brokered rescue. "
                "<em>5 lessons:</em> crisis correlations spike, hold liquidity, stress test beyond VaR, disclose strategies, "
                "never waive initial margin.</li>"
                "<li><strong>JPMorgan London Whale (2012, model/limits):</strong> CIO piled offsetting credit derivatives "
                "instead of trimming risk; cherry-picked marks, ignored <strong>330 VaR breaches</strong>, and tweaked VaR "
                "model to cut reported VaR in half -> <strong>USD 6.2B loss</strong>.</li>"
                "<li><strong>Barings Bank (1995, rogue trading):</strong> Nick Leeson ran <em>both</em> front-office trading "
                "and back-office settlement in Singapore; hid ~GBP 200M in 1994 losses (GBP 827M total collapse loss by Feb 1995) while reporting fake profits -> 200-yr-old bank "
                "sold to ING for <strong>GBP 1</strong>. <em>Lesson:</em> strict front/back separation &amp; skepticism of "
                "eerily steady profits.</li>"
                "</ul>"
            ),
        },
        {
            "title": "module 9.3: engineering, reputation, governance & cyber disasters",
            "html": (
                "<ul>"
                "<li><strong>Bankers Trust &amp; P&amp;G (1994, engineering):</strong> 20:1 leveraged swaps betting rates "
                "would fall. A +250 bps Fed hike generated severe losses -> P&amp;G won USD 78M judgment; BT later sold to Deutsche Bank.</li>"
                "<li><strong>Orange County (1994, engineering):</strong> Robert Citron leveraged USD 7.7B with USD 12.9B "
                "repos into <strong>inverse floaters</strong>; a +250 bps Fed hike reduced coupons sharply &amp; halted repo rollovers -> "
                "~USD 1.6B–1.7B loss and bankruptcy. <em>Lesson:</em> never invest in instruments you do not understand.</li>"
                "<li><strong>Sachsen Landesbank (2007–2009):</strong> off-balance-sheet Dublin vehicle bought US subprime "
                "debt -> forced sale.</li>"
                "<li><strong>Volkswagen (2015, reputation):</strong> EPA exposed emissions defeat software in <strong>10M+ "
                "cars</strong> -> stock dropped ~1/3, billions in fines, lasting brand hit across customers/regulators/investors.</li>"
                "<li><strong>Enron (Dec 2001, governance):</strong> 5 failures: agency risk, dual CEO/Chair + conflicted CFO "
                "side fund, fraudulent off-balance-sheet SPVs, aggressive MTM revenue booking, and Arthur Andersen audit "
                "collapse -> led to <strong>SOX (2002)</strong> &amp; PCAOB.</li>"
                "<li><strong>SWIFT / Bangladesh Bank (Feb 2016, cyber):</strong> stolen credentials + malware hid alerts "
                "on a USD 1B heist; typo (\"fandations\") halted most transfers, limiting theft to <strong>USD 81M</strong>.</li>"
                "</ul>"
            ),
        },
        {
            "title": "reading 9 key concepts & exam traps",
            "html": (
                "<ul>"
                "<li><strong>same root failure: MGRM &amp; LTCM:</strong> both ran out of <em>short-term liquidity</em> "
                "before their longer-term economic thesis could pay off.</li>"
                "<li><strong>daily MTM trap:</strong> futures settle cash daily; forwards settle at delivery, creating "
                "severe interim cash-flow gaps.</li>"
                "<li><strong>1994 Fed +250 bps victims:</strong> both Bankers Trust/P&amp;G and Orange County suffered severe losses "
                "from leveraged rate bets.</li>"
                "<li><strong>Barings one-line rule:</strong> never let one person control both front-office trading and "
                "back-office reconciliation.</li>"
                "</ul>"
            ),
        },
    ],
    "FRM-10": [
        {
            "title": "module 10.1: buildup, subprime, roles & central bank rescue",
            "html": (
                "<ul>"
                "<li><strong>pre-crisis buildup:</strong> long low US rates fueled cheap borrowing and housing surges; "
                "OTD securitization pushed credit off balance sheets and loosened underwriting while banks funded long illiquid "
                "assets with short-term debt.</li>"
                "<li><strong>subprime loan triggers:</strong> <em>30-yr 2-28 ARMs</em> (2-yr teaser reset), 100% LTV, "
                "interest-only, <em>NINJA</em> (no income/job/assets), and <em>liar loans</em> (unverified income). Falling "
                "home prices caused negative equity, defaults, and foreclosures.</li>"
                "<li><strong>CDO waterfall &amp; opacity:</strong> OTD moved mortgages into off-balance-sheet SIVs/CDOs "
                "(senior paid first / loses last; equity loses first). <em>CDO-squared</em> stacked junior tranches, "
                "destroying valuation clarity.</li>"
                "<li><strong>who did what (role comparison):</strong> <em>banks</em> pushed OTD, lax standards &amp; SIV "
                "backstop lines; <em>brokers/lenders</em> prioritized volume over quality (directing higher-cost loans to prime buyers); "
                "<em>rating agencies</em> assigned AAA ratings to CDO tranches using prime historical data under an <em>issuer-pays conflict</em>.</li>"
                "<li><strong>wholesale funding freeze &amp; key stress numbers:</strong> SIVs used <strong>ABCP</strong> "
                "and <strong>repos</strong> (haircut = e.g., lending USD 90 on USD 100 collateral = 10% haircut). Summer 2007 "
                "freeze caused MMF runs and fire sales. Sept 2008 peak: <strong>repo haircuts jumped ~0% -> ~45%</strong>; "
                "<strong>LIBOR-OIS spread spiked ~0% -> &gt;3.6%</strong>.</li>"
                "<li><strong>Sept 2008 peak &amp; rescue programs:</strong> Lehman failed; Fannie/Freddie &amp; AIG bailed "
                "out. Central banks cut rates, opened discount window to investment banks, and launched <strong>TAF</strong> "
                "(depository banks), <strong>PDCF</strong> (primary dealer repos), and <strong>TARP</strong> (Oct 2008, "
                "toxic asset relief).</li>"
                "</ul>"
            ),
        },
        {
            "title": "reading 10 key concepts & exam traps",
            "html": (
                "<ul>"
                "<li><strong>solvency vs. funding lesson:</strong> even well-capitalized banks fail fast if overly "
                "reliant on overnight wholesale repo/ABCP funding.</li>"
                "<li><strong>crisis numbers to memorize:</strong> repo haircuts <strong>~0% -> ~45%</strong>; "
                "LIBOR-OIS spread <strong>~0% -> &gt;3.6%</strong>.</li>"
                "<li><strong>agency conflicts:</strong> brokers paid for <em>volume</em>; rating agencies paid by "
                "<em>issuers</em>.</li>"
                "<li><strong>federal rescue facilities:</strong> TAF = banks; PDCF = primary dealers (repos); TARP = toxic "
                "assets (Oct 2008).</li>"
                "</ul>"
            ),
        },
    ],
    "FRM-11": [
        {
            "title": "module 11.1: garp code of conduct & sanctions",
            "html": (
                "<ul>"
                "<li><strong>scope:</strong> applies to all GARP Members (including FRM candidates). Organized into "
                "<em>Principles (Sections 1–3)</em> and <em>Professional Standards (Sections 4–5)</em>.</li>"
                "<li><strong>1. professional integrity &amp; ethical conduct (1.1–1.7):</strong> act honestly/ethically; "
                "keep independent judgment and refuse gifts impairing objectivity; guard against improper/illegal use; "
                "never misrepresent work; protect trust in the profession; protect GARP/FRM exam integrity; respect local "
                "customs: when overlapping standards differ, <strong>apply the highest standard</strong>.</li>"
                "<li><strong>2. conflict of interest (2.1–2.2):</strong> act fairly and <strong>fully disclose</strong> "
                "actual/potential conflicts or anything impairing objectivity to all affected parties.</li>"
                "<li><strong>3. confidentiality (3.1–3.2):</strong> never misuse confidential info; keep employer/client "
                "work confidential unless prior consent is given.</li>"
                "<li><strong>4. fundamental responsibilities (4.1–4.5):</strong> obey laws &amp; the Code; "
                "<strong>ethical duties cannot be outsourced or delegated</strong>; tailor suitable advice to client needs; "
                "never overstate certainty/accuracy; clearly disclose limits of personal knowledge/expertise.</li>"
                "<li><strong>5. best practices (5.1–5.4):</strong> work diligently and independently; stay current and "
                "<strong>disclose any departure</strong> from accepted practices; stick to factual data; clearly separate "
                "<strong>fact from opinion</strong>.</li>"
                "<li><strong>law conflict &amp; sanctions (LO 11.b):</strong> if the Code conflicts with binding "
                "<strong>local laws/regulations, local law takes precedence</strong>. Violations (after formal investigation) "
                "bring temporary suspension or permanent removal from GARP membership and potential FRM revocation.</li>"
                "</ul>"
            ),
        },
    ],
}
