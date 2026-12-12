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
