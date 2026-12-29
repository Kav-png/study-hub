/* Domain calculations: concept hubs, Ebbinghaus decay, readiness, study queue, and knowledge graph */

import { state } from "./state.js";
import { lucide } from "./icons.js";
import { escapeHtml, scoreClass } from "./components/ui.js";

export function getConceptHubs() {
  return state.subject?.concept_hubs || [];
}

export function getRootNodeId() {
  return `root-${state.slug || "hub"}`;
}

export function getConceptsForItem(title, text) {
  const hay = `${title} ${text}`.toLowerCase();
  return getConceptHubs().filter((c) => (c.keywords || []).some((kw) => hay.includes(kw)));
}

export function computeDecay(baseScore, lastRecalledAt, stabilityDays = 4.0) {
  if (typeof baseScore !== "number" || Number.isNaN(baseScore)) {
    return { effective: null, base: null, decay: 0, daysSince: 0, stability: stabilityDays, state: "unscored" };
  }
  const base = Math.max(0, Math.min(100, Math.round(baseScore)));
  const stab = Math.max(1.5, Math.min(60, Number(stabilityDays || 4.0)));
  let days = 0;
  if (lastRecalledAt) {
    const t = Date.parse(lastRecalledAt);
    if (!Number.isNaN(t)) days = Math.max(0, (Date.now() - t) / 86400000);
  }
  let effective = base;
  if (days > 1.0) {
    const floor = base * 0.25;
    const retention = Math.exp(-(days - 1.0) / stab);
    effective = Math.max(0, Math.min(100, Math.round(floor + (base - floor) * retention)));
  }
  const decay = Math.max(0, base - effective);
  const st = decay === 0 && days <= 1.5 ? "fresh" : decay <= 10 ? "good" : decay <= 22 ? "fading" : "due";
  return { effective, base, decay, daysSince: days, stability: Math.round(stab * 10) / 10, state: st };
}

export function getAssessmentDecay(itemId) {
  const a = state.progress?.assessments?.[itemId];
  if (!a || typeof a.score !== "number") return computeDecay(null, null, 4.0);
  return computeDecay(a.score, a.last_recalled_at || a.updated_at, a.stability_days || 4.0);
}

export function computeBulletRetention(pt) {
  const status = String(pt?.status || "untested");
  if (status === "correct") {
    const dec = computeDecay(100, pt.last_recalled_at || pt.last_tested_at, pt.stability_days || 4.0);
    return { ...dec, tested: true };
  }
  if (status === "incorrect") {
    let days = 0;
    const rawTs = pt.last_tested_at || pt.last_recalled_at;
    if (rawTs) {
      const t = Date.parse(rawTs);
      if (!Number.isNaN(t)) days = Math.max(0, (Date.now() - t) / 86400000);
    }
    const stab = Math.round(Math.max(1.5, Math.min(60, Number(pt.stability_days || 2.5))) * 10) / 10;
    return { tested: true, effective: 0, base: 0, decay: 0, daysSince: days, stability: stab, state: "incorrect" };
  }
  return { tested: false, effective: 0, base: 0, decay: 0, daysSince: 0, stability: 4.0, state: "untested" };
}

export function computeChecklistStats(points = []) {
  const list = Array.isArray(points) ? points : [];
  const total = list.length;
  if (!total) {
    return {
      total: 0, coveredCount: 0, coveredPct: 0,
      correctCount: 0, incorrectCount: 0, untestedCount: 0,
      decayedCount: 0, freshCount: 0,
      effective: null, base: null, decay: 0, daysSince: 0, stability: 4.0, state: "unscored",
    };
  }
  const rets = list.map((pt) => computeBulletRetention(pt));
  const correctCount = list.filter((pt) => pt.status === "correct").length;
  const incorrectCount = list.filter((pt) => pt.status === "incorrect").length;
  const untestedCount = total - correctCount - incorrectCount;
  const coveredCount = correctCount + incorrectCount;
  const coveredPct = Math.round((coveredCount * 100) / total);
  const decayedCount = list.filter((pt, i) => pt.status === "correct" && rets[i].decay >= 5).length;
  const freshCount = correctCount - decayedCount;

  if (coveredCount === 0) {
    return {
      total, coveredCount: 0, coveredPct: 0,
      correctCount: 0, incorrectCount: 0, untestedCount,
      decayedCount: 0, freshCount: 0,
      effective: null, base: null, decay: 0, daysSince: 0, stability: 4.0, state: "unscored",
    };
  }

  const effective = Math.max(0, Math.min(100, Math.round(rets.reduce((s, r) => s + (r.effective || 0), 0) / total)));
  const base = Math.max(0, Math.min(100, Math.round((correctCount * 100) / total)));
  const decay = Math.max(0, base - effective);
  const testedDays = rets.filter((r) => r.tested).map((r) => r.daysSince);
  const daysSince = testedDays.length ? Math.min(...testedDays) : 0;
  const correctStabs = list.map((pt, i) => (pt.status === "correct" ? rets[i].stability : null)).filter((v) => v !== null);
  const stability = correctStabs.length
    ? Math.round((correctStabs.reduce((a, b) => a + b, 0) / correctStabs.length) * 10) / 10
    : 4.0;
  const st = decay === 0 && daysSince <= 1.5 ? "fresh" : decay <= 10 ? "good" : decay <= 22 ? "fading" : "due";
  return {
    total, coveredCount, coveredPct,
    correctCount, incorrectCount, untestedCount,
    decayedCount, freshCount,
    effective, base, decay, daysSince, stability, state: st,
  };
}

export function getUnitChecklistStats(unitId) {
  const pts = state.progress?.unit_checklists?.[unitId]?.points || [];
  return computeChecklistStats(pts);
}

const NON_CONTENT_UNIT_TITLES = new Set(["introduction", "summary"]);

export function isEligibleContentUnit(u) {
  if (!u || u.is_quiz || u.is_exercise) return false;
  return !NON_CONTENT_UNIT_TITLES.has(String(u.title || "").trim().toLowerCase());
}

export function getModuleChecklistData(mod) {
  if (!mod) return { points: [], stats: computeChecklistStats([]), unitsBuilt: 0, eligibleUnits: 0 };
  const checklists = state.progress?.unit_checklists || {};
  const eligible = (mod.units || []).filter(isEligibleContentUnit);
  let unitsBuilt = 0;
  const points = [];
  for (const u of eligible) {
    const cl = checklists[u.id];
    const pts = cl?.points || [];
    if (pts.length) {
      unitsBuilt += 1;
      for (const pt of pts) {
        points.push({
          ...pt,
          unit_id: u.id,
          unit_index: u.index,
          unit_title: u.title,
          retention: computeBulletRetention(pt),
        });
      }
    }
  }
  return {
    points,
    stats: computeChecklistStats(points),
    unitsBuilt,
    eligibleUnits: eligible.length,
  };
}

export function getUnitDecay(unitId) {
  const clStats = getUnitChecklistStats(unitId);
  if (typeof clStats.effective === "number") return clStats;
  const uq = state.progress?.unit_quizzes?.[unitId];
  if (!uq || typeof uq.latest_score !== "number") return computeDecay(null, null, 4.0);
  return computeDecay(uq.latest_score, uq.last_recalled_at || uq.updated_at, uq.stability_days || 4.0);
}

export function getItemDecay(itemId) {
  const endDec = getAssessmentDecay(itemId);
  const mod = state.curriculum?.modules?.find((m) => m.id === itemId);
  if (!mod || !Array.isArray(mod.units) || !mod.units.length) return endDec;

  const eligibleUnits = mod.units.filter(isEligibleContentUnit);
  const clData = getModuleChecklistData(mod);
  const clStats = clData.stats;
  const hasChecklistScore = typeof clStats.effective === "number";

  const scoredUnitDecs = mod.units.map((u) => getUnitDecay(u.id)).filter((d) => typeof d.effective === "number");
  const hasUnits = hasChecklistScore || scoredUnitDecs.length > 0;
  const hasEnd = typeof endDec.effective === "number";
  if (!hasUnits && !hasEnd) return endDec;

  const unitsEffAvg = hasChecklistScore
    ? clStats.effective
    : hasUnits
    ? scoredUnitDecs.reduce((s, d) => s + d.effective, 0) / scoredUnitDecs.length
    : null;
  const unitsBaseAvg = hasChecklistScore
    ? clStats.base
    : hasUnits
    ? scoredUnitDecs.reduce((s, d) => s + d.base, 0) / scoredUnitDecs.length
    : null;
  const unitsMinDays = hasChecklistScore
    ? clStats.daysSince
    : hasUnits
    ? Math.min(...scoredUnitDecs.map((d) => d.daysSince))
    : 0;
  const unitsAvgStab = hasChecklistScore
    ? clStats.stability
    : hasUnits
    ? scoredUnitDecs.reduce((s, d) => s + d.stability, 0) / scoredUnitDecs.length
    : 4.0;

  let effective, base, daysSince, stability;
  if (hasUnits && hasEnd) {
    effective = Math.round(0.5 * unitsEffAvg + 0.5 * endDec.effective);
    base = Math.round(0.5 * unitsBaseAvg + 0.5 * endDec.base);
    daysSince = Math.min(endDec.daysSince, unitsMinDays);
    stability = Math.round(((endDec.stability + unitsAvgStab) / 2) * 10) / 10;
  } else if (hasUnits) {
    effective = Math.round(unitsEffAvg);
    base = Math.round(unitsBaseAvg);
    daysSince = unitsMinDays;
    stability = Math.round(unitsAvgStab * 10) / 10;
  } else {
    effective = endDec.effective;
    base = endDec.base;
    daysSince = endDec.daysSince;
    stability = endDec.stability;
  }

  const decay = Math.max(0, base - effective);
  const st = decay === 0 && daysSince <= 1.5 ? "fresh" : decay <= 10 ? "good" : decay <= 22 ? "fading" : "due";
  return {
    effective,
    base,
    decay,
    daysSince,
    stability,
    state: st,
    breakdown: {
      units: hasUnits ? Math.round(unitsEffAvg) : null,
      unitsScored: scoredUnitDecs.length,
      unitsTotal: Math.max(eligibleUnits.length, scoredUnitDecs.length),
      checklistCoveredPct: clStats.total ? clStats.coveredPct : null,
      checklistCovered: clStats.coveredCount,
      checklistTotal: clStats.total,
      endTest: hasEnd ? endDec.effective : null,
      combined: hasUnits && hasEnd,
    },
  };
}

export function formatDaysAgo(days) {
  if (days < 0.04) return "just now";
  if (days < 1) return `${Math.max(1, Math.round(days * 24))}h ago`;
  return `${Math.floor(days)}d ago`;
}

export function decayPillHtml(dec) {
  if (dec.effective === null) return `<span class="score-pill score-none">—</span>`;
  const bd = dec.breakdown;
  const bdTip = bd
    ? bd.combined
      ? `50/50 · units avg ${bd.units} (${bd.unitsScored}/${bd.unitsTotal}) + end test ${bd.endTest} · `
      : bd.units !== null
      ? `provisional · units avg ${bd.units} (${bd.unitsScored}/${bd.unitsTotal}), end test pending · `
      : `provisional · end test ${bd.endTest}, unit quizzes pending · `
    : "";
  const tip =
    dec.decay > 0
      ? `${bdTip}decayed from ${dec.base} (-${dec.decay}) · last recalled ${formatDaysAgo(dec.daysSince)} · stability ${dec.stability}d`
      : `${bdTip}fresh (${dec.effective}/100) · last recalled ${formatDaysAgo(dec.daysSince)} · stability ${dec.stability}d`;
  return `<span class="score-pill ${scoreClass(dec.effective)}" title="${escapeHtml(tip)}">${dec.effective}${dec.decay >= 5 ? "↓" : ""}</span>`;
}

export function scoreBreakdownBadgeHtml(dec) {
  const bd = dec?.breakdown;
  if (!bd) return "";
  const uTxt =
    bd.checklistTotal > 0 && bd.units !== null
      ? `checklist ${bd.units} (${bd.checklistCoveredPct}% cov)`
      : bd.units !== null
      ? `units ${bd.units}`
      : "units —";
  const eTxt = bd.endTest !== null ? `end test ${bd.endTest}` : "end test —";
  const prefix = bd.combined ? "50/50" : "provisional";
  return `<span class="score-breakdown-tag" title="module score is 50% checklist/units avg + 50% end-of-module test">${prefix} · ${uTxt} · ${eTxt}</span>`;
}

export function decayStatusBadgeHtml(dec) {
  if (dec.effective === null) return "";
  if (dec.decay > 0) {
    const cls = dec.state === "due" ? "state-due" : "state-fading";
    return `<span class="decay-tag ${cls}" title="memory stability: ${dec.stability} days">${lucide("clock", 11)} -${dec.decay} from ${dec.base} · ${formatDaysAgo(dec.daysSince)}</span>`;
  }
  return `<span class="decay-tag state-fresh" title="memory stability: ${dec.stability} days">${lucide("check-circle-2", 11)} fresh · ${formatDaysAgo(dec.daysSince)} · ${dec.stability}d stability</span>`;
}

export function computeReadiness() {
  const { domains, objectives, modules } = state.curriculum;
  const assessments = state.progress.assessments || {};
  const readUnits = state.progress.read_units || {};
  const checkedSkills = state.progress.checked_skills || {};

  const objById = Object.fromEntries(objectives.map((o) => [o.id, o]));
  const modById = Object.fromEntries(modules.map((m) => [m.id, m]));

  let weightedSum = 0;
  let scoredWeight = 0;

  const domainStats = domains.map((d) => {
    const dObjs = d.objective_ids.map((id) => objById[id]).filter(Boolean);
    const dMods = d.module_ids.map((id) => modById[id]).filter(Boolean);

    const objScores = dObjs.map((o) => getItemDecay(o.id).effective).filter((s) => typeof s === "number");
    const modScores = dMods.map((m) => getItemDecay(m.id).effective).filter((s) => typeof s === "number");
    const allScores = [...objScores, ...modScores];

    let domainScore = null;
    if (objScores.length && modScores.length) {
      const avgObj = objScores.reduce((a, b) => a + b, 0) / objScores.length;
      const avgMod = modScores.reduce((a, b) => a + b, 0) / modScores.length;
      domainScore = Math.round(avgObj * 0.65 + avgMod * 0.35);
    } else if (allScores.length) {
      domainScore = Math.round(allScores.reduce((a, b) => a + b, 0) / allScores.length);
    }

    if (domainScore !== null) {
      weightedSum += domainScore * (d.weight / 100);
      scoredWeight += d.weight / 100;
    }

    const totalUnits = dMods.reduce((sum, m) => sum + m.units.length, 0);
    const unitsDone = dMods.reduce((sum, m) => sum + m.units.filter((u) => readUnits[u.id]).length, 0);

    return {
      ...d,
      objectives: dObjs,
      modules: dMods,
      score: domainScore,
      scoredCount: allScores.length,
      totalItems: dObjs.length + dMods.length,
      totalUnits,
      unitsDone,
    };
  });

  const overallWeighted = Math.round(weightedSum);
  const attemptedAvg = scoredWeight > 0 ? Math.round(weightedSum / scoredWeight) : null;
  const totalUnits = modules.reduce((s, m) => s + m.units.length, 0);
  const unitsRead = Object.keys(readUnits).length;
  const totalSkills = objectives.reduce((s, o) => s + o.skills.length, 0);
  const skillsChecked = Object.keys(checkedSkills).length;
  const totalCheckpoints = objectives.length + modules.length;
  const scoredCheckpoints = [...objectives, ...modules].filter((x) => typeof getItemDecay(x.id).effective === "number").length;

  return {
    overallWeighted,
    attemptedAvg,
    domainStats,
    totalUnits,
    unitsRead,
    totalSkills,
    skillsChecked,
    totalCheckpoints,
    scoredCheckpoints,
  };
}

export function findNextStudyTarget() {
  const { modules, objectives } = state.curriculum;
  const readUnits = state.progress.read_units || {};

  let inProgressCandidate = null;
  let firstUnreadCandidate = null;

  for (const mod of modules) {
    const readCount = mod.units.filter((u) => readUnits[u.id]).length;
    const nextUnit = mod.units.find((u) => !readUnits[u.id]);
    if (nextUnit) {
      const entry = {
        kind: "unit",
        mod,
        unit: nextUnit,
        readCount,
        totalUnits: mod.units.length,
        href: `#module/${mod.id}/${nextUnit.id}`,
        cta: readCount > 0 ? "continue unit" : "start unit",
      };
      if (!firstUnreadCandidate) firstUnreadCandidate = entry;
      if (readCount > 0 && readCount < mod.units.length && !inProgressCandidate) {
        inProgressCandidate = entry;
      }
    }
  }

  if (inProgressCandidate) return inProgressCandidate;
  if (firstUnreadCandidate) return firstUnreadCandidate;

  const candidates = [
    ...objectives.map((o) => ({
      kind: "objective",
      title: o.title,
      sub: `${o.domain_title} · ${o.domain_weight_label}`,
      href: `#objective/${o.id}/assessment-studio`,
      score: getItemDecay(o.id).effective,
      cta: "practice objective",
    })),
    ...modules.map((m) => ({
      kind: "module",
      title: `${String(m.index).padStart(2, "0")}. ${m.title}`,
      sub: m.learning_path_title,
      href: `#module/${m.id}/assessment-studio`,
      score: getItemDecay(m.id).effective,
      cta: "practice module",
    })),
  ].sort((a, b) => (a.score ?? -1) - (b.score ?? -1));

  return candidates[0] || null;
}

export function buildGraphModel() {
  const { domains, objectives, modules } = state.curriculum;
  const customLinks = state.progress.custom_links || [];
  const readiness = computeReadiness();
  const domainStatById = Object.fromEntries(readiness.domainStats.map((d) => [d.id, d]));

  const nodes = [];
  const edges = [];
  const edgeSet = new Set();

  function addEdge(source, target, kind, label = "", customId = null) {
    if (source === target) return;
    const key = kind === "custom" ? `custom:${customId}` : [source, target].sort().join("--");
    if (edgeSet.has(key)) return;
    edgeSet.add(key);
    edges.push({ source, target, kind, label, customId });
  }

  const rootId = getRootNodeId();
  nodes.push({
    id: rootId,
    type: "domain",
    label: state.subject?.short_name || state.slug || "workspace",
    sub: state.subject?.subtitle || "study hub",
    radius: 14,
    score: readiness.overallWeighted,
    href: "#dashboard",
  });

  for (const d of domains) {
    nodes.push({
      id: d.id,
      type: "domain",
      label: `${d.code}: ${d.title}`,
      shortLabel: `${d.code} (${d.weight_label})`,
      sub: `domain · ${d.weight_label}`,
      radius: 11,
      score: domainStatById[d.id]?.score ?? null,
      href: "#skills",
    });
    addEdge(rootId, d.id, "hierarchy");
  }

  for (const o of objectives) {
    const oDec = getItemDecay(o.id);
    nodes.push({
      id: o.id,
      type: "objective",
      label: o.title,
      shortLabel: o.title.length > 32 ? o.title.slice(0, 30) + "…" : o.title,
      sub: `objective · ${o.domain_weight_label} · ${o.skills.length} skills${oDec.decay > 0 ? ` · decayed -${oDec.decay}` : ""}`,
      radius: 8.5,
      score: oDec.effective,
      href: `#objective/${o.id}`,
    });
    addEdge(o.domain_id, o.id, "hierarchy");
    for (const lm of o.linked_modules || []) addEdge(o.id, lm.id, "crosslink");
  }

  for (const m of modules) {
    const mDec = getItemDecay(m.id);
    nodes.push({
      id: m.id,
      type: "module",
      label: `${String(m.index).padStart(2, "0")}. ${m.title}`,
      shortLabel: `${String(m.index).padStart(2, "0")}. ${m.title.length > 26 ? m.title.slice(0, 24) + "…" : m.title}`,
      sub: `module · ${m.unit_count} units · ${m.image_count} diagrams${mDec.decay > 0 ? ` · decayed -${mDec.decay}` : ""}`,
      radius: 7.5,
      score: mDec.effective,
      href: `#module/${m.id}`,
    });
    addEdge(m.domain_id, m.id, "hierarchy");
  }

  for (const c of getConceptHubs()) {
    nodes.push({
      id: c.id,
      type: "concept",
      label: `#${c.label}`,
      shortLabel: `#${c.label}`,
      sub: "shared concept hub",
      radius: 9,
      score: null,
      href: null,
    });
    for (const o of objectives) {
      const hay = `${o.title} ${o.skills.join(" ")}`.toLowerCase();
      if (c.keywords.some((kw) => hay.includes(kw))) addEdge(c.id, o.id, "concept");
    }
    for (const m of modules) {
      const hay = `${m.title} ${m.units.map((u) => u.title).join(" ")}`.toLowerCase();
      if (c.keywords.some((kw) => hay.includes(kw))) addEdge(c.id, m.id, "concept");
    }
  }

  const nodeIds = new Set(nodes.map((n) => n.id));
  for (const l of customLinks) {
    if (nodeIds.has(l.source) && nodeIds.has(l.target)) {
      addEdge(l.source, l.target, "custom", l.label || "", l.id);
    }
  }

  return { nodes, edges };
}

export function getTopicRecapDecay(moduleId) {
  const entry = state.progress?.recap_scores?.[moduleId];
  if (!entry || typeof entry.score !== "number") {
    return {
      ...computeDecay(null, null, 4.0),
      attempts: 0,
      questionsTotal: 0,
      correctTotal: 0,
      lastRoundScore: null,
      missedBulletsCount: 0,
      lastRecalledAt: null,
    };
  }
  const dec = computeDecay(entry.score, entry.last_recalled_at, entry.stability_days || 4.0);
  const seen = Array.isArray(entry.bullets_seen) ? entry.bullets_seen : [];
  const missedCount = seen.filter((x) => x && x.correct === false).length;
  return {
    ...dec,
    attempts: Number(entry.attempts || 0),
    questionsTotal: Number(entry.questions_total || 0),
    correctTotal: Number(entry.correct_total || 0),
    lastRoundScore: typeof entry.last_round_score === "number" ? entry.last_round_score : null,
    missedBulletsCount: missedCount,
    lastRecalledAt: entry.last_recalled_at || null,
  };
}

export function getRecapSummary() {
  const modules = state.curriculum?.modules || [];
  let sumEff = 0;
  let recappedCount = 0;
  let dueCount = 0;
  let fadingCount = 0;
  let freshCount = 0;
  let totalQuestions = 0;

  for (const m of modules) {
    const r = getTopicRecapDecay(m.id);
    totalQuestions += r.questionsTotal;
    if (r.effective !== null) {
      recappedCount += 1;
      sumEff += r.effective;
      if (r.state === "due" || r.effective < 60) dueCount += 1;
      else if (r.state === "fading" || r.effective < 80) fadingCount += 1;
      else freshCount += 1;
    }
  }
  return {
    avgEffective: recappedCount ? Math.round(sumEff / recappedCount) : null,
    recappedCount,
    dueCount,
    fadingCount,
    freshCount,
    totalTopics: modules.length,
    totalQuestions,
  };
}
