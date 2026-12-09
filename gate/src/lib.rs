//! shipcard-gate: the release gate for one GTM agent workflow.
//!
//! The gate reads JSONL traces written by any runner, checks every brief against the fact
//! index and the eval cases, computes pass^k and Wilson intervals, compares a candidate
//! version with a baseline, and renders the release card. It never calls a model.

pub mod agreement;
pub mod card;
pub mod checks;
pub mod index;
pub mod io;
pub mod model;
pub mod passk;
pub mod render;
pub mod text;
pub mod time;
pub mod verdict;
pub mod wilson;
