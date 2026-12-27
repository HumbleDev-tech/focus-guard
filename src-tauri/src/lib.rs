#[cfg(not(target_os = "linux"))]
use serde::{Deserialize, Serialize};
#[cfg(not(target_os = "linux"))]
use std::{
    fs,
    sync::Mutex,
    time::{SystemTime, UNIX_EPOCH},
};
#[cfg(not(target_os = "linux"))]
use tauri::Manager;

#[cfg(not(target_os = "linux"))]
#[derive(Clone, Copy, Serialize, Deserialize, Debug, PartialEq)]
struct Session {
    end: u64,
    minutes: u32,
    strict: bool,
}

#[cfg(not(target_os = "linux"))]
fn update(
    current: Option<Session>,
    now: u64,
    action: &str,
    minutes: u32,
    strict: bool,
) -> Result<Option<Session>, String> {
    let active = current.filter(|s| s.end > now);
    match action {
        "read" => Ok(active),
        "stop" if !active.is_some_and(|s| s.strict) => Ok(None),
        "start" if active.is_none() && (1..=180).contains(&minutes) => Ok(Some(Session {
            end: now + minutes as u64 * 60000,
            minutes,
            strict,
        })),
        _ => Err("Action unavailable during this session".into()),
    }
}

#[cfg(not(target_os = "linux"))]
#[tauri::command]
fn session(
    app: tauri::AppHandle,
    lock: tauri::State<Mutex<()>>,
    action: String,
    minutes: u32,
    strict: bool,
    sites: Vec<String>,
) -> Result<Option<Session>, String> {
    let _ = sites;
    let _guard = lock.lock().map_err(|_| "Session busy")?;
    let dir = app.path().app_data_dir().map_err(|e| e.to_string())?;
    let path = dir.join("session.json");
    let previous = match fs::read(&path) {
        Ok(bytes) => serde_json::from_slice(&bytes).map_err(|e| e.to_string())?,
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => None,
        Err(e) => return Err(e.to_string()),
    };
    let now = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map_err(|e| e.to_string())?
        .as_millis() as u64;
    let next = update(previous, now, &action, minutes, strict)?;
    if next != previous {
        let tmp = dir.join("session.tmp");
        fs::create_dir_all(dir)
            .and_then(|_| fs::write(&tmp, serde_json::to_vec(&next)?))
            .and_then(|_| fs::rename(tmp, path))
            .map_err(|e| e.to_string())?;
    }
    Ok(next)
}
#[cfg(target_os = "linux")]
#[tauri::command]
async fn session(
    action: String,
    minutes: u32,
    strict: bool,
    sites: Vec<String>,
    plan: Option<serde_json::Value>,
) -> Result<serde_json::Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        use std::{
            io::{Read, Write},
            net::Shutdown,
            os::unix::net::UnixStream,
            time::Duration,
        };
        let mut stream = UnixStream::connect("/run/cabo/control")
            .map_err(|_| "Linux service unavailable. Check your Cabo installation.")?;
        let io_error = |e: std::io::Error| e.to_string();
        stream
            .set_read_timeout(Some(Duration::from_secs(4)))
            .map_err(io_error)?;
        stream
            .set_write_timeout(Some(Duration::from_secs(2)))
            .map_err(io_error)?;
        let data =
            serde_json::json!({ "action":action,"minutes":minutes,"strict":strict,"sites":sites,"plan":plan });
        stream
            .write_all(data.to_string().as_bytes())
            .map_err(io_error)?;
        stream.shutdown(Shutdown::Write).map_err(io_error)?;
        serde_json::from_reader::<_, Result<serde_json::Value, String>>(stream.take(120000))
            .map_err(|e| e.to_string())?
    })
    .await
    .map_err(|e| e.to_string())?
}
#[cfg(target_os = "linux")]
mod desktop;
#[tauri::command]
async fn set_language(app: tauri::AppHandle, spanish: bool) -> Result<(), String> {
    #[cfg(target_os = "linux")]
    {
        use tauri::Manager;
        let menu = app.state::<tauri::menu::Menu<tauri::Wry>>();
        for (id, en, es) in [
            ("open", "Open Cabo", "Abrir Cabo"),
            ("quit", "Quit Cabo", "Salir de Cabo"),
        ] {
            if let Some(item) = menu.get(id) {
                if let Some(entry) = item.as_menuitem() {
                    entry
                        .set_text(if spanish { es } else { en })
                        .map_err(|e| e.to_string())?;
                }
            }
        }
    }
    Ok(())
}
#[tauri::command]
async fn notify(started: bool, spanish: bool) {
    #[cfg(target_os = "linux")]
    let _ = tauri::async_runtime::spawn_blocking(move || {
        let _ = std::process::Command::new("/usr/bin/notify-send")
            .args([
                "-i",
                "cabo",
                "-a",
                "Cabo",
                "Cabo",
                match (spanish, started) {
                    (true, true) => "Sesión de concentración iniciada",
                    (true, false) => "Sesión de concentración finalizada",
                    (false, true) => "Focus session started",
                    (false, false) => "Focus session ended",
                },
            ])
            .status();
    })
    .await;
}
#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let builder = tauri::Builder::default();
    #[cfg(target_os = "linux")]
    let builder = builder
        .plugin(tauri_plugin_single_instance::init(|app, _, _| {
            desktop::show(app)
        }))
        .setup(desktop::setup);
    builder
        .manage(std::sync::Mutex::new(()))
        .invoke_handler(tauri::generate_handler![session, notify, set_language])
        .run(tauri::generate_context!())
        .expect("Cabo");
}
#[cfg(not(target_os = "linux"))]
#[test]
fn strict_expires() {
    let s = update(None, 0, "start", 1, true).unwrap();
    assert!(update(s, 1, "stop", 1, false).is_err());
    assert!(update(s, 1, "start", 1, false).is_err());
    assert_eq!(update(s, 60000, "read", 1, false).unwrap(), None);
}
