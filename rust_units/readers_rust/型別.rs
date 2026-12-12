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
