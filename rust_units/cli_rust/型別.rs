use serde_json::json;

#[derive(Debug, Clone, PartialEq, Eq, Default)]
pub struct CliArgs {
    pub command: String,
    pub repo: String,
    pub as_json: bool,
    pub include_all: bool,
    pub top_k: usize,
    pub max_items: usize,
}

#[derive(Debug, Clone, PartialEq, Eq, Default)]
pub struct CliResult {
    pub exit_code: i32,
    pub output: String,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ScanBundle {
    pub snapshot: Snapshot,
    pub spec_parts: Vec<Part>,
    pub code_parts: Vec<Part>,
    pub spec_texts: HashMap<String, String>,
    pub uncovered_targets: Vec<String>,
    pub excluded_refs: Vec<String>,
    pub placeholder_refs: Vec<String>,
}
