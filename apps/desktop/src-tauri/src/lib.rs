//! Telegram Agent OS desktop qobig'i.
//!
//! Vazifasi oddiy:
//! 1. Python backend'ni (`agentos serve`) bo'sh portda, har safar yangi token bilan ishga tushiradi.
//! 2. Backend tayyor bo'lgach oynani ochadi va unga manzil + tokenni `window.__AGENTOS__` orqali beradi.
//! 3. Ilova yopilganda backend jarayonini to'xtatadi.
//!
//! Backend qayerdan olinadi (birinchi topilgani):
//! - `AGENTOS_URL` + `AGENTOS_TOKEN` berilgan bo'lsa — allaqachon ishlab turgan backend'ga ulanadi (ishlab chiqish);
//! - `AGENTOS_BIN` — `agentos` buyrug'ining to'liq yo'li;
//! - ilova yonidagi `agentos` (o'rnatma paketda sidecar sifatida);
//! - `PATH` dagi `agentos`.
//!
//! `AGENTOS_TELEGRAM_ADAPTER=mock` bilan demo ma'lumotlarda ishlaydi; standart — `tdlib` (haqiqiy akkaunt, Telegram’ning rasmiy TDLib kutubxonasi).

use std::net::{TcpListener, TcpStream};
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use std::time::{Duration, Instant};

use tauri::{Manager, RunEvent, WebviewUrl, WebviewWindowBuilder};

struct Backend(Mutex<Option<Child>>);

fn free_port() -> u16 {
    TcpListener::bind("127.0.0.1:0")
        .and_then(|l| l.local_addr())
        .map(|a| a.port())
        .unwrap_or(8710)
}

fn new_token() -> String {
    format!("{}{}", uuid::Uuid::new_v4().simple(), uuid::Uuid::new_v4().simple())
}

fn exe_name() -> &'static str {
    if cfg!(windows) {
        "agentos.exe"
    } else {
        "agentos"
    }
}

/// O'rnatma paketda backend ilova bilan yonma-yon turadi (Tauri `externalBin`).
fn sidecar_path() -> Option<PathBuf> {
    let dir = std::env::current_exe().ok()?.parent()?.to_path_buf();
    let p = dir.join(exe_name());
    p.exists().then_some(p)
}

fn backend_program() -> PathBuf {
    std::env::var_os("AGENTOS_BIN")
        .map(PathBuf::from)
        .or_else(sidecar_path)
        .unwrap_or_else(|| PathBuf::from(exe_name()))
}

fn spawn_backend(port: u16, token: &str) -> std::io::Result<Child> {
    let mut cmd = Command::new(backend_program());
    cmd.args(["serve", "--host", "127.0.0.1", "--port", &port.to_string()])
        .env("AGENTOS_TOKEN", token)
        // Qobiq qulasa ham backend o'zi to'xtashi uchun (agentos ota jarayonni kuzatadi).
        .env("AGENTOS_PARENT_PID", std::process::id().to_string())
        .stdin(Stdio::null());
    if std::env::var_os("AGENTOS_TELEGRAM_ADAPTER").is_none() {
        cmd.env("AGENTOS_TELEGRAM_ADAPTER", "tdlib");
    }
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x0800_0000); // CREATE_NO_WINDOW
    }
    cmd.spawn()
}

/// Backend portni ochguncha kutamiz (uvicorn portni startup tugagach ochadi).
fn wait_ready(port: u16, child: &mut Child, timeout: Duration) -> Result<(), String> {
    let start = Instant::now();
    while start.elapsed() < timeout {
        if let Ok(Some(status)) = child.try_wait() {
            return Err(format!("backend to'xtab qoldi ({status})"));
        }
        if TcpStream::connect_timeout(&([127, 0, 0, 1], port).into(), Duration::from_millis(200)).is_ok() {
            return Ok(());
        }
        std::thread::sleep(Duration::from_millis(150));
    }
    Err("backend 60 soniyada javob bermadi".into())
}

fn init_script(url: &str, token: &str, error: Option<&str>) -> String {
    let cfg = serde_json::json!({ "url": url, "token": token, "error": error });
    format!("window.__AGENTOS__ = Object.freeze({cfg});")
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let app = tauri::Builder::default()
        .plugin(tauri_plugin_opener::init())
        .manage(Backend(Mutex::new(None)))
        .setup(|app| {
            let (url, token, error) = match (std::env::var("AGENTOS_URL"), std::env::var("AGENTOS_TOKEN")) {
                (Ok(url), Ok(token)) => (url, token, None),
                _ => {
                    let port = free_port();
                    let token = new_token();
                    let url = format!("http://127.0.0.1:{port}");
                    match spawn_backend(port, &token) {
                        Ok(mut child) => {
                            let err = wait_ready(port, &mut child, Duration::from_secs(60)).err();
                            *app.state::<Backend>().0.lock().unwrap() = Some(child);
                            (url, token, err)
                        }
                        Err(e) => (
                            url,
                            token,
                            Some(format!("`{}` ishga tushmadi: {e}", backend_program().display())),
                        ),
                    }
                }
            };
            if let Some(e) = &error {
                eprintln!("[agentos] {e}");
            }
            WebviewWindowBuilder::new(app, "main", WebviewUrl::App("index.html".into()))
                .title("Telegram Agent OS")
                .inner_size(1360.0, 860.0)
                .min_inner_size(900.0, 560.0)
                .initialization_script(&init_script(&url, &token, error.as_deref()))
                .build()?;
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("Tauri ilovasini qurib bo'lmadi");

    app.run(|handle, event| {
        if let RunEvent::Exit = event {
            if let Some(mut child) = handle.state::<Backend>().0.lock().unwrap().take() {
                let _ = child.kill();
                let _ = child.wait();
            }
        }
    });
}
