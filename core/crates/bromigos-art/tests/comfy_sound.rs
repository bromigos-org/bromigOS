//! A world's sound effect made end to end by `bromigos art` (plan, then run) on a
//! stand-in ComfyUI: the asset names no model, so create.toml's packaged default for
//! sound.generate picks the built-in Stable Audio Open 1.0 workflow; the FLAC lands at
//! the asset's `out`, and the job's line in art.log.jsonl carries the workflow's licence.
//!
//! The stand-in refuses what a real ComfyUI refuses, as read from ComfyUI's source at
//! Comfy-Org/ComfyUI f9d2c1082613bce3cbf0c41a8285bc6a91a9f9a6 (master, read 2026-12-24):
//! - `POST /prompt` validates the graph before it queues it (server.py, `post_prompt`, and
//!   execution.py `validate_prompt`): an unknown node class, a missing required input, a
//!   value outside a combo's options or a link to a node that isn't there is answered 400
//!   with `{"error": ..., "node_errors": ...}`; a valid one with
//!   `{"prompt_id", "number", "node_errors": {}}`. The inputs each node requires are in
//!   [`NODES`], from nodes.py (CheckpointLoaderSimple, CLIPLoader, CLIPTextEncode,
//!   KSampler) and comfy_extras/nodes_audio.py (EmptyLatentAudio, ConditioningStableAudio,
//!   VAEDecodeAudio, SaveAudio).
//! - `GET /history/<id>` answers `{<id>: {"prompt", "outputs", "status": {"status_str",
//!   "completed", "messages"}}}` (execution.py, `PromptQueue.task_done`); SaveAudio's
//!   output is `{"audio": [{"filename", "subfolder", "type": "output"}]}`
//!   (comfy_api/latest/_ui.py, `SavedAudios`), its file named `<prefix>_00001_.flac`.
//! - `GET /view` serves only a file that exists (server.py, `view_image`): anything else
//!   is a 404, which wiremock answers for every request no mock matches.

use std::path::Path;
use std::sync::Mutex;

use bromigos_art::log::{self, Record};
use bromigos_art::{World, plan, run, status};
use serde_json::{Value, json};
use wiremock::matchers::{method, path, query_param};
use wiremock::{Match, Mock, MockServer, Request, ResponseTemplate};

const ART: &str = r#"format = 1
lab_only = true

[[assets]]
id = "wind"
kind = "sound"
prompt = "wind over a frozen lake, soft and steady"
duration = 12
out = "live/sounds/wind.flac"
"#;

/// The node classes the workflow uses, each with its required inputs and, for a combo,
/// the options a real server accepts (the subset of each list this workflow can use).
type Node = (&'static str, &'static [&'static str], &'static [Combo]);
type Combo = (&'static str, &'static [&'static str]);

const NODES: &[Node] = &[
    ("CheckpointLoaderSimple", &["ckpt_name"], &[]),
    (
        "CLIPLoader",
        &["clip_name", "type"],
        &[(
            "type",
            &["stable_diffusion", "stable_cascade", "sd3", "stable_audio"],
        )],
    ),
    ("CLIPTextEncode", &["text", "clip"], &[]),
    ("EmptyLatentAudio", &["seconds", "batch_size"], &[]),
    (
        "ConditioningStableAudio",
        &["positive", "negative", "seconds_start", "seconds_total"],
        &[],
    ),
    (
        "KSampler",
        &[
            "model",
            "seed",
            "steps",
            "cfg",
            "sampler_name",
            "scheduler",
            "positive",
            "negative",
            "latent_image",
            "denoise",
        ],
        &[
            (
                "sampler_name",
                &["euler", "dpmpp_2m", "dpmpp_3m_sde", "dpmpp_3m_sde_gpu"],
            ),
            ("scheduler", &["normal", "karras", "exponential", "simple"]),
        ],
    ),
    ("VAEDecodeAudio", &["samples", "vae"], &[]),
    ("SaveAudio", &["audio", "filename_prefix"], &[]),
];

/// What each class above takes through a link and what it returns, from the same files:
/// `INPUT_TYPES` for the linked inputs and `RETURN_TYPES` for the outputs, in order.
/// execution.py `validate_inputs` looks up the linked node's `RETURN_TYPES[slot]` and
/// answers `return_type_mismatch` when it isn't the input's type.
type Types = (
    &'static str,
    &'static [(&'static str, &'static str)],
    &'static [&'static str],
);

const TYPES: &[Types] = &[
    ("CheckpointLoaderSimple", &[], &["MODEL", "CLIP", "VAE"]),
    ("CLIPLoader", &[], &["CLIP"]),
    ("CLIPTextEncode", &[("clip", "CLIP")], &["CONDITIONING"]),
    ("EmptyLatentAudio", &[], &["LATENT"]),
    (
        "ConditioningStableAudio",
        &[("positive", "CONDITIONING"), ("negative", "CONDITIONING")],
        &["CONDITIONING", "CONDITIONING"],
    ),
    (
        "KSampler",
        &[
            ("model", "MODEL"),
            ("positive", "CONDITIONING"),
            ("negative", "CONDITIONING"),
            ("latent_image", "LATENT"),
        ],
        &["LATENT"],
    ),
    (
        "VAEDecodeAudio",
        &[("samples", "LATENT"), ("vae", "VAE")],
        &["AUDIO"],
    ),
    ("SaveAudio", &[("audio", "AUDIO")], &[]),
];

fn types(class: &str) -> &'static Types {
    TYPES
        .iter()
        .find(|(c, _, _)| *c == class)
        .expect("every class in NODES has its types")
}

/// The node classes above that are output nodes (`OUTPUT_NODE = True`): of these, only
/// SaveAudio (comfy_extras/nodes_audio.py, `SaveAudio`).
const OUTPUTS: &[&str] = &["SaveAudio"];

/// What a real ComfyUI's validation would say about `graph`, if it refuses it.
///
/// execution.py `validate_prompt`: a node without a `class_type` is `invalid_prompt`, an
/// unknown class is `invalid_prompt`, a prompt with no output node is `prompt_no_outputs`
/// ("Prompt has no outputs"), and `validate_inputs` reads each node's `inputs` object and
/// answers `required_input_missing` for a required input that isn't in it.
fn refused(graph: &Value) -> Option<String> {
    let Some(nodes) = graph.as_object() else {
        return Some("the prompt is not an object of nodes".into());
    };
    let mut outputs = 0;
    for (id, node) in nodes {
        let Some(class) = node["class_type"].as_str() else {
            return Some(format!("node {id}: no class_type"));
        };
        let Some((_, required, combos)) = NODES.iter().find(|(c, _, _)| *c == class) else {
            return Some(format!("node {id}: unknown class {class:?}"));
        };
        if OUTPUTS.contains(&class) {
            outputs += 1;
        }
        let Some(inputs) = node["inputs"].as_object() else {
            return Some(format!(
                "node {id} ({class}): inputs missing or not an object"
            ));
        };
        for r in *required {
            if !inputs.contains_key(*r) {
                return Some(format!("node {id} ({class}): required input {r} missing"));
            }
        }
        for (k, options) in *combos {
            let v = inputs[*k].as_str().unwrap_or("");
            if !options.contains(&v) {
                return Some(format!("node {id} ({class}): {k} {v:?} is not an option"));
            }
        }
        for (k, v) in inputs {
            let Some(link) = v.as_array().filter(|l| l.len() == 2) else {
                continue;
            };
            let Some(to) = link[0].as_str() else {
                continue;
            };
            let Some(source) = nodes.get(to) else {
                return Some(format!(
                    "node {id} ({class}): {k} links to missing node {to}"
                ));
            };
            let Some(want) = types(class).1.iter().find(|(i, _)| i == k).map(|(_, t)| *t) else {
                return Some(format!("node {id} ({class}): {k} takes no link"));
            };
            let from = source["class_type"].as_str().unwrap_or("");
            let returns = TYPES.iter().find(|(c, _, _)| *c == from).map(|t| t.2);
            let got = link[1]
                .as_u64()
                .and_then(|slot| returns?.get(slot as usize).copied());
            if got != Some(want) {
                return Some(format!(
                    "node {id} ({class}): return_type_mismatch: {k} wants {want}, \
                     node {to} ({from}) slot {} gives {got:?}",
                    link[1]
                ));
            }
        }
    }
    if outputs == 0 {
        return Some("prompt_no_outputs: Prompt has no outputs".into());
    }
    None
}

/// Matches a `POST /prompt` body whose graph a real ComfyUI would accept.
struct Valid;

impl Match for Valid {
    fn matches(&self, r: &Request) -> bool {
        serde_json::from_slice::<Value>(&r.body)
            .ok()
            .is_some_and(|b| b["prompt"].is_object() && refused(&b["prompt"]).is_none())
    }
}

const PROMPT_ID: &str = "6f1c2c7e-2b7a-4f53-9a43-0d8f8f2a1c11";
const FLAC: &[u8] = b"fLaC\x00\x00\x00\x22 a stand-in for twelve seconds of wind";

async fn comfyui(server: &MockServer) {
    Mock::given(method("POST"))
        .and(path("/prompt"))
        .and(Valid)
        .respond_with(
            ResponseTemplate::new(200)
                .set_body_json(json!({"prompt_id": PROMPT_ID, "number": 1, "node_errors": {}})),
        )
        .expect(1)
        .mount(server)
        .await;
    // what a real server answers a graph it refuses
    Mock::given(method("POST"))
        .and(path("/prompt"))
        .respond_with(move |r: &Request| {
            let b: Value = serde_json::from_slice(&r.body).unwrap_or_default();
            let why = refused(&b["prompt"]).unwrap_or_else(|| "no prompt".into());
            ResponseTemplate::new(400).set_body_json(json!({
                "error": {"type": "prompt_outputs_failed_validation",
                          "message": "Prompt outputs failed validation", "details": why},
                "node_errors": {"bromigos": {"errors": [{"message": why}]}}
            }))
        })
        .mount(server)
        .await;
    Mock::given(method("GET"))
        .and(path(format!("/history/{PROMPT_ID}")))
        .respond_with(ResponseTemplate::new(200).set_body_json(json!({
            PROMPT_ID: {
                "prompt": [1, PROMPT_ID, {}, {}, ["10"]],
                "outputs": {"10": {"audio": [
                    {"filename": "wind_00001_.flac", "subfolder": "bromigos-art", "type": "output"}
                ]}},
                "status": {"status_str": "success", "completed": true, "messages": []}
            }
        })))
        .mount(server)
        .await;
    Mock::given(method("GET"))
        .and(path("/view"))
        .and(query_param("filename", "wind_00001_.flac"))
        .and(query_param("subfolder", "bromigos-art"))
        .and(query_param("type", "output"))
        .respond_with(ResponseTemplate::new(200).set_body_bytes(FLAC))
        .mount(server)
        .await;
}

/// The configuration a user without one gets, with the homelab's ComfyUI at `url`.
fn config(dir: &Path, url: &str) {
    let targets = dir.join("targets.toml");
    std::fs::write(
        &targets,
        format!(
            "format = 1\n[targets]\norder = [\"homelab\"]\n[targets.homelab]\ncomfyui = \"{url}\"\n"
        ),
    )
    .unwrap();
    // SAFETY: this test binary runs one test that sets these before anything reads them
    unsafe {
        std::env::set_var("XDG_CONFIG_HOME", dir.join("config"));
        std::env::set_var("BROMIGOS_SHARE_DIR", dir.join("share"));
        std::env::set_var("BROMIGOS_CREATE_CONFIG", dir.join("create.toml"));
        std::env::set_var("BROMIGOS_TARGETS_CONFIG", &targets);
        std::env::remove_var("BROMIGOS_COMFYUI_URL");
    }
}

#[test]
fn the_stand_in_refuses_what_comfyui_refuses() {
    let ok = json!({
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": "x"}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": "t", "type": "stable_audio"}},
        "5": {"class_type": "EmptyLatentAudio", "inputs": {"seconds": 5.0, "batch_size": 1}},
        "6": {"class_type": "VAEDecodeAudio", "inputs": {"samples": ["5", 0], "vae": ["1", 2]}},
        "3": {"class_type": "SaveAudio", "inputs": {"audio": ["6", 0], "filename_prefix": "x"}},
    });
    assert_eq!(refused(&ok), None);
    // a link from an output of the wrong type: SaveAudio fed the checkpoint's MODEL
    let mut wrong_type = ok.clone();
    wrong_type["3"]["inputs"]["audio"] = json!(["1", 0]);
    assert!(
        refused(&wrong_type)
            .unwrap()
            .contains("return_type_mismatch")
    );
    // the VAE fed from the checkpoint's CLIP slot, and a slot the node doesn't have
    let mut wrong_slot = ok.clone();
    wrong_slot["6"]["inputs"]["vae"] = json!(["1", 1]);
    assert!(
        refused(&wrong_slot)
            .unwrap()
            .contains("return_type_mismatch")
    );
    let mut no_slot = ok.clone();
    no_slot["6"]["inputs"]["vae"] = json!(["1", 3]);
    assert!(refused(&no_slot).unwrap().contains("return_type_mismatch"));
    // the workflow the crate ships passes, link types and all
    let shipped: Value =
        serde_json::from_str(include_str!("../workflows/stable-audio-open-1.0.json")).unwrap();
    let graph: serde_json::Map<String, Value> = shipped
        .as_object()
        .unwrap()
        .iter()
        .filter(|(k, _)| !k.starts_with('_'))
        .map(|(k, v)| (k.clone(), v.clone()))
        .collect();
    assert_eq!(refused(&Value::Object(graph)), None);
    // not a graph of nodes at all
    assert!(refused(&json!([])).unwrap().contains("not an object"));
    // no output node: prompt_no_outputs
    let mut no_output = ok.clone();
    no_output.as_object_mut().unwrap().remove("3");
    assert!(refused(&no_output).unwrap().contains("prompt_no_outputs"));
    // a node with no class_type, or with inputs absent or not an object
    let mut no_class = ok.clone();
    no_class["1"].as_object_mut().unwrap().remove("class_type");
    assert!(refused(&no_class).unwrap().contains("no class_type"));
    let mut no_inputs = ok.clone();
    no_inputs["1"].as_object_mut().unwrap().remove("inputs");
    assert!(refused(&no_inputs).unwrap().contains("inputs missing"));
    let mut bad_inputs = ok.clone();
    bad_inputs["2"]["inputs"] = json!(["clip_name", "type"]);
    assert!(refused(&bad_inputs).unwrap().contains("not an object"));
    let mut unknown = ok.clone();
    unknown["4"] = json!({"class_type": "SaveAudioWAV", "inputs": {}});
    assert!(refused(&unknown).unwrap().contains("unknown class"));
    let mut missing = ok.clone();
    missing["2"]["inputs"]
        .as_object_mut()
        .unwrap()
        .remove("type");
    assert!(refused(&missing).unwrap().contains("required input type"));
    let mut combo = ok.clone();
    combo["2"]["inputs"]["type"] = json!("stable_audio_2");
    assert!(refused(&combo).unwrap().contains("not an option"));
    let mut dangling = ok.clone();
    dangling["4"] =
        json!({"class_type": "CLIPTextEncode", "inputs": {"text": "", "clip": ["9", 0]}});
    assert!(refused(&dangling).unwrap().contains("missing node 9"));
}

#[tokio::test]
async fn a_worlds_sound_is_made_on_the_lab_and_logged_with_its_licence() {
    let server = MockServer::start().await;
    comfyui(&server).await;
    let dir = tempfile::tempdir().unwrap();
    std::fs::write(dir.path().join("art.toml"), ART).unwrap();
    let home = tempfile::tempdir().unwrap();
    config(home.path(), &server.uri());

    let w = World::load("rime", dir.path()).unwrap();
    let recs = log::read(&w.log_path()).unwrap();
    let st = status(&w, &recs);
    let p = plan(&w, &st, &[], false, &[]).unwrap();
    assert!(p.ok(), "{:?}", p.assets);
    let planned = &p.assets[0];
    assert_eq!(planned.kind, "sound");
    assert_eq!(
        planned.model.as_deref(),
        Some("stable-audio-open-1.0"),
        "create.toml's default for sound.generate"
    );
    assert_eq!(planned.provider.as_deref(), Some("comfyui:homelab"));
    assert_eq!(p.credits, 0);

    let said = Mutex::new(Vec::new());
    let client = bromigos_art::auth::without_credentials().unwrap();
    let r = run(&client, &w, &p, &recs, &Default::default(), &|s| {
        said.lock().unwrap().push(s.to_owned())
    })
    .await
    .unwrap();
    assert!(r.ok, "{:?} {:?}", r.ran, said.lock().unwrap());
    assert_eq!(r.spent, 0);

    // the sample sound is where the asset says
    let out = dir.path().join("live/sounds/wind.flac");
    assert_eq!(std::fs::read(&out).unwrap(), FLAC);

    // the graph went up with the asset's prompt and length
    let posted: Vec<Value> = server
        .received_requests()
        .await
        .unwrap()
        .into_iter()
        .filter(|q| q.url.path() == "/prompt")
        .map(|q| serde_json::from_slice::<Value>(&q.body).unwrap()["prompt"].clone())
        .collect();
    assert_eq!(posted.len(), 1);
    let g = &posted[0];
    assert_eq!(
        g["4"]["inputs"]["text"],
        "wind over a frozen lake, soft and steady"
    );
    assert_eq!(g["6"]["inputs"]["seconds"], json!(12.0));
    assert_eq!(g["7"]["inputs"]["seconds_total"], json!(12.0));
    assert_eq!(g["10"]["inputs"]["filename_prefix"], "bromigos-art/wind");

    // and the log says what made it and under which licence
    let recs: Vec<Record> = log::read(&dir.path().join("art.log.jsonl")).unwrap();
    assert_eq!(recs.len(), 1);
    let rec = &recs[0];
    assert_eq!(rec.status, "succeeded");
    assert_eq!(rec.kind, "sound");
    assert_eq!(rec.model.as_deref(), Some("homelab:stable-audio-open-1.0"));
    assert_eq!(rec.backend.as_deref(), Some("comfyui:homelab"));
    assert_eq!(rec.credits, Some(0));
    assert_eq!(rec.job.as_deref(), Some(PROMPT_ID));
    assert_eq!(rec.outputs, ["live/sounds/wind.flac"]);
    assert!(rec.seed.is_some());
    let licence = rec.license.as_deref().unwrap();
    assert!(
        licence.starts_with("Stability AI Community License"),
        "{licence}"
    );

    // made once: the next plan has nothing to do
    let recs = log::read(&w.log_path()).unwrap();
    let st = status(&w, &recs);
    let again = plan(&w, &st, &[], false, &[]).unwrap();
    assert!(again.assets.is_empty(), "{:?}", again.assets);
}
