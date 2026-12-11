use std::fmt;

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum VerdictKind {
    Clean,
    Suspect,
    Orphan,
    Lost,
    Undecided,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Verdict {
    pub spec_id: String,
    pub kind: VerdictKind,
    pub reason: String,
    pub rule_id: String,
    pub detail_targets: Vec<String>,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum CoreError {
    OwnOutputLeaked(Vec<String>),
    RuleProvenanceMismatch,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct TargetRecord {
    pub target_id: String,
    pub uri: String,
    pub kind: String,
    pub fingerprint: Option<String>,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct LinkRecord {
    pub spec_id: String,
    pub spec_uri: String,
    pub status: String,
    pub rule_id: Option<String>,
    pub spec_hash: Option<String>,
    pub targets: Vec<TargetRecord>,
    pub missing_refs: Vec<String>,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Coverage {
    pub scanned_files: Vec<String>,
    pub unlinked_specs: usize,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Snapshot {
    pub rule_provenance: String,
    pub links: Vec<LinkRecord>,
    pub present_targets: Vec<String>,
    pub unreadable_targets: Vec<String>,
    pub coverage: Coverage,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Summary {
    pub clean: usize,
    pub suspect: usize,
    pub orphan: usize,
    pub lost: usize,
    pub undecided: usize,
    pub added: usize,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct CheckOutput {
    pub exit_code: i32,
    pub summary: Summary,
    pub added: Vec<String>,
    pub findings: Vec<Verdict>,
}

pub fn sorted_unique(items: &[String]) -> Vec<String> {
    let mut result: Vec<String> = items.to_vec();
    result.sort();
    result.dedup();
    result
}

pub fn is_valid_fingerprint(fp: Option<&str>) -> bool {
    match fp {
        Some(s) => s.len() == 12 && s.bytes().all(|b| b.is_ascii_hexdigit()),
        None => false,
    }
}

pub fn is_own_output_path(path: &str) -> bool {
    path == ".zunftlink.json" || path.ends_with("/.zunftlink.json")
}

pub fn check_baseline_proof(old: &LinkRecord) -> Option<Verdict> {
    if old.status != "linked"
        || !is_valid_fingerprint(old.spec_hash.as_deref())
        || old.targets.is_empty()
        || !old.missing_refs.is_empty()
    {
        return Some(Verdict {
            spec_id: old.spec_id.clone(),
            kind: VerdictKind::Undecided,
            reason: "invalid_baseline_proof".into(),
            rule_id: "core.v1.proof_check".into(),
            detail_targets: vec![],
        });
    }

    if old
        .targets
        .iter()
        .any(|t| !is_valid_fingerprint(t.fingerprint.as_deref()))
    {
        return Some(Verdict {
            spec_id: old.spec_id.clone(),
            kind: VerdictKind::Undecided,
            reason: "missing_baseline_target_fingerprint".into(),
            rule_id: "core.v1.proof_check".into(),
            detail_targets: vec![],
        });
    }

    None
}

pub fn check_unreadable(old: &LinkRecord, unreadable_targets: &[String]) -> Option<Verdict> {
    let hits = sorted_unique(
        &old.targets
            .iter()
            .filter(|t| {
                unreadable_targets.contains(&t.target_id) || unreadable_targets.contains(&t.uri)
            })
            .map(|t| t.target_id.clone())
            .collect::<Vec<String>>(),
    );

    if unreadable_targets.contains(&old.spec_id)
        || unreadable_targets.contains(&old.spec_uri)
        || !hits.is_empty()
    {
        Some(Verdict {
            spec_id: old.spec_id.clone(),
            kind: VerdictKind::Undecided,
            reason: "unreadable_endpoint".into(),
            rule_id: "core.v1.readability".into(),
            detail_targets: hits,
        })
    } else {
        None
    }
}

pub fn check_orphan(old: &LinkRecord, cur: Option<&LinkRecord>, present_targets: &[String]) -> Option<Verdict> {
    let missing: Vec<String> = old.targets.iter()
        .filter(|t| !present_targets.contains(&t.target_id))
        .map(|t| t.target_id.clone())
        .collect();

    let result_option: Option<(&str, Vec<String>)> = match cur {
        None => {
            if missing.is_empty() {
                Some(("orphan_spec", vec![]))
            } else {
                Some(("orphan_both", missing))
            }
        }
        Some(c) => {
            if !missing.is_empty() {
                Some(("orphan_target", missing))
            } else {
                if !c.missing_refs.is_empty() {
                    Some(("orphan_missing_ref", sorted_unique(&c.missing_refs)))
                } else {
                    None
                }
            }
        }
    };

    result_option.map(|(reason, detail_targets)| {
        Verdict {
            spec_id: old.spec_id.clone(),
            kind: VerdictKind::Orphan,
            reason: reason.into(),
            rule_id: "core.v1.existence".into(),
            detail_targets,
        }
    })
}

pub fn check_continuity(old: LinkRecord, cur: LinkRecord) -> Option<Verdict> {
    if cur.status != "linked" {
        return Some(Verdict {
            spec_id: old.spec_id.clone(),
            kind: VerdictKind::Lost,
            reason: format!("status_changed:{}->{}", old.status, cur.status),
            rule_id: "core.v1.link_continuity".into(),
            detail_targets: vec![],
        });
    }

    let old_ids = sorted_unique(
        &old.targets
            .iter()
            .map(|target| target.target_id.clone())
            .collect::<Vec<String>>(),
    );

    let cur_ids = sorted_unique(
        &cur.targets
            .iter()
            .map(|target| target.target_id.clone())
            .collect::<Vec<String>>(),
    );

    if old_ids != cur_ids {
        let mut diff = old_ids
            .iter()
            .filter(|target_id| !cur_ids.contains(target_id))
            .cloned()
            .collect::<Vec<String>>();

        diff.extend(
            cur_ids
                .iter()
                .filter(|target_id| !old_ids.contains(target_id))
                .cloned(),
        );

        let diff = sorted_unique(&diff);

        return Some(Verdict {
            spec_id: old.spec_id.clone(),
            kind: VerdictKind::Lost,
            reason: "target_set_changed".into(),
            rule_id: "core.v1.link_continuity".into(),
            detail_targets: diff,
        });
    }

    None
}

pub fn check_fingerprints(old: LinkRecord, cur: LinkRecord) -> Verdict {
    let valid = is_valid_fingerprint(cur.spec_hash.as_deref())
        && cur
            .targets
            .iter()
            .all(|t| is_valid_fingerprint(t.fingerprint.as_deref()));
    let spec_changed = cur.spec_hash != old.spec_hash;
    let changed = sorted_unique(
        &cur
            .targets
            .iter()
            .filter(|ct| {
                old.targets
                    .iter()
                    .any(|ot| ot.target_id == ct.target_id && ot.fingerprint != ct.fingerprint)
            })
            .map(|ct| ct.target_id.clone())
            .collect::<Vec<String>>(),
    );
    let (kind, reason, rule_id, detail_targets) = match (valid, spec_changed, !changed.is_empty()) {
        (false, _, _) => (
            VerdictKind::Undecided,
            "missing_current_fingerprint",
            "core.v1.proof_check",
            vec![],
        ),
        (true, true, true) => (
            VerdictKind::Suspect,
            "suspect_both",
            "core.v1.fingerprint",
            changed,
        ),
        (true, true, false) => (
            VerdictKind::Suspect,
            "suspect_spec",
            "core.v1.fingerprint",
            vec![],
        ),
        (true, false, true) => (
            VerdictKind::Suspect,
            "suspect_target",
            "core.v1.fingerprint",
            changed,
        ),
        (true, false, false) => (
            VerdictKind::Clean,
            "proven_clean",
            "core.v1.proven_clean",
            vec![],
        ),
    };
    Verdict {
        spec_id: old.spec_id.clone(),
        kind,
        reason: reason.into(),
        rule_id: rule_id.into(),
        detail_targets,
    }
}

pub fn decide_link(old: LinkRecord, cur: Option<LinkRecord>, present_targets: &[String], unreadable_targets: &[String]) -> Verdict {
    if let Some(v) = check_baseline_proof(&old) {
        return v;
    }
    if let Some(v) = check_unreadable(&old, unreadable_targets) {
        return v;
    }
    if let Some(v) = check_orphan(&old, cur.as_ref(), present_targets) {
        return v;
    }
    let Some(c) = cur else {
        return Verdict {
            spec_id: old.spec_id.clone(),
            kind: VerdictKind::Orphan,
            reason: "orphan_spec".into(),
            rule_id: "core.v1.existence".into(),
            detail_targets: vec![],
        };
    };
    if let Some(v) = check_continuity(old.clone(), c.clone()) {
        return v;
    }
    check_fingerprints(old, c)
}

pub fn compute_added(baseline_links: &[LinkRecord], current_links: &[LinkRecord]) -> Vec<String> {
    let baseline_linked: Vec<String> = baseline_links
        .iter()
        .filter(|l| l.status == "linked")
        .map(|l| l.spec_id.clone())
        .collect();
    let added: Vec<String> = current_links
        .iter()
        .filter(|c| c.status == "linked" && !baseline_linked.contains(&c.spec_id))
        .map(|c| c.spec_id.clone())
        .collect();
    sorted_unique(&added)
}

pub fn core_check(baseline: &Snapshot, current: &Snapshot) -> Result<CheckOutput, CoreError> {
    let leaked_items: Vec<String> = current
        .coverage
        .scanned_files
        .iter()
        .filter(|p| is_own_output_path(p.as_str()))
        .cloned()
        .collect();
    let leaked = sorted_unique(&leaked_items);
    if !leaked.is_empty() {
        return Err(CoreError::OwnOutputLeaked(leaked));
    }
    if baseline.rule_provenance != current.rule_provenance {
        return Err(CoreError::RuleProvenanceMismatch);
    }
    let mut summary = Summary {
        clean: 0,
        suspect: 0,
        orphan: 0,
        lost: 0,
        undecided: 0,
        added: 0,
    };
    let mut findings: Vec<Verdict> = vec![];
    for old in baseline.links.iter().filter(|l| l.status == "linked") {
        let cur_opt = current.links.iter().find(|c| c.spec_id == old.spec_id);
        let v = decide_link(
            old.clone(),
            cur_opt.cloned(),
            &current.present_targets,
            &current.unreadable_targets,
        );
        match &v.kind {
            VerdictKind::Clean => summary.clean += 1,
            VerdictKind::Suspect => summary.suspect += 1,
            VerdictKind::Orphan => summary.orphan += 1,
            VerdictKind::Lost => summary.lost += 1,
            VerdictKind::Undecided => summary.undecided += 1,
        }
        if v.kind != VerdictKind::Clean {
            findings.push(v);
        }
    }
    findings.sort_by(|a, b| a.spec_id.cmp(&b.spec_id));
    let added = compute_added(&baseline.links, &current.links);
    summary.added = added.len();
    let exit_code = if findings.is_empty() { 0 } else { 1 };
    Ok(CheckOutput {
        exit_code,
        summary,
        added,
        findings,
    })
}
