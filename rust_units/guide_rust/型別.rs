#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct GuideCandidate {
    pub fqn: String,
    pub uri: String,
    pub line: usize,
    pub score: usize,
}

#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct GuideItem {
    pub spec_id: String,
    pub spec_uri: String,
    pub start_line: usize,
    pub signals: Vec<String>,
    pub preview: String,
    pub candidates: Vec<GuideCandidate>,
}
