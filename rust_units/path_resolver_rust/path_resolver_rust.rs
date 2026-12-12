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

pub fn normalize_rel_path(raw: &str) -> String {
    let replaced = raw.replace('\\', "/");
    let mut stack: Vec<&str> = Vec::new();
    for seg in replaced.split('/') {
        if seg.is_empty() || seg == "." {
            continue;
        }
        if seg == ".." {
            if stack.pop().is_none() {
                return String::new();
            }
        } else {
            stack.push(seg);
        }
    }
    stack.join("/")
}

pub fn join_spec_relative(spec_uri: &str, raw_ref: &str) -> String {
    let ns = spec_uri.replace('\\', "/");
    let combined = match ns.rfind('/') {
        Some(i) => format!("{}/{}", &ns[..i], raw_ref),
        None => raw_ref.to_string(),
    };
    normalize_rel_path(&combined)
}

pub fn is_placeholder_ref(raw: &str, custom_prefixes: &[String]) -> bool {
    let universal = raw.contains('<') || raw.contains('{') || raw.contains("...") || raw.starts_with("path/to/");
    if universal {
        return true;
    }
    let norm = normalize_rel_path(raw);
    custom_prefixes.iter().any(|p| !p.is_empty() && norm.starts_with(p.as_str()))
}

pub fn build_path_index(ledger: &ScopeLedger) -> PathIndex {
    let mut scanned_set: HashSet<String> = HashSet::new();
    let mut scanned_vec: Vec<String> = Vec::new();
    let mut basename_map: HashMap<String, Vec<String>> = HashMap::new();
    let mut lower_map: HashMap<String, String> = HashMap::new();

    for raw in &ledger.scanned_files {
        let p = normalize_rel_path(raw);
        if p.is_empty() || scanned_set.contains(&p) {
            continue;
        }
        scanned_set.insert(p.clone());
        scanned_vec.push(p.clone());
        let base = p.rsplit('/').next().unwrap_or("").to_string();
        basename_map.entry(base).or_insert_with(Vec::new).push(p.clone());
        lower_map.entry(p.to_lowercase()).or_insert(p);
    }

    let mut excluded_files_set: HashSet<String> = ledger.excluded_files.iter()
        .map(|fe| fe.uri.as_str())
        .chain(ledger.ignored_other_files.iter().map(|s| s.as_str()))
        .map(normalize_rel_path)
        .filter(|p| !p.is_empty())
        .collect();

    let all: Vec<String> = scanned_vec.iter().chain(excluded_files_set.iter()).cloned().collect();
    for p in &all {
        let mut cur: &str = p.as_str();
        while let Some(i) = cur.rfind('/') {
            cur = &cur[..i];
            excluded_files_set.insert(cur.to_string());
        }
    }

    let excluded_dirs: Vec<String> = ledger.excluded_dirs.iter().map(|d| normalize_rel_path(d)).collect();
    let scanned_sorted = sorted_unique(&scanned_vec);

    PathIndex {
        scanned_set,
        excluded_files_set,
        excluded_dirs,
        lower_map,
        basename_map,
        scanned_sorted,
    }
}

pub fn is_excluded_path(norm: &str, index: &PathIndex) -> bool {
    if index.excluded_files_set.contains(norm) {
        return true;
    }
    index.excluded_dirs.iter().any(|d| {
        !d.is_empty() && (norm == d.as_str() || norm.starts_with(format!("{}/", d).as_str()))
    })
}

pub fn resolve_exact(norm: &str, index: &PathIndex) -> Option<PathClass> {
    if norm.is_empty() {
        return None;
    }
    if index.scanned_set.contains(norm) {
        return Some(PathClass::Resolved(norm.to_string()));
    }
    if is_excluded_path(norm, index) {
        return Some(PathClass::Excluded);
    }
    None
}

pub fn match_case_mismatch(rel: &str, root: &str, index: &PathIndex) -> bool {
    index.lower_map.contains_key(&rel.to_lowercase()) || index.lower_map.contains_key(&root.to_lowercase())
}

pub fn match_basename(root: &str, index: &PathIndex) -> Vec<String> {
    index.basename_map.get(root).cloned().unwrap_or_default()
}

pub fn match_suffix_shorthand(root: &str, index: &PathIndex) -> bool {
    if !root.contains('/') {
        return false;
    }
    index
        .scanned_sorted
        .iter()
        .any(|f| f.as_str() != root && f.as_str().ends_with(format!("/{}", root).as_str()))
}

pub fn resolve_one_ref(spec_uri: &str, raw_ref: &str, index: &PathIndex, placeholder_prefixes: &[String]) -> PathClass {
    if is_placeholder_ref(raw_ref, placeholder_prefixes) {
        return PathClass::Placeholder;
    }
    let rel = join_spec_relative(spec_uri, raw_ref);
    let root = normalize_rel_path(raw_ref);
    if let Some(c) = resolve_exact(&rel, index) {
        return c;
    }
    if let Some(c) = resolve_exact(&root, index) {
        return c;
    }
    if match_case_mismatch(&rel, &root, index) {
        return PathClass::CaseMismatch;
    }
    if !root.contains('/') {
        let hits = match_basename(&root, index);
        if hits.len() == 1 {
            if let Some(h) = hits.into_iter().next() {
                return PathClass::Resolved(h);
            }
        } else if hits.len() > 1 {
            return PathClass::Ambiguous;
        }
    } else if match_suffix_shorthand(&root, index) {
        return PathClass::Shorthand;
    }
    PathClass::Missing
}

pub fn classify_refs(spec_uri: &str, raw_refs: &[String], index: &PathIndex, placeholder_prefixes: &[String]) -> RefBuckets {
    let mut resolved: Vec<String> = Vec::new();
    let mut excluded: Vec<String> = Vec::new();
    let mut placeholder: Vec<String> = Vec::new();
    let mut unresolved: Vec<String> = Vec::new();
    let mut missing: Vec<String> = Vec::new();
    for raw in raw_refs {
        match resolve_one_ref(spec_uri, raw, index, placeholder_prefixes) {
            PathClass::Resolved(p) => resolved.push(p),
            PathClass::Excluded => excluded.push(raw.clone()),
            PathClass::Placeholder => placeholder.push(raw.clone()),
            PathClass::CaseMismatch | PathClass::Ambiguous | PathClass::Shorthand => unresolved.push(raw.clone()),
            PathClass::Missing => missing.push(raw.clone()),
        }
    }
    RefBuckets {
        resolved: sorted_unique(&resolved),
        excluded: sorted_unique(&excluded),
        placeholder: sorted_unique(&placeholder),
        unresolved: sorted_unique(&unresolved),
        missing: sorted_unique(&missing),
    }
}
