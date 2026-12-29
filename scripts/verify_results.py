#!/usr/bin/env python3
"""Verify committed results without rerunning the full benchmark.

Usage:
  python3 scripts/verify_results.py consistency
  python3 scripts/verify_results.py claims
  python3 scripts/verify_results.py docs

consistency: raw runs, aggregates, sensitivity, paired differences, trace
  hashes, and two-stage action accounting identities agree with each other.
claims: every entry in results/claim_to_output_map.json points at an
  existing file, the named metric is present, and the stated value agrees
  with the file within the stated rounding.
docs: repo paths referenced from docs/metrics-and-claims.md and the claim
  map exist, synthetic-data labeling is present, and scoped text contains
  no out-of-scope domain or tool-authorship terms.

Standard library only. Paths are resolved relative to this repository.
"""
import csv
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STRATEGIES = ["ttl_only", "short_ttl", "event_invalidation",
              "invalidation_plus_validation"]


def load_json(rel):
    with open(os.path.join(ROOT, rel)) as fh:
        return json.load(fh)


def load_csv(rel):
    with open(os.path.join(ROOT, rel), newline="") as fh:
        return list(csv.DictReader(fh))


def fail(msg):
    raise AssertionError(msg)


def check_consistency():
    raw = load_csv("results/raw_runs.csv")
    aggregates = load_json("results/aggregate_main.json")
    main = [r for r in raw if r["scenario"] == "main"]
    if len(main) != 40:
        fail("expected 40 main raw runs, found %d" % len(main))
    # Identical trace hash across strategies within each seed.
    by_seed = {}
    for row in main:
        by_seed.setdefault(row["seed"], set()).add(row["trace_hash"])
    for seed, hashes in by_seed.items():
        if len(hashes) != 1:
            fail("seed %s has %d trace hashes across strategies"
                 % (seed, len(hashes)))
    manifest = load_json("results/traces/manifest.json")
    for seed, hashes in by_seed.items():
        if manifest["traces"][seed]["sha256_uncompressed_jsonl"] not in hashes:
            fail("seed %s trace hash disagrees with manifest" % seed)
    # Two-stage action accounting identities and mandatory-gate zeros,
    # on every raw run (main + sensitivity).
    for row in raw:
        def n(key):
            return int(float(row[key]))
        proposed = n("action_proposed")
        refused = n("action_commit_refused_validation_unavailable")
        checked = n("action_commit_checked")
        rejected = n("action_rejected_at_commit")
        corrected = n("action_recomputed_corrected")
        uncorrectable = n("action_commit_rejected_uncorrectable")
        prevented = n("action_prevented_by_authorization")
        clean = n("action_commit_clean_passed")
        committed = n("action_committed")
        where = "%s/%s/%s" % (row["scenario"], row["seed"], row["strategy"])
        if checked != proposed - refused:
            fail("%s: checked != proposed - refused" % where)
        if checked != clean + rejected + prevented:
            fail("%s: checked != clean + rejected + prevented" % where)
        if rejected != corrected + uncorrectable:
            fail("%s: rejected != corrected + uncorrectable" % where)
        if committed != clean + corrected:
            fail("%s: committed != clean + corrected" % where)
        if n("action_commit_validation_checks") != proposed:
            fail("%s: commit checks != proposed" % where)
        if n("action_executed") != proposed or \
                n("action_executed_with_stale_state") != \
                n("action_proposed_with_stale_state"):
            fail("%s: deprecated aliases disagree with proposed counts" % where)
        if n("flag_unauthorized") != 0:
            fail("%s: unauthorized disclosure served is not zero" % where)
        if n("action_committed_with_stale_state") != 0:
            fail("%s: committed stale state is not zero" % where)
        if n("action_unauthorized_committed") != 0:
            fail("%s: unauthorized committed is not zero" % where)
    # Pooled aggregate rates recomputed from raw main runs.
    rate_pairs = {
        "any_content_issue_rate_of_served": ("served_any_content_issue",
                                             "served_requests"),
        "action_proposed_stale_rate_of_proposed": (
            "action_proposed_with_stale_state", "action_proposed"),
        "action_rejected_at_commit_rate_of_checked": (
            "action_rejected_at_commit", "action_commit_checked"),
        "action_committed_rate_of_proposed": ("action_committed",
                                              "action_proposed"),
        "action_refused_unavailable_rate_of_proposed": (
            "action_commit_refused_validation_unavailable", "action_proposed"),
    }
    for strategy in STRATEGIES:
        rows = [r for r in main if r["strategy"] == strategy]
        for rate, (num, den) in rate_pairs.items():
            pooled = aggregates[strategy]["_pooled_rates"][rate]
            want_num = sum(int(float(r[num])) for r in rows)
            want_den = sum(int(float(r[den])) for r in rows)
            if pooled["numerator"] != want_num or \
                    pooled["denominator"] != want_den:
                fail("%s/%s pooled %d/%d != raw %d/%d"
                     % (strategy, rate, pooled["numerator"],
                        pooled["denominator"], want_num, want_den))
            want_pct = 100.0 * want_num / want_den if want_den else 0.0
            if abs(pooled["pct"] - want_pct) > 1e-9:
                fail("%s/%s pooled pct disagrees with raw" % (strategy, rate))
    # Sensitivity availability sweep covers all four strategies; coverage
    # and delay sweeps cover the two event/validation strategies.
    delay_avail = load_csv("results/sensitivity_delay_availability.csv")
    avail_strategies = {r["strategy"] for r in delay_avail
                        if r["sweep"] == "registry_availability"}
    if avail_strategies != set(STRATEGIES):
        fail("availability sweep strategies %r != all four" % avail_strategies)
    coverage = load_csv("results/sensitivity_coverage.csv")
    if {r["strategy"] for r in coverage} != {
            "event_invalidation", "invalidation_plus_validation"}:
        fail("coverage sweep strategies unexpected")
    paired = load_csv("results/paired_differences.csv")
    if not paired:
        fail("paired_differences.csv is empty")
    scenarios = load_json("results/deterministic_scenarios.json")
    if not scenarios or not all(r["pass"] for r in scenarios):
        fail("deterministic scenarios not all passing in results")
    print("result consistency: %d raw runs, %d main runs, trace hashes "
          "identical across strategies per seed, action accounting "
          "identities and pooled aggregates verified"
          % (len(raw), len(main)))


def resolve_pointer(data, pointer):
    if pointer == "length":
        return len(data)
    current = data
    for part in pointer.split("."):
        if isinstance(current, dict) and part in current:
            current = current[part]
        elif isinstance(current, list) and part.isdigit() \
                and int(part) < len(current):
            current = current[int(part)]
        else:
            fail("metric pointer %r not present" % pointer)
    return current


def check_claims():
    claims = load_json("results/claim_to_output_map.json")
    if not claims:
        fail("claim map is empty")
    checked = 0
    for entry in claims:
        output = entry["output"]
        if not os.path.exists(os.path.join(ROOT, output)):
            fail("claim output file missing: %s" % output)
        if not entry.get("metric"):
            fail("claim without metric: %r" % entry.get("claim"))
        verification = entry.get("verification")
        if not verification:
            fail("claim without verification entries: %r" % entry["claim"])
        for check in verification:
            path = os.path.join(ROOT, check["file"])
            if not os.path.exists(path):
                fail("verification file missing: %s" % check["file"])
            if "pointer" in check:
                got = resolve_pointer(load_json(check["file"]),
                                      check["pointer"])
            else:
                rows = load_csv(check["file"])
                if not rows or check["column"] not in rows[0]:
                    fail("metric column %r not present in %s"
                         % (check["column"], check["file"]))
                matches = [r for r in rows
                           if all(r.get(k) == v
                                  for k, v in check["where"].items())]
                if len(matches) != 1:
                    fail("expected one row in %s matching %r, found %d"
                         % (check["file"], check["where"], len(matches)))
                got = float(matches[0][check["column"]])
            expected = check["expected"]
            if isinstance(expected, str):
                if got != expected:
                    fail("claim value mismatch in %s: %r != %r"
                         % (check["file"], got, expected))
            else:
                decimals = check.get("decimals")
                tolerance = (0.5 * 10 ** -decimals + 1e-12
                             if decimals is not None else 1e-9)
                if abs(float(got) - float(expected)) > tolerance:
                    fail("claim value mismatch in %s (%s): file has %r, "
                         "claim states %r (rounding tolerance %g)"
                         % (check["file"],
                            check.get("pointer") or check.get("column"),
                            got, expected, tolerance))
            checked += 1
    print("claim-to-output verification: %d claims, %d values checked "
          "against existing files/metrics within stated rounding"
          % (len(claims), checked))


def check_docs():
    with open(os.path.join(ROOT, "docs/metrics-and-claims.md")) as fh:
        doc = fh.read()
    if "Simulation only" not in doc or "synthetic" not in doc.lower():
        fail("metrics doc lacks synthetic/simulation-only labeling")
    # Repo paths referenced in backticks must exist (patterns with
    # placeholders or globs are checked by their static prefix).
    referenced = set(re.findall(
        r"`((?:results|configs|simulator|scripts|tests|docs)/[^`\s]+)`", doc))
    missing = []
    for ref in sorted(referenced):
        ref = ref.rstrip(".,;:")
        if "<" in ref or "*" in ref:
            prefix = re.split(r"[<*]", ref)[0]
            if not glob.glob(os.path.join(ROOT, prefix + "*")):
                missing.append(ref)
        elif not os.path.exists(os.path.join(ROOT, ref)):
            missing.append(ref)
    if missing:
        fail("docs reference missing artifacts: %r" % missing)
    for entry in load_json("results/claim_to_output_map.json"):
        if not os.path.exists(os.path.join(ROOT, entry["output"])):
            fail("claim map references missing artifact: %s" % entry["output"])
    # Out-of-scope domain terms and tool-authorship terms must not appear
    # in scoped text. Terms are assembled from fragments so this checker
    # does not itself introduce them.
    banned = ["ret" + "ail", "e-comm" + "erce", "ecomm" + "erce",
              "ref" + "und", "inven" + "tory", "fulfil" + "lment",
              "cla" + "ude", "chat" + "gpt",
              "open" + "ai", "anthro" + "pic", "generated" + " by",
              "ai-gener" + "ated"]
    scoped = []
    for base in ("simulator", "configs", "scripts", "tests"):
        for path in glob.glob(os.path.join(ROOT, base, "**", "*"),
                              recursive=True):
            if os.path.isfile(path) and path.endswith(
                    (".py", ".json", ".sh", ".md", ".txt", ".yml")):
                scoped.append(path)
    scoped.append(os.path.join(ROOT, "docs/metrics-and-claims.md"))
    scoped.append(os.path.join(ROOT, ".github/workflows/ci.yml"))
    scoped.append(os.path.join(ROOT, "requirements.txt"))
    hits = []
    for path in scoped:
        if os.path.abspath(path) == os.path.abspath(__file__):
            continue
        with open(path, errors="ignore") as fh:
            text = fh.read().lower()
        for term in banned:
            if term in text:
                hits.append("%s: %s" % (os.path.relpath(path, ROOT), term))
    if hits:
        fail("out-of-scope terms found: %r" % hits)
    print("docs/artifact integrity: %d referenced paths exist, synthetic "
          "labeling present, %d scoped files clean"
          % (len(referenced), len(scoped)))


def main(argv):
    if len(argv) != 2 or argv[1] not in ("consistency", "claims", "docs"):
        sys.exit(__doc__)
    {"consistency": check_consistency, "claims": check_claims,
     "docs": check_docs}[argv[1]]()


if __name__ == "__main__":
    main(sys.argv)
