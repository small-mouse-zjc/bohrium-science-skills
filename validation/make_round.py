#!/usr/bin/env python3
"""Build validation plans from real papers and run skill vs baseline.

The plans are intentionally *draft-grade*: they take entities and quotes from
the actual PDFs, but they are not hand-polished answers. That is the point of
the comparison — the skill has to turn a fast draft into a verifiable artefact,
while the baseline emits a one-shot picture with no provenance or QC.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "shared"))

PAPERS = ROOT / "validation" / "papers"
OUT = ROOT / "validation" / "runs"

# Concepts and relations are transcribed from each paper's abstract (page 1).
# `inferred` marks a direction the abstract implies but does not state.
PROFILES = {
    "EGFR_signaling_pathway": {
        "title": "Index analysis of the EGFR signalling cascade",
        "concepts": [
            ("Large-scale kinetic model", "large-scale kinetic models are used to study the dynamic response"),
            ("Index analysis", "We introduce the concept of index analysis"),
            ("EGFR cascade", "application to a large-scale kinetic model of the EGFR signalling cascade"),
            ("State classification", "identifies key molecular species ... characterises dynamic properties of states"),
        ],
        "relations": [
            ("EGF", "EGFR", "bind", "EGFR signalling cascade", True),
            ("EGFR", "Ras", "activate", "Ras recycling during signal onset", False),
            ("Ras", "ERK", "activate", "EGFR signalling cascade", True),
            ("Phosphatase3", "EGFR", "inhibit", "peculiar role of Phosphatase3 during signal activation", False),
        ],
        "route": ["Design", "Fabrication", "Measurement", "Analysis"],
        "apparatus": [
            ("Kinetic model", "large-scale kinetic model"),
            ("Index computation", "different time- and state-dependent quantities"),
            ("State classification", "characterises dynamic properties of states"),
            ("Scenario analysis", "scenario-specific parameter values"),
        ],
        "beats": {
            "problem": ("Large kinetic models obscure the species that control a response",
                        "large number of molecular species and the complexity of the interactions"),
            "method": ("Index analysis identifies key species for an input-response pair",
                       "different time- and state-dependent quantities (indices)"),
            "result": ("Distinct signal-transduction phases and a special role for Phosphatase3",
                       "identified different phases of signal transduction"),
            "conclusion": ("Indices make large signalling models interpretable",
                           "identifies key molecular species for a given input-response relationship"),
        },
    },
    "synaptic_plasticity_hippocampus": {
        "title": "Metabolic constraints on synaptic learning and memory",
        "concepts": [
            ("Dendritic spines", "Dendritic spines, the carriers of long-term memory"),
            ("Energy budget", "the major consumers of brain metabolic energy"),
            ("Cascade model", "a class of cascade models of synaptic plasticity"),
            ("Memory persistence", "longer memories generally require proportionally more energy"),
        ],
        "relations": [
            ("Glutamate", "Receptor", "bind", "fast excitatory synaptic transmission", True),
            ("Receptor", "Ca2+", "transport", "synaptic plasticity", True),
            ("Ca2+", "Kinase", "activate", "protein phosphorylation", False),
            ("Kinase", "Spine growth", "activate", "synaptic plasticity", True),
            ("ATP", "Kinase", "modify", "ATP-driven molecular transitions", False),
        ],
        "route": ["Design", "Fabrication", "Measurement", "Analysis"],
        "apparatus": [
            ("Dendritic spine", "Dendritic spines"),
            ("Synaptic input", "fast excitatory synaptic transmission"),
            ("Phosphorylation", "protein phosphorylation"),
            ("Energy accounting", "energy cost of synaptic plasticity"),
        ],
        "beats": {
            "problem": ("Spines consume a large share of brain energy; how much goes to plasticity?",
                        "the major consumers of brain metabolic energy"),
            "method": ("Estimate ATP cost from neurophysiological and proteomic data",
                       "estimated here based on neurophysiological and proteomic data"),
            "result": ("Plasticity costs 4.0–11.2% of fast transmission energy",
                       "typically 4.0 − 11.2%"),
            "conclusion": ("Longer memories cost proportionally more energy",
                           "longer memories generally require proportionally more energy"),
        },
    },
    "CAR_T_cell_exhaustion": {
        "title": "Nonlinear dynamics of CAR-T cell therapy",
        "concepts": [
            ("CAR-T therapy", "Chimeric antigen receptor T-cell (CAR-T) therapy"),
            ("Short-term response", "short-term phase, ranging from weeks to months"),
            ("Long-term dynamics", "long-term phase, ranging from months to years"),
            ("Stability analysis", "comprehensive stability and bifurcation analysis"),
            ("Failure mechanisms", "insufficient CAR-T cell proliferation and increased tumor immunosuppression"),
        ],
        "relations": [
            ("Tumor antigen", "CAR", "bind", "Chimeric antigen receptor T-cell", True),
            ("CAR", "T-cell activation", "activate", "CAR-T therapy", True),
            ("T-cell activation", "Proliferation", "activate", "insufficient CAR-T cell proliferation", False),
            ("Tumor immunosuppression", "Proliferation", "inhibit", "increased tumor immunosuppression", False),
        ],
        "route": ["Design", "Fabrication", "Measurement", "Analysis"],
        "apparatus": [
            ("Patient T cells", "CAR-T cell therapy"),
            ("CAR engineering", "Chimeric antigen receptor"),
            ("Expansion", "CAR-T cell proliferation"),
            ("Tumor challenge", "tumor immunosuppression"),
            ("Outcome analysis", "stability and bifurcation analysis"),
        ],
        "beats": {
            "problem": ("Long-term CAR-T outcomes remain poorly understood",
                        "mechanisms underlying the outcomes of the long-term response"),
            "method": ("Stability and bifurcation analysis of a validated model",
                       "comprehensive stability and bifurcation analysis"),
            "result": ("Failure arises from weak proliferation plus immunosuppression",
                       "insufficient CAR-T cell proliferation and increased tumor immunosuppression"),
            "conclusion": ("Nonlinear dynamics maps remission, relapse and progression",
                           "identify Hopf and Bogdanov-Takens"),
        },
    },
    "perovskite_solar_cell_stability": {
        "title": "Dynamic electrical behaviour of halide perovskite solar cells",
        "concepts": [
            ("Perovskite cell", "perovskite based solar cells"),
            ("Dynamic electrical model", "A dynamic electrical model is introduced"),
            ("J–V hysteresis", "hysteretic effects in the J-V characteristics"),
            ("Scan-rate dependence", "hysteresis amplitude is maximum at intermediate scan rates"),
        ],
        "relations": [
            ("Bias scan", "Ion migration", "activate", "polarization relaxation", True),
            ("Ion migration", "Hysteresis", "activate", "hysteretic effects", False),
            ("Pre-poling", "Hysteresis", "modify", "Pre-poling effects", False),
        ],
        "route": ["Design", "Fabrication", "Measurement", "Analysis"],
        "apparatus": [
            ("Solar cell", "perovskite based solar cells"),
            ("Bias source", "bias scan rate"),
            ("J–V measurement", "J-V characteristics"),
            ("Relaxation model", "polarization relaxation"),
        ],
        "beats": {
            "problem": ("J–V hysteresis obscures perovskite cell performance",
                        "hysteretic effects in the J-V characteristics"),
            "method": ("A dynamic electrical model with polarization relaxation",
                       "simple ansatz for the polarization relaxation"),
            "result": ("Hysteresis peaks at intermediate scan rates",
                       "hysteresis amplitude is maximum at intermediate scan rates"),
            "conclusion": ("The model supports calibration of device measurements",
                           "practical tool for future calibration"),
        },
    },
    "groundwater_recharge_isotope": {
        "title": "Gradual variation analysis of groundwater flow",
        "concepts": [
            ("Urban groundwater", "Groundwater flow in Washington DC"),
            ("Flow equation", "Darcy’s Law and the groundwater flow equation"),
            ("MODFLOW", "MODFLOW is based on the finite-difference method"),
            ("Gradually varied functions", "mathematical model based on gradually varied functions"),
        ],
        "relations": [
            ("Recharge boundary", "Aquifer", "flow", "aquifer has a recharging boundary", False),
            ("Aquifer", "MODFLOW", "signal", "MODFLOW ... finite-difference method", False),
        ],
        "route": ["Design", "Fabrication", "Measurement", "Analysis"],
        "apparatus": [
            ("Aquifer", "Groundwater flow"),
            ("Monitoring data", "groundwater data volume reconstruction"),
            ("MODFLOW", "MODFLOW"),
            ("Reconstruction", "gradually varied functions"),
            ("Prediction", "predictions"),
        ],
        "beats": {
            "problem": ("Urban groundwater flow affects surface-water quality",
                        "greatly influences the surface water quality"),
            "method": ("Gradually varied functions reconstruct groundwater data",
                       "mathematical model based on gradually varied functions"),
            "result": ("Reconstruction without a rectangular Cartesian grid",
                       "do not rely on the rectangular Cartesian coordinate"),
            "conclusion": ("A practical alternative for groundwater modelling",
                           "practical way of calculation"),
        },
    },
    "shale_pore_structure_gas": {
        "title": "Magnetic properties of wurtzite (Ga,Mn)As shells",
        "concepts": [
            ("GaAs substrate", "synthesized on GaAs (111)B substrates"),
            ("MBE growth", "grown by molecular beam epitaxy"),
            ("Nanowire core", "wurtzite (Ga,In)As nanowires cores"),
            ("Shell", "Ga0.94 Mn0.06 As shells"),
            ("Magnetic order", "low temperature ferromagnetic coupling"),
        ],
        "relations": [
            ("Mn doping", "Ferromagnetism", "activate", "ferromagnetic coupling", False),
            ("Compensation donors", "Hole density", "inhibit", "very low hole density", False),
            ("Growth geometry", "Compensation donors", "activate", "specific geometry of the growth", False),
        ],
        "route": ["Design", "Fabrication", "Measurement", "Analysis"],
        "apparatus": [
            ("GaAs substrate", "GaAs (111)B substrates"),
            ("MBE chamber", "molecular beam epitaxy"),
            ("Nanowire core", "nanowires cores"),
            ("Shell growth", "multishell cylinders"),
            ("Magnetometry", "dedicated measurements"),
        ],
        "beats": {
            "problem": ("Can wurtzite (Ga,Mn)As shells order magnetically?",
                        "magnetic properties of the wurtzite (Ga,Mn)As cylindrical shells"),
            "method": ("Low-temperature MBE shells on nanowire cores, magnetometry",
                       "grown by molecular beam epitaxy at low temperature"),
            "result": ("Ferromagnetic coupling below 30 K with granular order",
                       "limited only to below 30 K"),
            "conclusion": ("Compensation donors suppress long-range order",
                           "lack of the long range order has been assigned to a very low hole density"),
        },
    },
    "CO2_hydrogenation_catalyst_selectivity": {
        "title": "NiZn intermetallic/ZnO catalyst for solar CO2 hydrogenation",
        "concepts": [
            ("Solar methanol", "synthesis of solar methanol through direct CO2 hydrogenation"),
            ("NiZn–ZnO catalyst", "non-precious NiZn intermetallic/ZnO catalyst"),
            ("Active interface", "NiZn-ZnO interface is identified as the active site"),
            ("Performance", "127.5 μmol g-1·h-1 ... 100% selectivity"),
        ],
        "relations": [
            ("CO2", "HxCO*", "bind", "stabilize the key intermediates of HxCO*", False),
            ("NiZn–ZnO interface", "HxCO*", "catalyze", "active site to stabilize the key intermediates", False),
            ("HxCO*", "Methanol", "flow", "hydrogenation of CO2 to methanol", False),
        ],
        "route": ["Design", "Fabrication", "Measurement", "Analysis"],
        "apparatus": [
            ("Gas feed", "CO2 hydrogenation"),
            ("Continuous-flow reactor", "continuous-flow reactors"),
            ("Solar simulator", "sunlight irradiation"),
            ("Catalyst bed", "NiZn-ZnO catalyst"),
            ("Product analysis", "selectivity towards methanol"),
        ],
        "beats": {
            "problem": ("Solar methanol needs a non-precious catalyst at ambient pressure",
                        "without additional energy input"),
            "method": ("NiZn intermetallic/ZnO catalyst under ≤1 sun",
                       "NiZn intermetallic/ZnO catalyst"),
            "result": ("127.5 μmol g−1 h−1 with 100% methanol selectivity",
                       "127.5 μmol g-1·h-1 ... 100% selectivity"),
            "conclusion": ("A record photothermic route to solar methanol",
                           "highest record for photothermic CO2 hydrogenation"),
        },
    },
    "lithium_ion_battery_degradation": {
        "title": "Thermal management of a 16-cell lithium-ion battery pack",
        "concepts": [
            ("16-cell pack", "16-cell lithium-ion battery pack"),
            ("Air cooling", "optimizing cooling airflow configurations"),
            ("PCM integration", "integrating phase change materials (PCMs)"),
            ("Trapezoidal layout", "trapezoidal (wide-base) configuration"),
            ("Thermal performance", "most balanced performance"),
        ],
        "relations": [
            ("Airflow", "Heat dissipation", "activate", "enhanced heat dissipation", False),
            ("PCM", "Temperature rise", "inhibit", "PCM integration further stabilized thermal behavior", False),
            ("Inlet configuration", "Airflow", "modify", "inlet and outlet configurations", False),
        ],
        "route": ["Design", "Fabrication", "Measurement", "Analysis"],
        "apparatus": [
            ("Battery pack", "16-cell lithium-ion battery pack"),
            ("Air inlet", "inlet and outlet configurations"),
            ("PCM layer", "phase change materials"),
            ("Thermal sensor", "operating temperatures"),
            ("Analysis", "3D simulation"),
        ],
        "beats": {
            "problem": ("Compact drone packs need uniform cooling",
                        "compact designs and varying airflow conditions"),
            "method": ("3D simulation of seven geometries with PCM",
                       "Seven geometric configurations were evaluated"),
            "result": ("Trapezoidal, 5-inlet/1-outlet layout is most balanced",
                       "trapezoidal (wide-base) configuration"),
            "conclusion": ("PCM plus geometry optimization stabilises temperature",
                           "PCM integration further stabilized thermal behavior"),
        },
    },
}

PROFILES["perovskite_solar_cell_stability"]["route"] = [
    "Stack design", "Bias scan", "J–V acquisition", "Hysteresis fit"]
PROFILES["groundwater_recharge_isotope"]["route"] = [
    "Data audit", "Grid build", "MODFLOW run", "Reconstruction"]
PROFILES["shale_pore_structure_gas"]["route"] = [
    "Substrate prep", "MBE growth", "Shell overgrowth", "Magnetometry"]

ROUNDS = {
    "R1": {"papers": ["EGFR_signaling_pathway", "synaptic_plasticity_hippocampus",
                      "CAR_T_cell_exhaustion"],
           "skills": ["sci-schematic-figure", "bio-mechanism-pathway-figure",
                      "paper-to-academic-deck"]},
    "R2": {"papers": ["perovskite_solar_cell_stability", "groundwater_recharge_isotope",
                      "shale_pore_structure_gas"],
           "skills": ["apparatus-route-figure", "graphical-abstract-figure",
                      "academic-deck-template-adaptation"]},
    "R3": {"papers": ["CO2_hydrogenation_catalyst_selectivity",
                      "lithium_ion_battery_degradation", "perovskite_solar_cell_stability"],
           "skills": ["sci-data-chart", "academic-deck-generation-editing",
                      "academic-talk-organization"]},
}

SRC = {"file": "paper.pdf", "page": 1}


def src(quote):
    return {"file": "paper.pdf", "page": 1, "quote": quote[:140]}


def schematic_plan(pid):
    p = PROFILES[pid]
    nodes = [{"id": f"n{i}", "label": lab, "kind": "concept" if i % 2 else "step",
              "source": src(q)} for i, (lab, q) in enumerate(p["concepts"])]
    edges = [{"id": f"e{i}", "from": f"n{i}", "to": f"n{i+1}", "type": "sequence",
              "source": src(p["concepts"][i + 1][1])} for i in range(len(nodes) - 1)]
    return {"case_id": f"validate-{pid}-schematic", "kind": "schematic",
            "title": p["title"], "canvas": {"width_mm": 180, "height_mm": 95, "font_pt": 7},
            "panels": [{"id": "a", "label": "a"}], "nodes": nodes, "edges": edges,
            "legends": [], "annotations": [],
            "uncertainties": ["Draft validation plan; entities are abstract-level concepts."]}


def mechanism_plan(pid):
    p = PROFILES[pid]
    ids, nodes = {}, []
    for a, b, t, q, inf in p["relations"]:
        for name in (a, b):
            if name not in ids:
                ids[name] = f"n{len(ids)}"
                nodes.append({"id": ids[name], "label": name, "kind": "protein",
                              "italic": False, "source": src(q),
                              "inferred": inf})
    edges = []
    for i, (a, b, t, q, inf) in enumerate(p["relations"]):
        e = {"id": f"e{i}", "from": ids[a], "to": ids[b], "type": t,
             "source": src(q)}
        if inf:
            e["inferred"] = True
        if t == "modify":
            e["label"] = "P"
        if t == "transport":
            e["label"] = b
        edges.append(e)
    return {"case_id": f"validate-{pid}-mechanism", "kind": "mechanism",
            "title": p["title"], "canvas": {"width_mm": 180, "height_mm": 110, "font_pt": 7},
            "flow": "LR", "panels": [{"id": "a", "label": "a"}],
            "regions": [{"id": "cell", "panel": "a", "rect": [0.02, 0.06, 0.96, 0.86],
                         "label": "Signalling system", "style": {"fill": "cytosol"}}],
            "nodes": nodes, "edges": edges, "legends": [], "annotations": [],
            "uncertainties": ["Directions marked inferred are implied by the abstract, not stated."]}


def apparatus_plan(pid):
    p = PROFILES[pid]
    comps = p["apparatus"]
    n = len(comps)
    nodes = []
    for i, (lab, q) in enumerate(comps):
        nodes.append({"id": f"n{i}", "label": lab, "kind": "device",
                      "shape": "round", "panel": "a", "source": src(q)})
    edges = [{"id": f"e{i}", "from": f"n{i}", "to": f"n{i+1}", "type": "flow",
              "source": src(comps[i + 1][1])} for i in range(n - 1)]
    for i, (lab, q) in enumerate(comps):
        nodes.append({"id": f"s{i}", "label": f"{i+1} {lab}", "kind": "step",
                      "panel": "b", "source": src(q)})
    for i in range(n - 1):
        edges.append({"id": f"q{i}", "from": f"s{i}", "to": f"s{i+1}", "type": "sequence",
                      "source": src(comps[i + 1][1])})
    return {"case_id": f"validate-{pid}-apparatus", "kind": "apparatus",
            "title": p["title"], "canvas": {"width_mm": 180, "height_mm": 110, "font_pt": 7},
            "panel_arrangement": "column", "flow": "LR",
            "panels": [{"id": "a", "label": "a", "weight": 1.6}, {"id": "b", "label": "b", "weight": 0.8}],
            "nodes": nodes, "edges": edges, "legends": [], "annotations": [],
            "uncertainties": ["Draft validation plan assembled from abstract-level process nouns."]}


def ga_plan(pid):
    p = PROFILES[pid]
    nodes, edges = [], []
    for i, key in enumerate(("problem", "method", "result", "conclusion")):
        txt, q = p["beats"][key]
        nodes.append({"id": f"n{i}", "label": txt, "kind": "concept",
                      "panel": "a", "x": 0.13 + 0.246 * i, "y": 0.55, "source": src(q),
                      "max_width_mm": 40})
        if i:
            edges.append({"id": f"e{i}", "from": f"n{i-1}", "to": f"n{i}",
                          "type": "sequence", "source": src(q)})
    return {"case_id": f"validate-{pid}-ga", "kind": "graphical_abstract",
            "title": p["title"], "canvas": {"width_mm": 180, "height_mm": 90, "font_pt": 8},
            "panels": [{"id": "a", "label": ""}],
            "beats": {k: {"text": v[0], "source": src(v[1])} for k, v in p["beats"].items()},
            "nodes": nodes, "edges": edges,
            "legends": [], "uncertainties": []}


def deck_plan(pid):
    p = PROFILES[pid]
    slides = [{"layout": "Title Slide", "role": "title", "title": p["title"],
               "bullets": ["Validation deck"], "notes": "Open with the question.",
               "evidence": [{"claim": "title", "source": "p.1"}]}]
    roles = ["question", "method", "result", "result", "limitation", "conclusion"]
    keys = ["problem", "method", "result", "result", "conclusion", "conclusion"]
    for i, role in enumerate(roles):
        txt, q = p["beats"][keys[i]]
        slides.append({"layout": "Title and Content", "role": role, "title": txt[:70],
                       "bullets": [p["concepts"][min(i, len(p["concepts"]) - 1)][0],
                                   "Source: abstract"],
                       "notes": f"Transition from the previous slide. Emphasise: {txt[:50]}. "
                                f"Defence: this is abstract-level evidence.",
                       "seconds": 80, "evidence": [{"claim": txt[:40], "source": q[:80]}]})
    return {"case_id": f"validate-{pid}-deck", "title": p["title"],
            "audience": "group meeting", "duration_min": 8, "max_slides": 8,
            "goal": "Agree on the main claim and the next experiment.",
            "mainline": {"question": p["beats"]["problem"][0], "gap": "see abstract",
                         "approach": p["beats"]["method"][0],
                         "evidence": p["beats"]["result"][0],
                         "claim": p["beats"]["conclusion"][0]},
            "slides": slides, "uncertainties": []}


def talk_plan(pid):
    plan = deck_plan(pid)
    plan["duration_min"] = 8
    plan["max_slides"] = 9
    for s in plan["slides"]:
        s["seconds"] = 60
    plan["slides"].append({"layout": "Title and Content", "role": "qa",
                           "title": "Backup: what the model does not establish",
                           "bullets": ["Abstract-level evidence", "No new experiments"],
                           "notes": "Answer scope questions here.", "seconds": 0,
                           "evidence": [{"claim": "scope", "source": "p.1"}]})
    plan["slides"].append({"layout": "Title and Content", "role": "backup",
                           "title": "Backup: parameter and data provenance",
                           "bullets": ["Parameters from the paper", "No re-fitting"],
                           "notes": "Use if asked about parameter values.", "seconds": 0,
                           "evidence": [{"claim": "parameters", "source": "p.1"}]})
    return plan


def chart_plan(pid):
    """Three real tables: PCE ageing, pack thermal set-points, methanol selectivity."""
    d = ROOT / "validation" / "data"
    d.mkdir(parents=True, exist_ok=True)
    if pid.startswith("perovskite"):
        csv = d / "perovskite_pce.csv"
        csv.write_text("Time,F_scan,R_scan\nfresh,7.95,11.87\n66 h,6.69,11.08\n"
                       "306 h,4.43,7.66\n588 h,2.44,4.21\n1090 h,2.39,4.15\n",
                       encoding="utf-8")
        return {"case_id": f"validate-{pid}-chart", "chart_type": "line",
                "width_mm": 90, "height_mm": 70, "font_pt": 7, "dpi": 600,
                "data": {"path": str(csv)},
                "x": {"column": "Time", "label": "Ageing time"},
                "y": {"label": "PCE", "unit": "%"},
                "series": [{"column": "F_scan", "label": "Forward scan"},
                           {"column": "R_scan", "label": "Reverse scan"}],
                "note": "Transcribed from Table 1; no re-fitting.", "legend": True}
    if pid.startswith("lithium"):
        csv = d / "battery_temps.csv"
        csv.write_text("Setting,Temperature\nLower limit,10\nInitial,25\nPCM melting,40\n"
                       "Optimal,45\nUpper limit,55\n", encoding="utf-8")
        return {"case_id": f"validate-{pid}-chart", "chart_type": "bar",
                "width_mm": 90, "height_mm": 70, "font_pt": 7, "dpi": 600,
                "data": {"path": str(csv)},
                "x": {"column": "Setting", "label": "Thermal set-point"},
                "y": {"label": "Temperature", "unit": "°C"},
                "series": [{"column": "Temperature", "label": "Temperature"}],
                "note": "Transcribed from Table 1; set-points, not measured cells.", "legend": False}
    csv = d / "co2_selectivity.csv"
    csv.write_text("Product,Selectivity\nMethanol,100\nMethane,0\n", encoding="utf-8")
    return {"case_id": f"validate-{pid}-chart", "chart_type": "bar",
            "width_mm": 80, "height_mm": 60, "font_pt": 7, "dpi": 600,
            "data": {"path": str(csv)},
            "x": {"column": "Product", "label": "Organic product"},
            "y": {"label": "Selectivity", "unit": "%"},
            "series": [{"column": "Selectivity", "label": "Selectivity"}],
            "note": "Values from the abstract; single-condition measurement.", "legend": False}


def main():
    round_name = sys.argv[1]
    cfg = ROUNDS[round_name]
    base = OUT / round_name
    for pid in cfg["papers"]:
        pdir = base / pid
        pdir.mkdir(parents=True, exist_ok=True)
        (pdir / "paper.pdf").write_bytes((PAPERS / f"{pid}.pdf").read_bytes())
        for skill in cfg["skills"]:
            sdir = pdir / skill
            sdir.mkdir(parents=True, exist_ok=True)
            if skill == "sci-schematic-figure":
                plan, mode, profile = schematic_plan(pid), "figure", "schematic"
            elif skill == "bio-mechanism-pathway-figure":
                plan, mode, profile = mechanism_plan(pid), "figure", "mechanism"
            elif skill == "apparatus-route-figure":
                plan, mode, profile = apparatus_plan(pid), "figure", "apparatus"
            elif skill == "graphical-abstract-figure":
                plan, mode, profile = ga_plan(pid), "figure", "graphical"
            elif skill == "sci-data-chart":
                plan, mode, profile = chart_plan(pid), "chart", "chart"
            elif skill == "paper-to-academic-deck":
                plan, mode, profile = deck_plan(pid), "deck", "deck"
            elif skill == "academic-talk-organization":
                plan, mode, profile = talk_plan(pid), "deck", "deck-talk"
            elif skill == "academic-deck-generation-editing":
                plan, mode, profile = deck_plan(pid), "deck", "deck"
            else:  # template adaptation: build a source deck first
                plan, mode, profile = deck_plan(pid), "deck", "deck-template"
            (sdir / "plan.json").write_text(json.dumps(plan, indent=2, ensure_ascii=False),
                                            encoding="utf-8")
            (sdir / "meta.json").write_text(json.dumps({"mode": mode, "profile": profile},
                                                       indent=2), encoding="utf-8")
    print(f"{round_name}: {len(cfg['papers'])} papers x {len(cfg['skills'])} skills")


if __name__ == "__main__":
    main()
