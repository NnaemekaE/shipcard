//! File loading and input digests.

use std::io::BufRead;
use std::path::Path;

use serde::de::DeserializeOwned;
use sha2::{Digest, Sha256};

use crate::model::{Case, JudgeFile};

pub fn read_jsonl<T: DeserializeOwned>(path: &Path) -> Result<Vec<T>, String> {
    let file = std::fs::File::open(path).map_err(|e| format!("open {}: {e}", path.display()))?;
    let mut out = Vec::new();
    for (n, line) in std::io::BufReader::new(file).lines().enumerate() {
        let line = line.map_err(|e| format!("read {}: {e}", path.display()))?;
        if line.trim().is_empty() {
            continue;
        }
        out.push(
            serde_json::from_str(&line)
                .map_err(|e| format!("{} line {}: {e}", path.display(), n + 1))?,
        );
    }
    Ok(out)
}

fn sorted_files(dir: &Path, ext: &str) -> Result<Vec<std::path::PathBuf>, String> {
    if !dir.exists() {
        return Ok(Vec::new());
    }
    let mut files: Vec<_> = std::fs::read_dir(dir)
        .map_err(|e| format!("read {}: {e}", dir.display()))?
        .filter_map(Result::ok)
        .map(|e| e.path())
        .filter(|p| p.extension().and_then(|x| x.to_str()) == Some(ext))
        .collect();
    files.sort();
    Ok(files)
}

/// Eval cases (`*.json` in `cases_dir`) followed by regression cases (`*.jsonl` lines in
/// `regressions_dir`). Case ids must be unique.
pub fn load_cases(cases_dir: &Path, regressions_dir: Option<&Path>) -> Result<Vec<Case>, String> {
    let mut out: Vec<Case> = Vec::new();
    for p in sorted_files(cases_dir, "json")? {
        let text = std::fs::read_to_string(&p).map_err(|e| format!("read {}: {e}", p.display()))?;
        out.push(serde_json::from_str(&text).map_err(|e| format!("{}: {e}", p.display()))?);
    }
    if let Some(dir) = regressions_dir {
        for p in sorted_files(dir, "jsonl")? {
            out.extend(read_jsonl::<Case>(&p)?);
        }
    }
    let mut ids = std::collections::BTreeSet::new();
    for c in &out {
        if !ids.insert(c.case_id.as_str()) {
            return Err(format!("duplicate case id {}", c.case_id));
        }
    }
    Ok(out)
}

pub fn load_judges(path: &Path) -> Result<JudgeFile, String> {
    let text =
        std::fs::read_to_string(path).map_err(|e| format!("read {}: {e}", path.display()))?;
    serde_json::from_str(&text).map_err(|e| format!("{}: {e}", path.display()))
}

pub fn sha256_file(path: &Path) -> Result<String, String> {
    let bytes = std::fs::read(path).map_err(|e| format!("read {}: {e}", path.display()))?;
    Ok(hex(&Sha256::digest(&bytes)))
}

/// Digest of a directory's files of one extension: sha256 over "name\0sha256\n" lines.
pub fn sha256_dir(dir: &Path, ext: &str) -> Result<String, String> {
    let mut h = Sha256::new();
    for p in sorted_files(dir, ext)? {
        let name = p.file_name().and_then(|n| n.to_str()).unwrap_or_default();
        h.update(format!("{name}\0{}\n", sha256_file(&p)?).as_bytes());
    }
    Ok(hex(&h.finalize()))
}

fn hex(bytes: &[u8]) -> String {
    use std::fmt::Write as _;
    let mut s = String::with_capacity(bytes.len() * 2);
    for b in bytes {
        let _ = write!(s, "{b:02x}");
    }
    s
}
