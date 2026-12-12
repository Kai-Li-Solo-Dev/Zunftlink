use std::default::Default;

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
    CoverageMismatch,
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
    pub unresolved_refs: Vec<String>,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Coverage {
    pub total_walked_files: usize,
    pub scanned_files: Vec<String>,
    pub ignored_other_files: Vec<String>,
    pub excluded_files: Vec<String>,
    pub unreadable_files: Vec<String>,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Snapshot {
    pub rule_provenance: String,
    pub links: Vec<LinkRecord>,
    pub present_targets: Vec<String>,
    pub unreadable_targets: Vec<String>,
    pub coverage: Coverage,
}

#[derive(Debug, Clone, PartialEq, Eq, Default)]
pub struct Summary {
    pub clean: usize,
    pub suspect: usize,
    pub orphan: usize,
    pub lost: usize,
    pub undecided: usize,
    pub added: usize,
    pub unlinked_specs: usize,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct CheckOutput {
    pub exit_code: i32,
    pub summary: Summary,
    pub added: Vec<String>,
    pub findings: Vec<Verdict>,
}

use std::path::Path;

#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct ScopeConfig {
    pub spec_globs: Vec<String>,
    pub exclude_dirs: Vec<String>,
    pub exclude_globs: Vec<String>,
    pub exclude_files: Vec<String>,
    pub placeholder_prefixes: Vec<String>,
    pub max_depth: usize,
    pub max_file_bytes: u64,
    pub extra_code_extensions: Vec<String>,
    pub config_hash: String,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum FileKind {
    Spec,
    Code,
    Other,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct FileEntry {
    pub uri: String,
    pub reason: String,
}

#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct ScopeLedger {
    pub scanned_files: Vec<String>,
    pub spec_files: Vec<String>,
    pub code_files: Vec<String>,
    pub ignored_other_files: Vec<String>,
    pub excluded_files: Vec<FileEntry>,
    pub unreadable_files: Vec<FileEntry>,
    pub excluded_dirs: Vec<String>,
    pub total_walked_files: usize,
    pub rule_provenance: String,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct AdapterProvenance {
    pub name: String,
    pub version: String,
    pub exec_sha12: String,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub enum PartSide {
    #[default]
    Spec,
    Code,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub enum SectionRole {
    #[default]
    Active,
    Reference,
    Snapshot,
    Ignored,
}

#[derive(Debug, Clone, PartialEq, Eq, Default)]
pub struct Part {
    pub id: String,
    pub uri: String,
    pub side: PartSide,
    pub start_line: usize,
    pub end_line: usize,
    pub norm_hash: String,
    pub section_role: SectionRole,
    pub symbols: Vec<String>,
    pub literals: Vec<String>,
    pub paths: Vec<String>,
    pub explicit_links: Vec<String>,
}

#[derive(Debug, Clone, PartialEq, Eq, Default)]
pub struct MdAnchors {
    pub paths: Vec<String>,
    pub symbols: Vec<String>,
    pub literals: Vec<String>,
    pub explicit_links: Vec<String>,
    pub is_ignored: bool,
}

use std::collections::{HashMap, HashSet};

/// O(1) pre-indexed lookup table, built once per scan.
#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct PathIndex {
    pub scanned_set: HashSet<String>,
    pub excluded_files_set: HashSet<String>,
    pub excluded_dirs: Vec<String>,
    pub lower_map: HashMap<String, String>,
    pub basename_map: HashMap<String, Vec<String>>,
    pub scanned_sorted: Vec<String>,
}

/// Fail-closed classification result for a single raw reference.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum PathClass {
    Resolved(String),
    Excluded,
    Placeholder,
    CaseMismatch,
    Ambiguous,
    Shorthand,
    Missing,
}

/// Closed 5-bucket seam emitted to `linker_rust`.
#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct RefBuckets {
    pub resolved: Vec<String>,
    pub excluded: Vec<String>,
    pub placeholder: Vec<String>,
    pub unresolved: Vec<String>,
    pub missing: Vec<String>,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct LinkDiagnostics {
    pub link: LinkRecord,
    pub excluded_refs: Vec<String>,
    pub placeholder_refs: Vec<String>,
}

#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct LinkerOutput {
    pub links: Vec<LinkRecord>,
    pub present_targets: Vec<String>,
    pub uncovered_targets: Vec<String>,
    pub excluded_refs: Vec<String>,
    pub placeholder_refs: Vec<String>,
}

pub fn make_symbol_target(part: &Part) -> TargetRecord {
    let target_id = part.id.clone();
    let uri = part.uri.clone();
    let kind = "symbol".to_string();
    let fingerprint = if part.norm_hash.is_empty() {
        None
    } else {
        Some(part.norm_hash.clone())
    };
    TargetRecord {
        target_id,
        uri,
        kind,
        fingerprint,
    }
}

pub fn make_file_target(uri: &str, file_hashes: &HashMap<String, String>) -> TargetRecord {
    TargetRecord {
        target_id: uri.to_string(),
        uri: uri.to_string(),
        kind: "file".to_string(),
        fingerprint: file_hashes.get(uri).cloned(),
    }
}

pub fn dedup_targets(targets: Vec<TargetRecord>) -> Vec<TargetRecord> {
    let mut seen: HashSet<String> = HashSet::new();
    let mut out: Vec<TargetRecord> = Vec::new();
    for t in targets {
        if seen.insert(t.target_id.clone()) {
            out.push(t);
        }
    }
    out.sort_by(|a, b| a.target_id.cmp(&b.target_id));
    out
}

pub fn tier_explicit(spec: &Part, code_parts: &[Part], file_hashes: &HashMap<String, String>, index: &PathIndex, placeholder_prefixes: &[String]) -> (Vec<TargetRecord>, RefBuckets) {
    let code_ids: HashSet<&str> = code_parts.iter().map(|p| p.id.as_str()).collect();
    let mut targets: Vec<TargetRecord> = Vec::new();
    let mut remaining: Vec<String> = Vec::new();
    for link in &spec.explicit_links {
        if code_ids.contains(link.as_str()) {
            if let Some(p) = code_parts.iter().find(|p| p.id == *link) {
                targets.push(make_symbol_target(p));
            }
        } else {
            remaining.push(link.clone());
        }
    }
    let buckets = classify_refs(&spec.uri, &remaining, index, placeholder_prefixes);
    for uri in &buckets.resolved {
        targets.push(make_file_target(uri, file_hashes));
    }
    (dedup_targets(targets), buckets)
}

pub fn tier_qualified(spec: &Part, code_parts: &[Part]) -> Vec<TargetRecord> {
    let mut targets: Vec<TargetRecord> = Vec::new();
    for sym in &spec.symbols {
        if !sym.contains('.') && !sym.contains("::") {
            continue;
        }
        let suffix = format!("::{}", sym);
        for p in code_parts {
            if p.symbols.iter().any(|s| s == sym) || p.id.ends_with(&suffix) {
                targets.push(make_symbol_target(p));
            }
        }
    }
    dedup_targets(targets)
}

pub fn tier_colocated(spec: &Part, resolved_uris: &[String], code_parts: &[Part]) -> Vec<TargetRecord> {
    let uri_set: HashSet<&str> = resolved_uris.iter().map(|s| s.as_str()).collect();
    let mut targets = Vec::new();
    for sym in &spec.symbols {
        for p in code_parts {
            if uri_set.contains(p.uri.as_str()) && p.symbols.iter().any(|s| s == sym) {
                targets.push(make_symbol_target(p));
            }
        }
    }
    dedup_targets(targets)
}

pub fn tier_unique(spec: &Part, code_parts: &[Part]) -> Vec<TargetRecord> {
    let mut targets: Vec<TargetRecord> = Vec::new();
    for sym in spec.symbols.iter() {
        if sym.len() < 4 {
            continue;
        }
        let matches: Vec<&Part> = code_parts
            .iter()
            .filter(|p| p.symbols.iter().any(|s| s == sym))
            .collect();
        if matches.len() == 1 {
            targets.push(make_symbol_target(matches[0]));
        }
    }
    dedup_targets(targets)
}

pub fn tier_file_ref(resolved_uris: &[String], file_hashes: &HashMap<String, String>) -> Vec<TargetRecord> {
    let targets: Vec<TargetRecord> = resolved_uris
        .iter()
        .map(|uri| make_file_target(uri, file_hashes))
        .collect();
    dedup_targets(targets)
}

pub fn select_tier(
    spec: &Part,
    code_parts: &[Part],
    file_hashes: &HashMap<String, String>,
    resolved_uris: &[String],
    explicit_targets: Vec<TargetRecord>,
) -> (Vec<TargetRecord>, Option<String>) {
    if !explicit_targets.is_empty() {
        return (explicit_targets, Some("linker.v2.explicit".to_string()));
    }
    let q = tier_qualified(spec, code_parts);
    if !q.is_empty() {
        return (q, Some("linker.v2.qualified".to_string()));
    }
    let c = tier_colocated(spec, resolved_uris, code_parts);
    if !c.is_empty() {
        return (c, Some("linker.v2.colocated".to_string()));
    }
    let u = tier_unique(spec, code_parts);
    if !u.is_empty() {
        return (u, Some("linker.v2.unique".to_string()));
    }
    let f = tier_file_ref(resolved_uris, file_hashes);
    if !f.is_empty() {
        return (f, Some("linker.v2.file_ref".to_string()));
    }
    (Vec::new(), None)
}

pub fn link_one_spec(
    spec: &Part,
    code_parts: &[Part],
    file_hashes: &HashMap<String, String>,
    index: &PathIndex,
    placeholder_prefixes: &[String],
) -> LinkDiagnostics {
    let spec_hash = (!spec.norm_hash.is_empty()).then(|| spec.norm_hash.clone());
    let mut link = LinkRecord {
        spec_id: spec.id.clone(),
        spec_uri: spec.uri.clone(),
        status: "non_binding".into(),
        rule_id: Some("linker.v2.non_binding".into()),
        spec_hash,
        targets: vec![],
        missing_refs: vec![],
        unresolved_refs: vec![],
    };
    if spec.section_role != SectionRole::Active {
        return LinkDiagnostics {
            link,
            excluded_refs: vec![],
            placeholder_refs: vec![],
        };
    }
    let pb = classify_refs(&spec.uri, &spec.paths, index, placeholder_prefixes);
    let (et, eb) = tier_explicit(spec, code_parts, file_hashes, index, placeholder_prefixes);
    (link.targets, link.rule_id) = select_tier(spec, code_parts, file_hashes, &pb.resolved, et);
    link.status = if link.targets.is_empty() { "unlinked" } else { "linked" }.into();
    let m = |a: &[String], b: &[String]| sorted_unique(&[a, b].concat());
    link.missing_refs = m(&pb.missing, &eb.missing);
    link.unresolved_refs = m(&pb.unresolved, &eb.unresolved);
    LinkDiagnostics {
        link,
        excluded_refs: m(&pb.excluded, &eb.excluded),
        placeholder_refs: m(&pb.placeholder, &eb.placeholder),
    }
}

pub fn compute_present_targets(code_parts: &[Part], file_hashes: &HashMap<String, String>) -> Vec<String> {
    let mut all: Vec<String> = code_parts.iter().map(|p| p.id.clone()).collect();
    all.extend(file_hashes.keys().cloned());
    sorted_unique(&all)
}

pub fn compute_uncovered_targets(links: &[LinkRecord], present_targets: &[String]) -> Vec<String> {
    let mut covered_ids: HashSet<&str> = HashSet::new();
    let mut covered_uris: HashSet<&str> = HashSet::new();
    for link in links {
        if link.status != "linked" {
            continue;
        }
        for t in &link.targets {
            covered_ids.insert(t.target_id.as_str());
            covered_uris.insert(t.uri.as_str());
        }
    }
    let mut out: Vec<String> = Vec::new();
    for pt in present_targets {
        if covered_ids.contains(pt.as_str()) {
            continue;
        }
        let uri_part = pt.split("::").next().unwrap_or(pt.as_str());
        if covered_uris.contains(uri_part) {
            continue;
        }
        out.push(pt.clone());
    }
    sorted_unique(&out)
}

pub fn link_all(spec_parts: &[Part], code_parts: &[Part], file_hashes: &HashMap<String, String>, ledger: &ScopeLedger, placeholder_prefixes: &[String]) -> LinkerOutput {
    let index = build_path_index(ledger);
    let mut links: Vec<LinkRecord> = Vec::new();
    let mut excluded: Vec<String> = Vec::new();
    let mut placeholder: Vec<String> = Vec::new();
    for spec in spec_parts {
        let diag = link_one_spec(spec, code_parts, file_hashes, &index, placeholder_prefixes);
        links.push(diag.link);
        excluded.extend(diag.excluded_refs);
        placeholder.extend(diag.placeholder_refs);
    }
    let present_targets = compute_present_targets(code_parts, file_hashes);
    let uncovered_targets = compute_uncovered_targets(&links, &present_targets);
    LinkerOutput {
        links,
        present_targets,
        uncovered_targets,
        excluded_refs: sorted_unique(&excluded),
        placeholder_refs: sorted_unique(&placeholder),
    }
}
