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
