use serde::{Deserialize, Serialize};
use std::{
    fs,
    sync::Mutex,
    time::{SystemTime, UNIX_EPOCH},
};
use tauri::Manager;

#[derive(Clone, Copy, Serialize, Deserialize, Debug, PartialEq)]
struct Session {
    end: u64,
    minutes: u32,
    strict: bool,
}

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
        _ => Err("Acción no disponible durante esta sesión".into()),
    }
}

#[tauri::command]
fn session(
    app: tauri::AppHandle,
    lock: tauri::State<Mutex<()>>,
    action: String,
    minutes: u32,
    strict: bool,
) -> Result<Option<Session>, String> {
    let _guard = lock.lock().map_err(|_| "Sesión ocupada")?;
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
#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .manage(Mutex::new(()))
        .invoke_handler(tauri::generate_handler![session])
        .run(tauri::generate_context!())
        .expect("Focus Guard");
}
#[test]
fn strict_expires() {
    let s = update(None, 0, "start", 1, true).unwrap();
    assert!(update(s, 1, "stop", 1, false).is_err());
    assert!(update(s, 1, "start", 1, false).is_err());
    assert_eq!(update(s, 60000, "read", 1, false).unwrap(), None);
}
